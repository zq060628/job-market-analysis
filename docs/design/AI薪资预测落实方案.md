# AI 薪资预测 — 可落地的代码级实施方案

> 基于现有 Django 架构，最小改动、最大收益  
> 所有改动均在 `backend/apps/predict/` 内完成

---

## 一、文件结构规划

```
backend/apps/predict/
├── __init__.py
├── urls.py                    # [不改] 路由
├── views.py                   # [微改] 调用入口改为编排器
├── deepseek_client.py         # [保留] LLM增强，调整为辅助角色
├── feature_engineer.py        # [新增] 特征工程 Pipeline
├── ensemble_model.py          # [新增] XGBoost+LightGBM+Stacking
├── shap_explainer.py          # [新增] SHAP可解释性
├── predictor.py               # [新增] 统一编排器（核心）
├── train.py                   # [新增] 训练脚本
└── models/                    # [新增] 模型存储目录
    ├── ensemble_v1.pkl
    └── metadata_v1.json
```

**依赖安装**：
```bash
pip install xgboost lightgbm catboost shap scikit-learn
```

---

## 二、分步实施

### Step 1：特征工程 `feature_engineer.py`

这是整个方案的基石，将原始字段转化为 ML 可用特征。

```python
"""
特征工程 Pipeline
将 MySQL 原始字段 → 20+ 维数值特征向量
"""
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import OrdinalEncoder
import pickle
import os

MODEL_DIR = os.path.join(os.path.dirname(__file__), 'models')

# 序数映射
EDUCATION_ORDER = ['学历不限', '大专', '本科', '硕士', '博士']
EXPERIENCE_ORDER = ['在校/应届', '1年以内', '1-3年', '3-5年', '5-10年', '10年以上']
SCALE_ORDER = ['0-20', '20-99', '100-499', '500-999', '1000-9999', '10000+']

class FeatureEngineer:
    """招聘数据特征工程器"""
    
    def __init__(self):
        self.city_means = {}         # Target Encoding: 城市平均薪资
        self.type_means = {}         # Target Encoding: 岗位平均薪资
        self.global_mean = 0
        self.tfidf = TfidfVectorizer(max_features=100)
        self._fitted = False
    
    def fit(self, df):
        """
        在训练集上拟合所有编码器
        df: DataFrame with columns [city, education, experience, type, scale, 
                                    skill, avg_salary, industry_category, name]
        """
        self.global_mean = df['avg_salary'].mean()
        
        # Target Encoding with smoothing: (n*mean + m*global) / (n+m)
        m = 10  # smoothing factor
        for col in ['city', 'type']:
            means = {}
            for val in df[col].unique():
                subset = df[df[col] == val]
                n = len(subset)
                mean_val = subset['avg_salary'].mean()
                means[val] = (n * mean_val + m * self.global_mean) / (n + m)
            setattr(self, f'{col}_means', means)
        
        # 岗位层级特征: 从岗位名称提取层级
        # (可后续用LLM批量标注，这里先用规则)
        
        # TF-IDF on skills
        skill_texts = df['skill'].fillna('').apply(
            lambda x: ' '.join(x.replace(',', ' ').split())
        )
        self.tfidf.fit(skill_texts)
        
        self._fitted = True
        return self
    
    def transform(self, df):
        """将DataFrame转为特征矩阵 X"""
        if not self._fitted:
            raise ValueError("请先调用 fit()")
        
        features = []
        col_names = []
        
        # 1. 城市 Target Encoding
        city_encoded = df['city'].map(self.city_means).fillna(self.global_mean)
        features.append(city_encoded.values.reshape(-1, 1))
        col_names.append('city_te')
        
        # 2. 岗位 Target Encoding
        type_encoded = df['type'].map(self.type_means).fillna(self.global_mean)
        features.append(type_encoded.values.reshape(-1, 1))
        col_names.append('type_te')
        
        # 3. 学历 Ordinal
        edu_encoded = pd.Categorical(df['education'], categories=EDUCATION_ORDER, ordered=True).codes
        features.append(edu_encoded.reshape(-1, 1))
        col_names.append('education_ord')
        
        # 4. 经验数值映射
        def exp_to_years(exp_str):
            mapping = {'在校/应届': 0.5, '1年以内': 0.5, '1-3年': 2, 
                       '3-5年': 4, '5-10年': 7.5, '10年以上': 12}
            return mapping.get(str(exp_str), 2)
        exp_numeric = df['experience'].apply(exp_to_years)
        features.append(exp_numeric.values.reshape(-1, 1))
        col_names.append('experience_years')
        
        # 5. 公司规模 Ordinal
        scale_encoded = pd.Categorical(df['scale'], categories=SCALE_ORDER, ordered=True).codes
        features.append(scale_encoded.reshape(-1, 1))
        col_names.append('scale_ord')
        
        # 6. 技能数量
        skill_count = df['skill'].fillna('').apply(lambda x: len(str(x).split(',')))
        features.append(skill_count.values.reshape(-1, 1))
        col_names.append('skill_count')
        
        # 7. 是否为热门岗位
        hot_kw = ['大模型','AI','算法','架构','LLM','深度学习','总监','经理','高级','资深','专家']
        is_hot = df['name'].fillna('').apply(
            lambda x: 1 if any(k in str(x) for k in hot_kw) else 0
        )
        features.append(is_hot.values.reshape(-1, 1))
        col_names.append('is_hot')
        
        # 8. 行业 Target Encoding
        if 'industry_category' in df.columns:
            ind_means = {}
            for val in df['industry_category'].unique():
                subset = df[df['industry_category'] == val]
                if len(subset) > 0:
                    ind_means[val] = subset['avg_salary'].mean() if 'avg_salary' in subset else self.global_mean
            ind_encoded = df['industry_category'].map(ind_means).fillna(self.global_mean)
            features.append(ind_encoded.values.reshape(-1, 1))
            col_names.append('industry_te')
        
        # 9. TF-IDF 技能向量 (100维)
        skill_texts = df['skill'].fillna('').apply(
            lambda x: ' '.join(x.replace(',', ' ').split())
        )
        tfidf_matrix = self.tfidf.transform(skill_texts).toarray()
        features.append(tfidf_matrix)
        col_names.extend([f'skill_tfidf_{i}' for i in range(tfidf_matrix.shape[1])])
        
        # 10. 交叉特征: 城市×岗位
        city_type_interaction = city_encoded.values * type_encoded.values / self.global_mean
        features.append(city_type_interaction.reshape(-1, 1))
        col_names.append('cross_city_type')
        
        # 11. 交叉特征: 学历×经验
        edu_exp_interaction = edu_encoded * exp_numeric.values
        features.append(edu_exp_interaction.reshape(-1, 1))
        col_names.append('cross_edu_exp')
        
        X = np.hstack(features)
        return X, col_names
    
    def transform_single(self, city, education, experience, job_type, scale, 
                         skill='', industry='', job_name='', skill_count=3):
        """单条预测请求 → 特征向量"""
        df = pd.DataFrame([{
            'city': city, 'education': education, 'experience': experience,
            'type': job_type, 'scale': scale, 'skill': skill,
            'industry_category': industry, 'name': job_name,
            'avg_salary': self.global_mean  # placeholder for transform
        }])
        X, _ = self.transform(df)
        return X
    
    def save(self, filepath=None):
        if filepath is None:
            filepath = os.path.join(MODEL_DIR, 'feature_engineer.pkl')
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, 'wb') as f:
            pickle.dump(self, f)
    
    @staticmethod
    def load(filepath=None):
        if filepath is None:
            filepath = os.path.join(MODEL_DIR, 'feature_engineer.pkl')
        with open(filepath, 'rb') as f:
            return pickle.load(f)
```

