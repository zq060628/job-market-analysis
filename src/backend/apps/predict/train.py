"""
模型训练脚本 + 能力权重校准

用法:
  python -m apps.predict.train          # 训练ML模型
  python -m apps.predict.train calibrate # 校准能力权重（需ML模型已训练）
  python -m apps.predict.train all       # 全部执行
"""
import os
import sys
import json
import numpy as np
import pandas as pd

# Django 初始化
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()

from apps.jobs.models import Employment
from apps.predict.feature_engineer import FeatureEngineer
from apps.predict.ensemble_model import StackingEnsemble
from apps.predict.shap_explainer import SHAPExplainer

MODEL_DIR = os.path.join(os.path.dirname(__file__), 'models')


def train_ml_model():
    """训练 ML Stacking Ensemble 模型"""
    print("=" * 60)
    print("  薪资预测 ML 模型训练")
    print("=" * 60)

    # ──── 1. 加载数据 ────
    print("\n[1/4] 加载数据...")
    qs = Employment.objects.exclude(avg_salary__isnull=True).filter(
        avg_salary__gte=3000, avg_salary__lte=150000
    )
    df = pd.DataFrame(list(qs.values(
        'name', 'city', 'education', 'experience', 'type', 'scale',
        'skill', 'avg_salary', 'industry_category',
    )))
    df = df.fillna('')
    print(f"  有效样本: {len(df)} 条")

    # 稀有城市合并为"其他"
    city_counts = df['city'].value_counts()
    rare = city_counts[city_counts < 3].index
    if len(rare) > 0:
        df['city'] = df['city'].apply(lambda x: '其他' if x in rare else x)
        print(f"  合并稀有城市: {len(rare)} 个 -> '其他'")

    y = df['avg_salary'].values

    # ──── 2. 特征工程 ────
    print("\n[2/4] 特征工程...")
    engineer = FeatureEngineer()
    engineer.fit(df)
    X, feature_names = engineer.transform(df)
    print(f"  特征维度: {X.shape[1]}")

    # 留出测试集
    from sklearn.model_selection import train_test_split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.15, random_state=42
    )
    print(f"  训练集: {len(X_train)}, 测试集: {len(X_test)}")

    # ──── 3. 训练模型 ────
    print("\n[3/4] 训练 Stacking Ensemble...")
    ensemble = StackingEnsemble(n_folds=5)
    ensemble.fit(X_train, y_train, feature_names)

    # 测试集评估
    test_pred, _ = ensemble.predict(X_test)
    from sklearn.metrics import r2_score, mean_absolute_error
    test_r2 = r2_score(y_test, test_pred)
    test_mae = mean_absolute_error(y_test, test_pred)
    print(f"\n  测试集 R2={test_r2:.4f}, MAE={test_mae:.0f} 元")

    # ──── 4. SHAP 解释器 ────
    print("\n[4/4] 创建 SHAP 解释器...")
    n_sample = min(200, len(X_train))
    idx = np.random.choice(len(X_train), n_sample, replace=False)
    shap_exp = SHAPExplainer()
    shap_exp.fit(ensemble, X_train[idx], feature_names)

    top10 = list(shap_exp.global_importance.items())[:10]
    print("\n  Top 10 特征重要性:")
    for name, imp in top10:
        bar = '#' * int(imp * 200)
        print(f"  {name:25s} {imp:.4f} {bar}")

    # ──── 保存 ────
    print("\n  保存模型...")
    os.makedirs(MODEL_DIR, exist_ok=True)
    engineer.save()
    ensemble.save()
    shap_exp.save()

    metadata = {
        'version': 'v1',
        'n_samples': int(len(df)),
        'n_features': int(X.shape[1]),
        'feature_names': feature_names,
        'train_r2': ensemble.metrics['r2'],
        'train_mae': ensemble.metrics['mae'],
        'test_r2': round(float(test_r2), 4),
        'test_mae': round(float(test_mae), 0),
        'meta_weights': ensemble.metrics['meta_weights'],
        'global_importance': {k: v for k, v in
                              list(shap_exp.global_importance.items())[:20]},
    }
    meta_path = os.path.join(MODEL_DIR, 'metadata_v1.json')
    with open(meta_path, 'w', encoding='utf-8') as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)
    print(f"[OK] 元数据已保存 -> {meta_path}")

    print(f"\n{'='*60}")
    print(f"  训练完成! R2(train)={ensemble.metrics['r2']:.3f}, "
          f"R2(test)={test_r2:.3f}")
    print(f"  模型保存在 {MODEL_DIR}/")
    print(f"{'='*60}")


