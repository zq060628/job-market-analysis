"""
特征工程 Pipeline
将 MySQL 原始字段 → 20+ 维数值特征向量
"""
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
import pickle
import os

MODEL_DIR = os.path.join(os.path.dirname(__file__), 'models')

EDUCATION_ORDER = ['学历不限', '大专', '本科', '硕士', '博士']
EXPERIENCE_ORDER = ['在校/应届', '1年以内', '1-3年', '3-5年', '5-10年', '10年以上']
SCALE_ORDER = ['0-20', '20-99', '100-499', '500-999', '1000-9999', '10000+']
EXPERIENCE_YEARS = {'在校/应届': 0.5, '1年以内': 0.5, '1-3年': 2, '3-5年': 4, '5-10年': 7.5, '10年以上': 12}

HOT_KEYWORDS = ['大模型', 'AI', '算法', '架构', 'LLM', '深度学习', '总监', '经理', '高级', '资深', '专家']


class FeatureEngineer:
    """招聘数据特征工程器"""

    def __init__(self):
        self.city_means = {}
        self.type_means = {}
        self.global_mean = 0.0
        self.tfidf = TfidfVectorizer(max_features=100, token_pattern=r'(?u)\b\w+\b')
        self._fitted = False

    def fit(self, df):
        """在训练集上拟合所有编码器"""
        self.global_mean = float(df['avg_salary'].mean())
        m = 10  # smoothing factor for Target Encoding

        for col in ['city', 'type']:
            means = {}
            for val in df[col].dropna().unique():
                subset = df[df[col] == val]
                n = len(subset)
                mean_val = float(subset['avg_salary'].mean())
                means[val] = (n * mean_val + m * self.global_mean) / (n + m)
            setattr(self, f'{col}_means', means)

        # TF-IDF on skills
        skill_texts = df['skill'].fillna('').apply(
            lambda x: ' '.join(str(x).replace(',', ' ').split())
        )
        self.tfidf.fit(skill_texts)

        self._fitted = True
        return self

    def transform(self, df):
        """DataFrame → 特征矩阵 X"""
        if not self._fitted:
            raise ValueError("请先调用 fit()")

        features, col_names = [], []

        # 1. 城市 Target Encoding
        city_enc = df['city'].map(self.city_means).fillna(self.global_mean).values
        features.append(city_enc.reshape(-1, 1))
        col_names.append('city_te')

        # 2. 岗位 Target Encoding
        type_enc = df['type'].map(self.type_means).fillna(self.global_mean).values
        features.append(type_enc.reshape(-1, 1))
        col_names.append('type_te')

        # 3. 学历 Ordinal
        edu_cat = pd.Categorical(df['education'], categories=EDUCATION_ORDER, ordered=True)
        features.append(edu_cat.codes.reshape(-1, 1))
        col_names.append('education_ord')

        # 4. 经验数值
        exp_num = df['experience'].map(EXPERIENCE_YEARS).fillna(2).values
        features.append(exp_num.reshape(-1, 1))
        col_names.append('experience_years')

        # 5. 公司规模 Ordinal
        scale_cat = pd.Categorical(df['scale'], categories=SCALE_ORDER, ordered=True)
        scale_codes = scale_cat.codes.astype(float)
        # -1 (不在列表中的) 映射为中间值
        scale_codes[scale_codes < 0] = 2
        features.append(scale_codes.reshape(-1, 1))
        col_names.append('scale_ord')

        # 6. 技能数量
        skill_cnt = df['skill'].fillna('').apply(
            lambda x: len(str(x).split(',')) if x else 0
        ).values
        features.append(skill_cnt.reshape(-1, 1))
        col_names.append('skill_count')

        # 7. 热门岗位标记
        is_hot = df['name'].fillna('').apply(
            lambda x: 1 if any(k in str(x) for k in HOT_KEYWORDS) else 0
        ).values
        features.append(is_hot.reshape(-1, 1))
        col_names.append('is_hot')

        # 8. 行业 Target Encoding（如果存在）
        if 'industry_category' in df.columns:
            ind_means = {}
            for val in df['industry_category'].dropna().unique():
                subset = df[df['industry_category'] == val]
                if len(subset) > 0:
                    ind_means[val] = float(subset['avg_salary'].mean())
            ind_enc = df['industry_category'].map(ind_means).fillna(self.global_mean).values
            features.append(ind_enc.reshape(-1, 1))
            col_names.append('industry_te')

        # 9. TF-IDF 技能向量
        skill_texts = df['skill'].fillna('').apply(
            lambda x: ' '.join(str(x).replace(',', ' ').split())
        )
        tfidf_mat = self.tfidf.transform(skill_texts).toarray()
        features.append(tfidf_mat)
        for i in range(tfidf_mat.shape[1]):
            col_names.append(f'skill_tfidf_{i}')

        # 10. 交叉特征: 城市×岗位
        cross_ct = city_enc * type_enc / max(self.global_mean, 1)
        features.append(cross_ct.reshape(-1, 1))
        col_names.append('cross_city_type')

        # 11. 交叉特征: 学历×经验
        cross_ee = edu_cat.codes.astype(float) * exp_num
        features.append(cross_ee.reshape(-1, 1))
        col_names.append('cross_edu_exp')

        X = np.hstack(features)
        return X, col_names

    def transform_single(self, city, education, experience, job_type, scale,
                         skill='', industry='', job_name='', skill_count=3):
        """单条预测请求 → 特征向量"""
        df = pd.DataFrame([{
            'city': city, 'education': education, 'experience': experience,
            'type': job_type, 'scale': scale or '100-499',
            'skill': skill or '', 'industry_category': industry or '',
            'name': job_name or '', 'avg_salary': self.global_mean,
        }])
        X, names = self.transform(df)
        return X, names

    def save(self, filepath=None):
        if filepath is None:
            filepath = os.path.join(MODEL_DIR, 'feature_engineer.pkl')
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, 'wb') as f:
            pickle.dump(self, f)
        print(f"[OK] FeatureEngineer 已保存 → {filepath}")

    @staticmethod
    def load(filepath=None):
        if filepath is None:
            filepath = os.path.join(MODEL_DIR, 'feature_engineer.pkl')
        with open(filepath, 'rb') as f:
            return pickle.load(f)