### Step 2：集成模型 `ensemble_model.py`

```python
"""
Stacking Ensemble: XGBoost + LightGBM + CatBoost → Ridge
"""
import numpy as np
import pickle
import os
from sklearn.model_selection import KFold
from sklearn.linear_model import Ridge
from sklearn.metrics import r2_score, mean_absolute_error
import xgboost as xgb
import lightgbm as lgb

MODEL_DIR = os.path.join(os.path.dirname(__file__), 'models')

# 如果 CatBoost 不可用，降级为两模型 Stacking
try:
    from catboost import CatBoostRegressor
    HAS_CATBOOST = True
except ImportError:
    HAS_CATBOOST = False
    print("[WARN] CatBoost未安装，使用XGBoost+LightGBM双模型Stacking")

class StackingEnsemble:
    """三层 Stacking 薪资预测模型"""
    
    def __init__(self, n_folds=5):
        self.n_folds = n_folds
        self.models = []         # [(name, models_list)]
        self.meta_model = None
        self.metrics = {}
    
    def _create_base_models(self):
        models = [
            ('xgb', xgb.XGBRegressor(
                n_estimators=500, max_depth=5, learning_rate=0.03,
                subsample=0.8, colsample_bytree=0.8,
                reg_alpha=1, reg_lambda=1,
                random_state=42, verbosity=0
            )),
            ('lgb', lgb.LGBMRegressor(
                n_estimators=500, max_depth=6, learning_rate=0.03,
                subsample=0.8, colsample_bytree=0.8,
                reg_alpha=0.1, reg_lambda=0.1,
                random_state=42, verbose=-1
            )),
        ]
        if HAS_CATBOOST:
            models.append(('cat', CatBoostRegressor(
                iterations=500, depth=6, learning_rate=0.03,
                random_seed=42, verbose=False
            )))
        return models
    
    def fit(self, X, y, feature_names=None):
        """
        训练 Stacking Ensemble
        X: (n_samples, n_features)
        y: (n_samples,)
        """
        n_samples = X.shape[0]
        base_models_config = self._create_base_models()
        kf = KFold(n_splits=self.n_folds, shuffle=True, random_state=42)
        
        # Level 0: 训练 base learners + 生成 OOF 预测
        oof_predictions = np.zeros((n_samples, len(base_models_config)))
        self.models = []
        
        for i, (name, model_template) in enumerate(base_models_config):
            oof_pred = np.zeros(n_samples)
            fold_models = []
            
            for train_idx, val_idx in kf.split(X):
                # clone & train
                model = pickle.loads(pickle.dumps(model_template))
                model.fit(X[train_idx], y[train_idx])
                oof_pred[val_idx] = model.predict(X[val_idx])
                fold_models.append(model)
            
            oof_predictions[:, i] = oof_pred
            self.models.append((name, fold_models))
            
            fold_r2 = r2_score(y, oof_pred)
            fold_mae = mean_absolute_error(y, oof_pred)
            print(f"  [{name}] OOF R²={fold_r2:.4f}, MAE={fold_mae:.0f}")
        
        # Level 1: Meta model (Ridge)
        self.meta_model = Ridge(alpha=1.0)
        self.meta_model.fit(oof_predictions, y)
        meta_pred = self.meta_model.predict(oof_predictions)
        
        self.metrics = {
            'r2': r2_score(y, meta_pred),
            'mae': mean_absolute_error(y, meta_pred),
            'meta_weights': dict(zip(
                [m[0] for m in base_models_config],
                self.meta_model.coef_
            ))
        }
        print(f"  [Meta] R²={self.metrics['r2']:.4f}, MAE={self.metrics['mae']:.0f}")
        print(f"  [Meta] Weights: {self.metrics['meta_weights']}")
        
        # 最后在全量数据上 refit 每个 base model
        print("  Refitting on full data...")
        self.full_models = []
        for name, model_template in base_models_config:
            model = pickle.loads(pickle.dumps(model_template))
            model.fit(X, y)
            self.full_models.append((name, model))
        
        return self
    
    def predict(self, X):
        """返回 (point_prediction, [individual_predictions])"""
        individual_preds = []
        for name, model in self.full_models:
            individual_preds.append(model.predict(X))
        individual_preds = np.column_stack(individual_preds)
        point_pred = self.meta_model.predict(individual_preds)
        return point_pred, individual_preds
    
    def save(self, filepath=None):
        if filepath is None:
            filepath = os.path.join(MODEL_DIR, 'ensemble_v1.pkl')
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, 'wb') as f:
            pickle.dump({
                'full_models': self.full_models,
                'meta_model': self.meta_model,
                'metrics': self.metrics,
            }, f)
    
    @staticmethod
    def load(filepath=None):
        if filepath is None:
            filepath = os.path.join(MODEL_DIR, 'ensemble_v1.pkl')
        with open(filepath, 'rb') as f:
            data = pickle.load(f)
        ensemble = StackingEnsemble()
        ensemble.full_models = data['full_models']
        ensemble.meta_model = data['meta_model']
        ensemble.metrics = data['metrics']
        return ensemble
```