def calibrate_weights():
    """
    校准7维能力权重

    方法: 从招聘数据中逆向提取岗位隐含能力要求，
         使用Ridge回归拟合各维度对薪资的贡献权重

    逻辑:
      - 薪资 = f(技能需求, 学历门槛, 经验要求, 资质要求, ...)
      - 从skill字段提取技能广度→技能体系代理变量
      - 从education提取学历层级→学历维度
      - 从experience提取经验要求→经验维度（与学历交互）
      - 从welfare提取福利层级→企业对人才投入的代理变量
      - 从job name提取职级→岗位层级
      - 从industry_sub+data_source提取市场和平台偏差
      - 综合这些代理变量用Ridge回归拟合→得到维度权重
    """
    print("=" * 60)
    print("  能力权重校准")
    print("=" * 60)

    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler
    from sklearn.model_selection import cross_val_score

    # ──── 1. 提取岗位隐含能力特征 ────
    print("\n[1/3] 从岗位数据中提取隐含能力特征...")
    qs = Employment.objects.exclude(avg_salary__isnull=True).filter(
        avg_salary__gte=2000, avg_salary__lte=250000
    )[:30000]  # 采样3万条用于校准

    features = []
    salaries = []

    EDUCATION_ORDER = {'博士': 5, '硕士': 4, '本科': 3, '大专': 2, '学历不限': 1}
    EXPERIENCE_ORDER = {
        '10年以上': 6, '5-10年': 5, '3-5年': 4,
        '1-3年': 3, '1年以内': 2, '在校/应届': 1,
    }

    # 高价值技能词
    HIGH_VALUE_SKILLS = {
        '大模型', 'AI', '算法', '架构', 'LLM', '深度学习', '机器学习',
        '分布式', '微服务', '高并发', '推荐系统', '计算机视觉', 'NLP',
        '量化', '区块链', '数据挖掘', '自然语言处理', 'Kubernetes',
        'Docker', 'Spark', 'Flink', 'Hadoop', 'TensorFlow', 'PyTorch',
    }

    for job in qs:
        try:
            row = {}
            salary = float(job.avg_salary or 0)
            if salary <= 0:
                continue

            # 技能广度（技能数量代理）
            skill_text = job.skill or ''
            skill_tokens = [t.strip().lower() for t in
                            str(skill_text).replace(',', ' ').replace('，', ' ').split()
                            if len(t.strip()) >= 2]
            row['skill_count'] = min(len(skill_tokens), 20)

            # 高价值技能数
            row['high_value_skills'] = sum(
                1 for t in skill_tokens if t in HIGH_VALUE_SKILLS
            )

            # 技能深度（从福利反推：好福利=高价值人才）
            welfare = job.welfare or ''
            welfare_items = [w.strip() for w in str(welfare).replace(',', '，').split(',')
                             if w.strip()]
            row['welfare_count'] = len(welfare_items)
            has_premium = any(
                kw in str(welfare)
                for kw in ['股票', '期权', '股权', '补充医疗', '海外', '年终奖']
            )
            row['premium_welfare'] = 1 if has_premium else 0

            # 学历层次
            row['edu_score'] = EDUCATION_ORDER.get(job.education, 2)

            # 经验层次
            row['exp_score'] = EXPERIENCE_ORDER.get(job.experience, 3)

            # 从职位名称提取职级
            name = job.name or ''
            seniority = 0
            if any(k in name for k in ['总监', '首席', 'VP', 'CTO', '合伙人']):
                seniority = 5
            elif any(k in name for k in ['经理', '主管', 'Leader', '负责人']):
                seniority = 4
            elif any(k in name for k in ['高级', '资深', '专家', '架构师']):
                seniority = 3
            elif any(k in name for k in ['初级', '助理', '实习']):
                seniority = 1
            else:
                seniority = 2  # 默认中级
            row['seniority'] = seniority

            # 公司规模（可代理公司梯队）
            scale = job.scale or ''
            if any(s in scale for s in ['10000', '1000-9999']):
                row['scale_score'] = 4
            elif '500-999' in scale:
                row['scale_score'] = 3
            elif '100-499' in scale:
                row['scale_score'] = 2
            else:
                row['scale_score'] = 1

            # 行业子类粒度（子类越多=市场越细分=对该领域专业度要求越高）
            row['has_industry_sub'] = 1 if (job.industry_sub or '') else 0

            features.append(row)
            salaries.append(salary)
        except Exception:
            continue

    X = pd.DataFrame(features)
    y = np.array(salaries)
    print(f"  有效样本: {len(X)} 条")
    print(f"  特征维度: {len(X.columns)}")
    print(f"  薪资范围: {y.min():.0f} - {y.max():.0f}, 均值: {y.mean():.0f}")

    # ──── 2. Ridge回归拟合 ────
    print("\n[2/3] Ridge回归拟合权重...")
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    model = Ridge(alpha=1.0)
    model.fit(X_scaled, y)

    # 交叉验证
    cv_scores = cross_val_score(model, X_scaled, y, cv=5, scoring='r2')
    print(f"  5折CV R2: {cv_scores.mean():.3f} (+/-{cv_scores.std()*2:.3f})")

    # 系数解释
    coefs = dict(zip(X.columns, model.coef_))
    abs_sum = sum(abs(c) for c in coefs.values())
    normalized = {k: round(abs(v) / abs_sum, 4) for k, v in coefs.items()}
    print(f"  归一化后的特征贡献:")
    for k, v in sorted(normalized.items(), key=lambda x: x[1], reverse=True):
        bar = '#' * int(v * 200)
        print(f"    {k:20s} {v:.4f} {bar}")

    # ──── 3. 映射到7维能力权重 ────
    print("\n[3/3] 映射到7维能力维度...")
    # 将回归特征映射到7个能力维度
    capability_weights = {
        'skills': normalized.get('skill_count', 0.1)
                  + normalized.get('high_value_skills', 0.05),
        'internships': normalized.get('scale_score', 0.05)
                      + normalized.get('premium_welfare', 0.05),
        'competitions': 0.08,   # 竞赛数据无法从招聘中逆向提取，用先验
        'projects': normalized.get('seniority', 0.05),
        'education': normalized.get('edu_score', 0.1),
        'papers': 0.05,         # 论文数据无法逆向提取，用先验
        'certificates': normalized.get('has_industry_sub', 0.02),
    }

    # 归一化到总和1.0
    total = sum(capability_weights.values())
    capability_weights = {k: round(v / total, 4) for k, v in capability_weights.items()}

    print("  校准后的能力权重:")
    labels = {
        'skills': '技能体系', 'competitions': '竞赛履历',
        'internships': '实习经历', 'papers': '论文产出',
        'projects': '项目经验', 'certificates': '证书',
        'education': '学历层次',
    }
    for k, v in sorted(capability_weights.items(), key=lambda x: x[1], reverse=True):
        bar = '#' * int(v * 200)
        print(f"    {labels.get(k, k):10s} ({k:15s}) {v:.4f} {bar}")

    # ──── 保存 ────
    calibration = {
        'version': 'v1',
        'method': 'ridge_regression_on_job_features',
        'n_samples': len(X),
        'feature_columns': list(X.columns),
        'cv_r2_mean': round(float(cv_scores.mean()), 4),
        'cv_r2_std': round(float(cv_scores.std()), 4),
        'capability_weights': capability_weights,
        'raw_coefficients': {k: round(float(v), 4) for k, v in coefs.items()},
        'normalized_contributions': normalized,
    }

    calib_path = os.path.join(MODEL_DIR, 'calibration_v1.json')
    os.makedirs(MODEL_DIR, exist_ok=True)
    with open(calib_path, 'w', encoding='utf-8') as f:
        json.dump(calibration, f, ensure_ascii=False, indent=2)

    print(f"\n[OK] 校准权重已保存 -> {calib_path}")
    print(f"{'='*60}")


def train():
    """默认训练入口：训练ML模型"""
    train_ml_model()


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'calibrate':
        calibrate_weights()
    elif len(sys.argv) > 1 and sys.argv[1] == 'all':
        train_ml_model()
        print("\n")
        calibrate_weights()
    else:
        train_ml_model()
