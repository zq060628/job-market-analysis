"""
确定性融合引擎

职责:
  1. 融合能力评分结果和市场校准结果
  2. 生成置信度评估
  3. 输出结构化预测结果

完全确定性——无任何随机因素
"""
import time
import logging

logger = logging.getLogger(__name__)


class FusionEngine:
    """确定性融合引擎"""

    def __init__(self):
        self.version = 'v2_deterministic'

    def fuse(self, capability_result, market_result, city, education, experience,
             job_type, params=None):
        """
        融合能力画像和市场校准，生成最终预测

        Args:
            capability_result: CapabilityScorer.score_all() 的结果
            market_result: MarketCalibrator.calibrate() 的结果
            city, education, experience, job_type: 基础条件
            params: 原始请求参数（用于元数据记录）

        Returns:
            完整的预测结果dict
        """
        t0 = time.time()

        predicted_salary = market_result['predicted_salary']
        confidence_90 = market_result['confidence_90']
        market_percentile = market_result['market_percentile']
        total_score = capability_result['total_score']

        # ── 置信度评估 ──
        # 考虑三个因素: 能力数据完整度、市场样本量、能力得分强度
        completeness = self._assess_data_completeness(capability_result)
        sample_quality = self._assess_sample_quality(market_result)
        score_strength = self._assess_score_strength(total_score)

        # 综合置信度
        confidence = self._calculate_confidence(
            completeness, sample_quality, score_strength
        )

        # ── 生成推理链（确定性文本） ──
        reasoning = self._generate_reasoning(
            capability_result, market_result, predicted_salary,
            city, education, experience, job_type,
        )

        # ── 构建最终结果 ──
        elapsed_ms = int((time.time() - t0) * 1000)

        result = {
            'predicted_salary': predicted_salary,
            'confidence_90': confidence_90,
            'confidence': confidence['level'],
            'confidence_score': confidence['score'],
            'market_percentile': market_percentile,
            'market_position': market_result['market_position'],
            'source': 'capability_scoring_v2',

            # 能力画像
            'capability_profile': {
                'total_score': total_score,
                'dimensions': {
                    name: {
                        'score': dim['score'],
                        'weight': dim['weight'],
                        'detail': dim['detail'],
                    }
                    for name, dim in capability_result['dimensions'].items()
                },
                'breakdown_text': capability_result['breakdown_text'],
            },

            # 市场数据
            'market_context': market_result['market_context'],

            # 推理链
            'reasoning': reasoning,

            # LLM分析（后续由deepseek_client填充）
            'llm_analysis': None,

            # 元数据
            'meta': {
                'engine_version': self.version,
                'inference_time_ms': elapsed_ms,
                'confidence_factors': {
                    'completeness': round(completeness, 2),
                    'sample_quality': round(sample_quality, 2),
                    'score_strength': round(score_strength, 2),
                },
            },
        }

        return result

    def _assess_data_completeness(self, capability_result):
        """
        评估能力数据的完整度
        7个维度中有数据的维度占比
        """
        dims = capability_result['dimensions']
        filled = sum(1 for d in dims.values()
                     if d.get('detail', {}).get('count', 0) > 0
                     or d.get('score', 0) > 10)
        return filled / 7.0

    def _assess_sample_quality(self, market_result):
        """
        评估市场样本质量
        基于可比人群数量和匹配策略
        """
        count = market_result['market_context']['comparable_count']
        strategy = market_result['market_context']['comparable_strategy']

        # 策略分数
        strategy_scores = {
            'exact': 1.0,
            'relax_exp': 0.85,
            'same_city_type': 0.7,
            'same_tier': 0.55,
            'national': 0.35,
            'fallback': 0.15,
        }
        strategy_score = strategy_scores.get(strategy, 0.2)

        # 数量分数: 50以上满分，50以下线性衰减
        count_score = min(1.0, count / 50.0)

        return (strategy_score + count_score) / 2.0

    def _assess_score_strength(self, total_score):
        """
        评估能力得分的置信强度
        极端高分/低分 → 高置信（明确信号）
        中间区域 → 中等置信（模糊区域）
        """
        if total_score >= 70 or total_score <= 25:
            return 1.0
        elif total_score >= 55 or total_score <= 35:
            return 0.7
        else:
            return 0.5  # 中间区域最难判断

    def _calculate_confidence(self, completeness, sample_quality, score_strength):
        """
        综合三维因素计算置信度
        """
        # 加权平均
        conf_score = (
            completeness * 0.30
            + sample_quality * 0.40
            + score_strength * 0.30
        )

        if conf_score >= 0.8:
            level = '高'
        elif conf_score >= 0.55:
            level = '中'
        elif conf_score >= 0.3:
            level = '较低'
        else:
            level = '低（数据稀疏，仅供参考）'

        return {
            'score': round(conf_score, 2),
            'level': level,
        }

    def _generate_reasoning(self, capability_result, market_result, predicted,
                            city, education, experience, job_type):
        """
        生成确定性推理链
        """
        total_score = capability_result['total_score']
        dimensions = capability_result['dimensions']
        market = market_result['market_context']

        # 找出最突出的维度
        dim_scores = [
            (name, dim['score'])
            for name, dim in dimensions.items()
        ]
        dim_scores.sort(key=lambda x: x[1], reverse=True)

        top_dims = [f"{self._dim_label(name)}({score}分)"
                    for name, score in dim_scores[:3] if score > 10]

        low_dims = [f"{self._dim_label(name)}({score}分)"
                     for name, score in dim_scores[-2:] if score < 30]

        parts = [
            f"基于7维能力画像（总分{total_score}/100），在"
            f"{city}{education}{experience}{job_type}"
            f"市场中，{market['comparable_count']}个可比岗位样本校准。",
        ]

        if top_dims:
            parts.append(f"核心优势: {'、'.join(top_dims)}。")

        parts.append(
            f"能力总分映射至市场P{market_result['market_percentile']}分位，"
            f"对应薪资{predicted}元/月，处于{market_result['market_position']}水平。"
        )

        if low_dims:
            parts.append(f"提升空间: {'、'.join(low_dims)}有较大提升潜力。")

        return '\n'.join(parts)

    @staticmethod
    def _dim_label(name):
        """维度名称中文映射"""
        labels = {
            'skills': '技能体系',
            'competitions': '竞赛履历',
            'internships': '实习经历',
            'papers': '论文产出',
            'projects': '项目经验',
            'certificates': '证书',
            'education': '学历层次',
        }
        return labels.get(name, name)


# ══════════════════════════════════════════════════════════════════
# 全局单例
# ══════════════════════════════════════════════════════════════════

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = FusionEngine()
    return _engine