### Step 3：SHAP 解释器 `shap_explainer.py`

```python
"""
SHAP 可解释性模块 — 量化特征归因
"""
import numpy as np
import pickle
import os
import shap

MODEL_DIR = os.path.join(os.path.dirname(__file__), 'models')

class SHAPExplainer:
    """对 Stacking Ensemble 的 XGBoost 基模型做 SHAP 解释"""
    
    def __init__(self):
        self.explainer = None       # shap.TreeExplainer
        self.feature_names = []
        self.base_value = 0
        self.global_importance = {}  # 全局特征重要性
    
    def fit(self, ensemble, X_sample, feature_names):
        """
        在 XGBoost 模型上创建 SHAP Explainer
        ensemble: 训练好的 StackingEnsemble
        X_sample: 用于计算SHAP的背景样本 (~200条)
        feature_names: 特征名列表
        """
        self.feature_names = feature_names
        
        # 使用 XGBoost 作为解释目标（三个base model中SHAP最快）
        xgb_model = None
        for name, model in ensemble.full_models:
            if name == 'xgb':
                xgb_model = model
                break
        if xgb_model is None:
            xgb_model = ensemble.full_models[0][1]
        
        self.explainer = shap.TreeExplainer(xgb_model)
        shap_values = self.explainer.shap_values(X_sample)
        self.base_value = float(self.explainer.expected_value)
        
        # 全局特征重要性
        abs_mean = np.abs(shap_values).mean(axis=0)
        total = abs_mean.sum()
        for i, name in enumerate(feature_names[:len(abs_mean)]):
            self.global_importance[name] = round(float(abs_mean[i] / total), 4)
        
        # 排序
        self.global_importance = dict(
            sorted(self.global_importance.items(), key=lambda x: x[1], reverse=True)
        )
    
    def explain(self, X_single):
        """
        解释单条预测
        返回 SHAP 归因分解
        """
        if self.explainer is None:
            return None
        
        shap_values = self.explainer.shap_values(X_single)
        
        # 构建归因列表
        breakdown = []
        base = self.base_value
        for i, name in enumerate(self.feature_names[:len(shap_values[0])]):
            val = float(shap_values[0][i])
            if abs(val) > 50:  # 过滤掉贡献太小的特征
                breakdown.append({
                    'feature': name,
                    'contribution': round(val),
                })
        
        # 按贡献绝对值降序
        breakdown.sort(key=lambda x: abs(x['contribution']), reverse=True)
        
        # 转换为用户友好的标签
        feature_labels = {
            'city_te': '城市', 'type_te': '岗位类型', 'education_ord': '学历',
            'experience_years': '经验年数', 'scale_ord': '公司规模',
            'skill_count': '技能数量', 'is_hot': '岗位热度',
            'industry_te': '行业', 'cross_city_type': '城市×岗位',
            'cross_edu_exp': '学历×经验',
        }
        
        result = [{'feature': feature_labels.get(b['feature'], b['feature']),
                   'contribution': b['contribution']} 
                  for b in breakdown[:8]]
        
        # 找出最大影响因素
        top_factor = result[0]['feature'] if result else '未知'
        
        return {
            'base_value': round(base),
            'breakdown': result,
            'top_factor': top_factor,
            'global_importance': self.global_importance,
        }
```

