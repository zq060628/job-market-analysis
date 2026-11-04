"""
SHAP 可解释性模块
对 XGBoost 基模型做 Tree SHAP 特征归因
"""
import numpy as np
import pickle
import os
import shap

MODEL_DIR = os.path.join(os.path.dirname(__file__), 'models')

FEATURE_LABELS = {
    'city_te': '城市', 'type_te': '岗位类型', 'education_ord': '学历',
    'experience_years': '经验年数', 'scale_ord': '公司规模',
    'skill_count': '技能数量', 'is_hot': '岗位热度',
    'industry_te': '行业', 'cross_city_type': '城市×岗位',
    'cross_edu_exp': '学历×经验',
}


class SHAPExplainer:
    """基于 XGBoost 的 Tree SHAP 解释器"""

    def __init__(self):
        self.explainer = None
        self.feature_names = []
        self.base_value = 0.0
        self.global_importance = {}

    def fit(self, ensemble, X_sample, feature_names):
        """在 XGBoost 模型上创建 SHAP Explainer

        Args:
            ensemble: 训练好的 StackingEnsemble
            X_sample: 背景样本 (~200条)
            feature_names: 特征名列表
        """
        self.feature_names = list(feature_names)

        # 找到 XGBoost 模型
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

        # 全局重要性
        abs_mean = np.abs(shap_values).mean(axis=0)
        total = float(abs_mean.sum()) or 1.0
        for i, name in enumerate(self.feature_names[:len(abs_mean)]):
            self.global_importance[name] = round(float(abs_mean[i] / total), 4)

        self.global_importance = dict(
            sorted(self.global_importance.items(), key=lambda x: x[1], reverse=True)
        )

    def explain(self, X_single):
        """解释单条预测，返回 SHAP 归因分解"""
        if self.explainer is None:
            return None

        shap_vals = self.explainer.shap_values(X_single)
        n_features = min(len(shap_vals[0]), len(self.feature_names))

        breakdown = []
        for i in range(n_features):
            val = float(shap_vals[0][i])
            if abs(val) > 50:
                name = self.feature_names[i]
                label = FEATURE_LABELS.get(name, name)
                # 跳过 skill_tfidf_* 的技术特征名
                if label.startswith('skill_tfidf_'):
                    continue
                breakdown.append({'feature': label, 'contribution': round(val)})

        breakdown.sort(key=lambda x: abs(x['contribution']), reverse=True)
        top = breakdown[:8]

        return {
            'base_value': round(self.base_value),
            'breakdown': top,
            'top_factor': top[0]['feature'] if top else '未知',
            'global_importance': {
                FEATURE_LABELS.get(k, k): v
                for k, v in list(self.global_importance.items())[:15]
                if not k.startswith('skill_tfidf_')
            },
        }

    def save(self, filepath=None):
        if filepath is None:
            filepath = os.path.join(MODEL_DIR, 'shap_explainer.pkl')
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, 'wb') as f:
            pickle.dump({
                'explainer': self.explainer,
                'feature_names': self.feature_names,
                'base_value': self.base_value,
                'global_importance': self.global_importance,
            }, f)
        print(f"[OK] SHAPExplainer 已保存 → {filepath}")

    @staticmethod
    def load(filepath=None):
        if filepath is None:
            filepath = os.path.join(MODEL_DIR, 'shap_explainer.pkl')
        with open(filepath, 'rb') as f:
            data = pickle.load(f)
        obj = SHAPExplainer()
        obj.explainer = data['explainer']
        obj.feature_names = data['feature_names']
        obj.base_value = data['base_value']
        obj.global_importance = data.get('global_importance', {})
        return obj
