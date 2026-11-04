"""
薪资预测统一编排器 v2

新架构（三层计算）:
  Layer 1: 能力评分   - CapabilityScorer   - 7维能力画像 → 能力总分
  Layer 2: 市场校准   - MarketCalibrator   - 能力总分 → 市场位置 → 薪资映射
  Layer 3: 确定性融合  - FusionEngine       - 合成最终预测 + 置信度

  Optional: LLM解释   - DeepSeekSalaryAnalyst - 能力分析 + 改进建议（不参与数值）

核心原则:
  - 零随机性: 同一输入→同一输出，无LLM参与数值决策
  - 能力决定位置: 能力得分决定在可比市场中的百分位
  - 市场锚定数值: 真实招聘数据提供薪资基准
"""
import os
import time
import logging
import numpy as np

logger = logging.getLogger(__name__)

MODEL_DIR = os.path.join(os.path.dirname(__file__), 'models')


class SalaryPredictor:
    """薪资预测统一入口 v2 —— 确定性能力画像+市场映射"""

    def __init__(self):
        self.ensemble = None
        self.engineer = None
        self.shap = None
        self._tried_load = False
        self._finder = None
        self._scorer = None
        self._calibrator = None
        self._fusion = None

    # ══════════════════════════════════════════════════════════════
    # 懒加载
    # ══════════════════════════════════════════════════════════════

    def _ensure_loaded(self):
        """懒加载ML模型（兼容旧路径）"""
        if self._tried_load:
            return
        self._tried_load = True
        try:
            from .ensemble_model import StackingEnsemble
            from .feature_engineer import FeatureEngineer
            from .shap_explainer import SHAPExplainer

            self.ensemble = StackingEnsemble.load()
            self.engineer = FeatureEngineer.load()
            try:
                self.shap = SHAPExplainer.load()
            except Exception:
                self.shap = None

            r2 = self.ensemble.metrics.get('r2', 0)
            logger.info(f"[Predictor] ML模型加载成功 (R2={r2:.3f})")
        except Exception as e:
            logger.warning(f"[Predictor] 模型未训练或无模型文件: {e}")

    def _get_finder(self):
        if self._finder is None:
            from .similarity import get_finder
            self._finder = get_finder()
        return self._finder

    def _get_scorer(self):
        if self._scorer is None:
            from .capability_scorer import get_scorer
            self._scorer = get_scorer()
        return self._scorer

    def _get_calibrator(self):
        if self._calibrator is None:
            from .market_calibrator import get_calibrator
            self._calibrator = get_calibrator()
        return self._calibrator

    def _get_fusion(self):
        if self._fusion is None:
            from .fusion_engine import get_engine
            self._fusion = get_engine()
        return self._fusion

    # ══════════════════════════════════════════════════════════════
    # predict_smart: 全新三层架构（推荐）
    # ══════════════════════════════════════════════════════════════

    def predict_smart(self, city, education, experience, job_type, scale,
                      skill='', industry='', job_name='', skill_count=3,
                      use_llm=True,
                      # ── 新增能力维度参数 ──
                      skills=None, competitions=None, internships=None,
                      papers=None, projects=None, certificates=None,
                      school_tier='未知', major_match='未知'):
        """
        智能预测 v2 — 能力画像 + 市场映射

        新参数:
          skills: [{"name":"Java","level":"精通"}, ...]
          competitions: [{"name":"ACM","level":"国际","award":"二等奖"}, ...]
          internships: [{"company":"字节","role":"后端","months":4,"relevant":true}, ...]
          papers: [{"level":"EI","position":"一作","field":"NLP"}, ...]
          projects: [{"name":"xx平台","scale":"中型","role":"主导","tech_depth":"high"}, ...]
          certificates: ["AWS-SAA", "PMP", ...]
          school_tier: "985"/"211"/"双一流"/"普通本科"/"专科"
          major_match: "对口"/"相关"/"跨专业"
        """
        t0 = time.time()

        # ── 兼容旧参数: 如果传了旧版 skill 字符串，自动转换 ──
        has_new_params = any([
            skills, competitions, internships, papers, projects, certificates,
            school_tier != '未知', major_match != '未知',
        ])

        if skill and not skills:
            skills = self._convert_old_skill_format(skill, skill_count)

        # ══════════════════════════════════════════════════════════
        # Layer 1: 能力评分
        # ══════════════════════════════════════════════════════════
        scorer = self._get_scorer()
        capability = scorer.score_all(
            skills=skills,
            competitions=competitions,
            internships=internships,
            papers=papers,
            projects=projects,
            certificates=certificates,
            education=education,
            school_tier=school_tier,
            major_match=major_match,
        )

        # ══════════════════════════════════════════════════════════
        # Layer 2: 市场校准
        # ══════════════════════════════════════════════════════════
        calibrator = self._get_calibrator()
        market = calibrator.calibrate(
            capability_score=capability['total_score'],
            city=city,
            education=education,
            experience=experience,
            job_type=job_type,
            industry=industry or '',
        )

        # ══════════════════════════════════════════════════════════
        # Layer 3: 确定性融合
        # ══════════════════════════════════════════════════════════
        fusion = self._get_fusion()
        params = {
            'city': city, 'education': education, 'experience': experience,
            'job_type': job_type, 'scale': scale, 'industry': industry,
            'job_name': job_name,
        }
        result = fusion.fuse(
            capability_result=capability,
            market_result=market,
            city=city, education=education, experience=experience,
            job_type=job_type, params=params,
        )

        # ══════════════════════════════════════════════════════════
        # Optional: LLM 分析（只做解释，不碰数值）
        # ══════════════════════════════════════════════════════════
        if use_llm:
            try:
                from .deepseek_client import get_analyst
                analyst = get_analyst()
                if analyst.is_available:
                    llm_result = analyst.analyze(
                        capability_profile={
                            'total_score': capability['total_score'],
                            'dimensions': capability['dimensions'],
                        },
                        market_context=result['market_context'],
                        city=city, education=education,
                        experience=experience, job_type=job_type,
                    )
                    if llm_result:
                        result['llm_analysis'] = llm_result
                        result['source'] = 'capability_scoring_v2+llm_analysis'
            except Exception as e:
                logger.warning(f"[Predictor] LLM分析生成失败（不影响预测数值）: {e}")

        # ── 真实岗位参考（用于辅助判断） ──
        if not has_new_params:
            # 无能力数据时，补充相似岗位作为参考
            try:
                finder = self._get_finder()
                similarity = finder.find_similar(
                    city=city, education=education, experience=experience,
                    job_type=job_type, industry=industry, scale=scale,
                    skill=skill, job_name=job_name, top_k=5,
                )
                result['matched_jobs'] = similarity['matched_jobs'][:3]
            except Exception:
                result['matched_jobs'] = []
        else:
            result['matched_jobs'] = []

        # ── 补充参数回显 ──
        result['params'] = params
        result['meta']['total_inference_ms'] = int((time.time() - t0) * 1000)

        return result

    def _convert_old_skill_format(self, skill_str, skill_count):
        """将旧版逗号分隔的技能字符串转为新版格式"""
        if not skill_str:
            return None
        names = [s.strip() for s in str(skill_str).replace(',', '，').split()
                 if len(s.strip()) >= 2]
        if not names:
            return None
        return [{'name': name, 'level': '熟练'} for name in names[:skill_count]]

    # ══════════════════════════════════════════════════════════════
    # predict_fast: ML 快速预测（保留兼容）
    # ══════════════════════════════════════════════════════════════

    def predict_fast(self, city, education, experience, job_type, scale,
                     skill='', industry='', job_name='', skill_count=3):
        """快速预测 — ML only, <10ms, 离线可用（保留旧版兼容）"""
        self._ensure_loaded()

        if self.ensemble is None or self.engineer is None:
            return self._predict_fallback(
                city, education, experience, job_type, scale, industry)

        t0 = time.time()

        X, _ = self.engineer.transform_single(
            city, education, experience, job_type, scale,
            skill=skill, industry=industry, job_name=job_name,
            skill_count=skill_count,
        )

        point_pred, indiv_preds = self.ensemble.predict(X)
        point = max(0, int(round(float(point_pred[0]))))

        std = float(np.std(indiv_preds[0]))
        range_90 = [max(0, int(point - 1.65 * std)), int(point + 1.65 * std)]
        range_50 = [max(0, int(point - 0.67 * std)), int(point + 0.67 * std)]

        elapsed = (time.time() - t0) * 1000

        return {
            'predicted_salary': point,
            'confidence_range': range_90,
            'confidence_range_50': range_50,
            'explanation': None,
            'meta': {
                'model_version': 'ensemble_v1',
                'model_r2': self.ensemble.metrics.get('r2', 0),
                'model_mae': self.ensemble.metrics.get('mae', 0),
                'inference_time_ms': round(elapsed, 1),
                'source': 'ensemble_ml',
            },
        }

    def predict_full(self, city, education, experience, job_type, scale,
                     skill='', industry='', job_name='', skill_count=3,
                     **kwargs):
        """全功能预测 — 直接走 smart 模式"""
        return self.predict_smart(
            city, education, experience, job_type, scale,
            skill=skill, industry=industry, job_name=job_name,
            skill_count=skill_count, use_llm=True,
            **kwargs,
        )

    # ══════════════════════════════════════════════════════════════
    # Fallback: 降级方案
    # ══════════════════════════════════════════════════════════════

    def _predict_fallback(self, city, education, experience, job_type, scale,
                          industry=''):
        """降级方案：基于统计加权"""
        from apps.jobs.models import Employment
        from django.db.models import Avg

        base = Employment.objects.exclude(avg_salary__isnull=True)
        scores = []

        ct = base.filter(city=city, type=job_type).aggregate(Avg('avg_salary'))
        if ct['avg_salary__avg']:
            scores.append((float(ct['avg_salary__avg']), 5))

        if industry:
            ci = base.filter(city=city, industry_category=industry).aggregate(Avg('avg_salary'))
            if ci['avg_salary__avg']:
                scores.append((float(ci['avg_salary__avg']), 4))

        ed = base.filter(education=education).aggregate(Avg('avg_salary'))
        if ed['avg_salary__avg']:
            scores.append((float(ed['avg_salary__avg']), 3))

        ex = base.filter(experience=experience).aggregate(Avg('avg_salary'))
        if ex['avg_salary__avg']:
            scores.append((float(ex['avg_salary__avg']), 2))

        tp = base.filter(type=job_type).aggregate(Avg('avg_salary'))
        if tp['avg_salary__avg']:
            scores.append((float(tp['avg_salary__avg']), 2))

        cc = base.filter(city=city).aggregate(Avg('avg_salary'))
        if cc['avg_salary__avg']:
            scores.append((float(cc['avg_salary__avg']), 1))

        ov = base.aggregate(Avg('avg_salary'))
        if ov['avg_salary__avg']:
            scores.append((float(ov['avg_salary__avg']), 1))

        if not scores:
            return {
                'predicted_salary': 0,
                'confidence_range': [0, 0],
                'confidence_range_50': [0, 0],
                'explanation': None,
                'meta': {
                    'model_version': 'none', 'model_r2': 0, 'model_mae': 0,
                    'inference_time_ms': 0, 'source': 'fallback',
                },
            }

        total_w = sum(w for _, w in scores)
        predicted = sum(s * w for s, w in scores) / total_w
        vals = [s for s, _ in scores]
        spread = (max(vals) - min(vals)) * 0.5 if len(vals) > 1 else predicted * 0.2

        return {
            'predicted_salary': int(round(predicted)),
            'confidence_range': [
                max(0, int(predicted - spread)),
                int(predicted + spread),
            ],
            'confidence_range_50': [
                max(0, int(predicted - spread * 0.6)),
                int(predicted + spread * 0.6),
            ],
            'explanation': None,
            'meta': {
                'model_version': 'fallback_v2', 'model_r2': 0, 'model_mae': 0,
                'inference_time_ms': 0, 'source': 'fallback_weighted_avg',
                'signals_count': len(scores),
            },
        }


# ══════════════════════════════════════════════════════════════════
# 全局单例
# ══════════════════════════════════════════════════════════════════

_predictor = None


def get_predictor():
    global _predictor
    if _predictor is None:
        _predictor = SalaryPredictor()
    return _predictor