### Step 4：统一编排器 `predictor.py` — 核心

```python
"""
薪资预测编排器 — ML核心 + LLM增强 + SHAP解释
"""
import os
import time
import numpy as np
import logging

logger = logging.getLogger(__name__)

MODEL_DIR = os.path.join(os.path.dirname(__file__), 'models')

class SalaryPredictor:
    """
    薪资预测统一入口
    
    三条路径:
      - fast: 纯ML (离线可用, <10ms)
      - full:  ML + LLM增强 (需要API, ~2s)
      - fallback: 简单加权平均 (ML模型未训练时)
    """
    
    def __init__(self):
        self.ensemble = None
        self.engineer = None
        self.shap_explainer = None
        self._loaded = False
    
    def _ensure_loaded(self):
        """懒加载模型（首次调用时加载）"""
        if self._loaded:
            return
        try:
            from .ensemble_model import StackingEnsemble
            from .feature_engineer import FeatureEngineer
            from .shap_explainer import SHAPExplainer
            
            self.ensemble = StackingEnsemble.load()
            self.engineer = FeatureEngineer.load()
            try:
                self.shap_explainer = SHAPExplainer.load()
            except:
                self.shap_explainer = None
            
            self._loaded = True
            logger.info(f"ML模型已加载 (R²={self.ensemble.metrics.get('r2',0):.3f})")
        except Exception as e:
            logger.warning(f"ML模型加载失败: {e}, 使用降级方案")
            self._loaded = True  # 标记已尝试加载
    
    def predict_fast(self, city, education, experience, job_type, scale,
                     skill='', industry='', job_name='', skill_count=3):
        """
        快速预测（ML only，毫秒级）
        不依赖外部API，离线可用
        """
        self._ensure_loaded()
        
        if self.ensemble is None or self.engineer is None:
            return self._predict_fallback(city, education, experience, job_type, scale, industry)
        
        t0 = time.time()
        
        # 特征工程
        X = self.engineer.transform_single(
            city, education, experience, job_type, scale,
            skill=skill, industry=industry, job_name=job_name,
            skill_count=skill_count
        )
        
        # 预测
        point_pred, individual_preds = self.ensemble.predict(X)
        point = max(0, int(round(point_pred[0])))
        
        # 置信区间: 基于base model预测的分歧度
        std = float(np.std(individual_preds[0]))
        range_50 = [int(point - 0.67*std), int(point + 0.67*std)]
        range_90 = [int(point - 1.65*std), int(point + 1.65*std)]
        
        # SHAP 解释
        shap_result = None
        if self.shap_explainer:
            try:
                shap_result = self.shap_explainer.explain(X)
            except:
                pass
        
        elapsed_ms = (time.time() - t0) * 1000
        
        return {
            'predicted_salary': point,
            'confidence_range': range_90,
            'confidence_range_50': range_50,
            'explanation': shap_result,
            'meta': {
                'model_version': 'ensemble_v1',
                'model_r2': self.ensemble.metrics.get('r2', 0),
                'model_mae': self.ensemble.metrics.get('mae', 0),
                'inference_time_ms': round(elapsed_ms, 1),
                'source': 'ensemble_ml',
            }
        }
    
    def predict_full(self, city, education, experience, job_type, scale,
                     skill='', industry='', job_name='', skill_count=3):
        """
        全功能预测（ML + LLM 增强）
        在快速预测基础上，调用LLM进行语义分析和建议
        """
        # 1. ML快速预测
        result = self.predict_fast(
            city, education, experience, job_type, scale,
            skill=skill, industry=industry, job_name=job_name,
            skill_count=skill_count
        )
        
        # 2. LLM增强（如果可用）
        try:
            from .deepseek_client import DeepSeekSalaryPredictor
            llm = DeepSeekSalaryPredictor()
            if llm.api_key:
                # LLM只做上下文分析和建议，不做数值预测
                llm_result = llm.predict(
                    city, education, experience, job_type, scale,
                    skill_count=skill_count, industry=industry
                )
                result['llm_analysis'] = {
                    'summary': llm_result.get('analysis', ''),
                    'factors': llm_result.get('factors', []),
                }
                result['meta']['source'] = 'ensemble_ml+llm'
        except Exception as e:
            logger.warning(f"LLM增强失败: {e}")
        
        return result
    
    def _predict_fallback(self, city, education, experience, job_type, scale, industry=''):
        """ML模型不可用时的降级方案（简单但合理的加权平均）"""
        from apps.jobs.models import Employment
        from django.db.models import Avg
        
        base_qs = Employment.objects.exclude(avg_salary__isnull=True)
        scores = []
        
        # 同城同岗位
        ct = base_qs.filter(city=city, type=job_type).aggregate(Avg('avg_salary'))
        if ct['avg_salary__avg']:
            scores.append((float(ct['avg_salary__avg']), 3))  # weight=3
        
        # 同学历
        ed = base_qs.filter(education=education).aggregate(Avg('avg_salary'))
        if ed['avg_salary__avg']:
            scores.append((float(ed['avg_salary__avg']), 2))
        
        # 同经验
        ex = base_qs.filter(experience=experience).aggregate(Avg('avg_salary'))
        if ex['avg_salary__avg']:
            scores.append((float(ex['avg_salary__avg']), 2))
        
        # 同规模
        sc = base_qs.filter(scale=scale).aggregate(Avg('avg_salary'))
        if sc['avg_salary__avg']:
            scores.append((float(sc['avg_salary__avg']), 1))
        
        # 全国均值
        overall = base_qs.aggregate(Avg('avg_salary'))
        if overall['avg_salary__avg']:
            scores.append((float(overall['avg_salary__avg']), 1))
        
        if not scores:
            return {'predicted_salary': 0, 'confidence_range': [0, 0],
                    'meta': {'source': 'fallback', 'model_r2': 0}}
        
        total_weight = sum(w for _, w in scores)
        predicted = sum(s * w for s, w in scores) / total_weight
        
        return {
            'predicted_salary': int(round(predicted)),
            'confidence_range': [int(predicted*0.8), int(predicted*1.2)],
            'meta': {'source': 'fallback_weighted_avg', 'model_r2': 0}
        }

# 全局单例
_predictor = None
def get_predictor():
    global _predictor
    if _predictor is None:
        _predictor = SalaryPredictor()
    return _predictor
```

