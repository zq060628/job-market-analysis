"""
Stacking Ensemble: XGBoost + LightGBM → Ridge Meta-Model
（CatBoost 可选，未安装时自动降级为双模型 Stacking）
"""
import numpy as np
import pickle
import os
import logging

logger = logging.getLogger(__name__)
from sklearn.model_selection import KFold
from sklearn.linear_model import Ridge
from sklearn.metrics import r2_score, mean_absolute_error
import xgboost as xgb
import lightgbm as lgb

MODEL_DIR = os.path.join(os.path.dirname(__file__), 'models')

try:
    from catboost import CatBoostRegressor
    HAS_CATBOOST = True
except ImportError:
    HAS_CATBOOST = False


class StackingEnsemble:
    """Stacking 薪资预测集成模型"""

    def __init__(self, n_folds=5):
        self.n_folds = n_folds
        self.full_models = []     # [(name, trained_model), ...]
        self.meta_model = None    # Ridge
        self.metrics = {}

    @staticmethod
    def _create_base_models():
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
                random_state=42, verbose=-1,
            )),
        ]
        if HAS_CATBOOST:
            models.append(('cat', CatBoostRegressor(
                iterations=500, depth=6, learning_rate=0.03,
                random_seed=42, verbose=False,
            )))
        return models

    def fit(self, X, y, feature_names=None):
        """训练 Stacking Ensemble"""
        n_samples = X.shape[0]
        base_configs = self._create_base_models()
        kf = KFold(n_splits=self.n_folds, shuffle=True, random_state=42)

        oof_preds = np.zeros((n_samples, len(base_configs)))
        fold_models_store = []

        logger.info(f"  训练数据: {n_samples} 条, 特征: {X.shape[1]} 维")
        logger.info(f"  薪资范围: {y.min():.0f} - {y.max():.0f}, 均值: {y.mean():.0f}")

        # Level 0: 训练 base learners
        for i, (name, template) in enumerate(base_configs):
            oof = np.zeros(n_samples)
            fold_models = []

            for train_idx, val_idx in kf.split(X):
                model = pickle.loads(pickle.dumps(template))
                model.fit(X[train_idx], y[train_idx])
                oof[val_idx] = model.predict(X[val_idx])
                fold_models.append(model)

            oof_preds[:, i] = oof
            fold_models_store.append((name, fold_models))

            fold_r2 = r2_score(y, oof)
            fold_mae = mean_absolute_error(y, oof)
            logger.info(f"  [{name:5s}] OOF R2={fold_r2:.4f}, MAE={fold_mae:.0f} 元")

        # Level 1: Meta model
        self.meta_model = Ridge(alpha=1.0)
        self.meta_model.fit(oof_preds, y)
        meta_pred = self.meta_model.predict(oof_preds)

        self.metrics = {
            'r2': round(float(r2_score(y, meta_pred)), 4),
            'mae': round(float(mean_absolute_error(y, meta_pred)), 0),
            'meta_weights': {name: round(float(w), 4)
                             for (name, _), w in zip(base_configs, self.meta_model.coef_)},
        }
        logger.info(f"  [Meta] R2={self.metrics['r2']:.4f}, MAE={self.metrics['mae']:.0f} 元")
        logger.info(f"  [Meta] 权重: {self.metrics['meta_weights']}")

        # 全量 refit
        self.full_models = []
        for name, template in base_configs:
            model = pickle.loads(pickle.dumps(template))
            model.fit(X, y)
            self.full_models.append((name, model))

        return self

    def predict(self, X):
        """返回 (point_prediction_array, individual_predictions_matrix)"""
        preds = []
        for name, model in self.full_models:
            preds.append(model.predict(X))
        mat = np.column_stack(preds)
        point = self.meta_model.predict(mat)
        return point, mat

    def save(self, filepath=None):
        import hashlib
        if filepath is None:
            filepath = os.path.join(MODEL_DIR, 'ensemble_v1.pkl')
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        data = {
            'full_models': self.full_models,
            'meta_model': self.meta_model,
            'metrics': self.metrics,
        }
        with open(filepath, 'wb') as f:
            pickle.dump(data, f)
        # 保存 SHA256 校验和
        hash_path = filepath + '.sha256'
        data_bytes = pickle.dumps(data)
        sha256 = hashlib.sha256(data_bytes).hexdigest()
        with open(hash_path, 'w') as f:
            f.write(sha256)
        logger.info(f"[OK] StackingEnsemble 已保存 → {filepath}")

    @staticmethod
    def load(filepath=None):
        import hashlib
        if filepath is None:
            filepath = os.path.join(MODEL_DIR, 'ensemble_v1.pkl')
        # 验证文件哈希，防止 pickle 反序列化攻击
        hash_path = filepath + '.sha256'
        if os.path.exists(hash_path):
            with open(filepath, 'rb') as f:
                data_bytes = f.read()
            expected = open(hash_path).read().strip()
            actual = hashlib.sha256(data_bytes).hexdigest()
            if expected != actual:
                logger.critical(f"Model file hash mismatch! Expected {expected[:16]}..., got {actual[:16]}...")
                raise RuntimeError(f"模型文件校验失败，文件可能被篡改: {filepath}")
            data = pickle.loads(data_bytes)
        else:
            logger.warning(f"No hash file found for {filepath}, loading without verification. "
                           f"Run save() to generate one.")
            with open(filepath, 'rb') as f:
                data = pickle.load(f)
        obj = StackingEnsemble()
        obj.full_models = data['full_models']
        obj.meta_model = data['meta_model']
        obj.metrics = data.get('metrics', {})
        return obj