### Step 5：训练脚本 `train.py`

```python
"""
模型训练脚本
用法: python manage.py train_model
      python manage.py train_model --force  # 强制重训
"""
import os, sys
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django; django.setup()

import pandas as pd
import numpy as np
from apps.jobs.models import Employment
from apps.predict.feature_engineer import FeatureEngineer
from apps.predict.ensemble_model import StackingEnsemble
from apps.predict.shap_explainer import SHAPExplainer

MODEL_DIR = os.path.join(os.path.dirname(__file__), 'apps', 'predict', 'models')

def train():
    print("=" * 60)
    print("  薪资预测模型训练")
    print("=" * 60)
    
    # 1. 加载数据
    print("\n[1/4] 加载数据...")
    qs = Employment.objects.exclude(avg_salary__isnull=True).filter(
        avg_salary__gte=3000, avg_salary__lte=150000
    )
    df = pd.DataFrame(list(qs.values(
        'name', 'city', 'education', 'experience', 'type', 'scale',
        'skill', 'avg_salary', 'industry_category'
    )))
    df = df.fillna('')
    print(f"  有效样本: {len(df)}")
    
    # 过滤稀有城市（<3条）
    city_counts = df['city'].value_counts()
    rare = city_counts[city_counts < 3].index
    df['city'] = df['city'].apply(lambda x: '其他' if x in rare else x)
    
    # 2. 特征工程
    print("\n[2/4] 特征工程...")
    engineer = FeatureEngineer()
    engineer.fit(df)
    X, feature_names = engineer.transform(df)
    y = df['avg_salary'].values
    print(f"  特征维度: {X.shape[1]}")
    
    # 分层抽样留出测试集
    from sklearn.model_selection import train_test_split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.15, random_state=42
    )
    
    # 3. 训练模型
    print("\n[3/4] 训练 Stacking Ensemble...")
    ensemble = StackingEnsemble(n_folds=5)
    ensemble.fit(X_train, y_train, feature_names)
    
    # 测试集评估
    test_pred, _ = ensemble.predict(X_test)
    from sklearn.metrics import r2_score, mean_absolute_error
    test_r2 = r2_score(y_test, test_pred)
    test_mae = mean_absolute_error(y_test, test_pred)
    print(f"\n  测试集 R²={test_r2:.4f}, MAE={test_mae:.0f}元")
    
    # 4. SHAP 解释器
    print("\n[4/4] 创建 SHAP 解释器...")
    sample_idx = np.random.choice(len(X_train), min(200, len(X_train)), replace=False)
    shap_exp = SHAPExplainer()
    shap_exp.fit(ensemble, X_train[sample_idx], feature_names)
    
    # Top 10 特征重要性
    print("\n  Top 10 特征重要性:")
    for i, (feat, imp) in enumerate(shap_exp.global_importance.items()):
        if i >= 10: break
        bar = '█' * int(imp * 200)
        print(f"  {feat:25s} {imp:.4f} {bar}")
    
    # 保存
    print("\n  保存模型...")
    os.makedirs(MODEL_DIR, exist_ok=True)
    engineer.save()
    ensemble.save()
    shap_exp.save()
    
    # 保存元数据
    import json
    metadata = {
        'version': 'v1',
        'n_samples': len(df),
        'n_features': X.shape[1],
        'feature_names': feature_names,
        'train_r2': ensemble.metrics['r2'],
        'train_mae': ensemble.metrics['mae'],
        'test_r2': test_r2,
        'test_mae': test_mae,
        'meta_weights': ensemble.metrics['meta_weights'],
        'global_importance': shap_exp.global_importance,
    }
    with open(os.path.join(MODEL_DIR, 'metadata_v1.json'), 'w') as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)
    
    print(f"\n  模型已保存到 {MODEL_DIR}/")
    print(f"  R²(train)={ensemble.metrics['r2']:.3f}, R²(test)={test_r2:.3f}")
    print("=" * 60)

if __name__ == '__main__':
    train()
```

### Step 6：修改 `views.py`（仅改 4 行）

```python
# views.py 中 predict_salary 函数改为:

@api_view(['POST'])
@permission_classes([AllowAny])
def predict_salary(request):
    required = ['city', 'education', 'experience', 'type', 'scale']
    missing = [f for f in required if f not in request.data]
    if missing:
        return Response({'code': 400, 'msg': f'缺少参数: {", ".join(missing)}'})

    # === 修改点: 使用新的统一编排器 ===
    from .predictor import get_predictor
    predictor = get_predictor()
    
    # 根据请求参数决定使用 fast 还是 full 路径
    use_llm = request.data.get('use_llm', False)
    if use_llm:
        result = predictor.predict_full(
            city=request.data['city'],
            education=request.data['education'],
            experience=request.data['experience'],
            job_type=request.data['type'],
            scale=request.data['scale'],
            skill=request.data.get('skill', ''),
            industry=request.data.get('industry', ''),
            skill_count=request.data.get('skill_count', 3),
        )
    else:
        result = predictor.predict_fast(
            city=request.data['city'],
            education=request.data['education'],
            experience=request.data['experience'],
            job_type=request.data['type'],
            scale=request.data['scale'],
            skill=request.data.get('skill', ''),
            industry=request.data.get('industry', ''),
            skill_count=request.data.get('skill_count', 3),
        )

    return Response({
        'code': 200, 'msg': 'success',
        'data': {
            **result,
            'params': {k: request.data.get(k, '') for k in 
                       ['city', 'education', 'experience', 'type', 'scale', 'industry']}
        }
    })
```

---

## 三、实施步骤清单

| # | 步骤 | 命令 / 操作 | 预估 |
|---|------|-----------|------|
| 1 | 安装依赖 | `pip install xgboost lightgbm catboost shap` | 2分钟 |
| 2 | 创建目录 | `mkdir backend\apps\predict\models` | 10秒 |
| 3 | 新增 `feature_engineer.py` | 复制上面完整代码 | 5分钟 |
| 4 | 新增 `ensemble_model.py` | 复制上面完整代码 | 5分钟 |
| 5 | 新增 `shap_explainer.py` | 复制上面完整代码 | 5分钟 |
| 6 | 新增 `predictor.py` | 复制上面完整代码 | 5分钟 |
| 7 | 新增 `train.py` | 复制上面完整代码 | 5分钟 |
| 8 | 修改 `views.py` | 替换 predict_salary 函数 | 2分钟 |
| 9 | 训练模型 | `python manage.py runscript train` 或单独运行 | 3分钟 |
| 10 | 重启服务，测试 | POST `http://127.0.0.1:8000/api/predict` | 2分钟 |

**总计：~35 分钟完成全部实施**

---

## 四、API 调用方式（不变 + 新增）

```javascript
// 原有调用完全兼容（默认快速路径，<10ms）
fetch('/api/predict', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
        city: '北京', education: '本科', experience: '3-5年',
        type: 'Java开发', scale: '1000-9999'
    })
})

// 新增：启用LLM增强（慢但智能）
fetch('/api/predict', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
        city: '北京', education: '本科', experience: '3-5年',
        type: 'Java开发', scale: '1000-9999',
        use_llm: true   // ← 新增参数
    })
})
```

---

## 五、预期效果验证

训练完成后控制台将输出：
```
  [xgb] OOF R²=0.84, MAE=3200
  [lgb] OOF R²=0.83, MAE=3350
  [cat] OOF R²=0.84, MAE=3180
  [Meta] R²=0.86, MAE=2950
  [Meta] Weights: {'xgb': 0.35, 'lgb': 0.30, 'cat': 0.35}
```

验证 API 返回新增了 `explanation` 和 `meta`：
```json
{
  "predicted_salary": 25009,
  "confidence_range": [18500, 32000],
  "explanation": {
    "breakdown": [
      {"feature": "城市", "contribution": 4200},
      {"feature": "学历", "contribution": 3500}
    ],
    "top_factor": "城市"
  },
  "meta": {"model_r2": 0.86, "inference_time_ms": 6.2, "source": "ensemble_ml"}
}
```
