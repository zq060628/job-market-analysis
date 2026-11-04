"""
DeepSeek API 薪资分析解释客户端
重构后: LLM 仅负责生成可读的能力分析和改进建议
        不参与数值预测，彻底消除随机性

temperature=0, json_mode=True 确保输出尽可能确定
"""
import json
import logging
from utils.ai_client import get_client

logger = logging.getLogger(__name__)


class DeepSeekSalaryAnalyst:
    """
    AI 薪资分析师 —— 解释而非预测

    职责:
      1. 分析能力画像，指出优势和不足
      2. 基于市场数据给出改进建议
      3. 解读市场定位

    不参与数值预测，不接触"该预测多少薪资"的决策
    """

    SYSTEM_PROMPT = """你是一位中国求职市场职业发展分析师。你的任务是根据求职者的能力画像和市场数据，为其提供职业发展分析和改进建议。

请严格按以下JSON格式返回分析结果：
{
    "summary": "一句话总结（30字以内），概括该求职者的市场定位和竞争力",
    "strengths": ["2-4个具体优势，结合能力画像的具体数据说明"],
    "gaps": ["1-3个可以提升的方面，与同岗位优秀人群对比"],
    "improvement_suggestions": [
        {
            "area": "提升方向",
            "action": "具体可操作的建议",
            "expected_impact": "预估对薪资的提升幅度（如'8-12%'）",
            "difficulty": "低/中/高"
        }
    ],
    "market_interpretation": "对市场定位的解读（50字以内），说明为什么该能力组合在这个市场处于这个位置",
    "career_stage": "初级/成长/成熟/资深/专家"
}

分析原则：
1. 优势和不足必须结合具体的维度得分来说，不能空泛
2. 改进建议必须具体可操作，不能是鸡汤式的"多学习"
3. 市场解读要结合城市、行业、岗位的具体情况
4. 语气积极但有建设性，帮助求职者看到清晰的成长路径
5. 仅返回JSON，不要包含任何其他文字"""

    def __init__(self):
        self._client = get_client()

    @property
    def is_available(self):
        return self._client.is_available

    def analyze(self, capability_profile, market_context, city, education,
                experience, job_type):
        """
        基于确定的预测结果，生成可读的能力分析

        Args:
            capability_profile: CapabilityScorer 的完整输出
            market_context: MarketCalibrator 的 market_context
            city, education, experience, job_type: 基础条件

        Returns:
            dict with summary, strengths, gaps, suggestions, ...
            失败时返回 None
        """
        if not self._client.is_available:
            return None

        user_prompt = self._build_analysis_prompt(
            capability_profile, market_context,
            city, education, experience, job_type,
        )

        result, error = self._client.structured_output(
            messages=[
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,  # 零温度 → 最高确定性
            max_tokens=1200,
            timeout=30,
        )

        if error or not result:
            logger.warning(f"[AI Analyst] API调用失败: {error}")
            return None

        # 验证并返回
        return {
            'summary': str(result.get('summary', '')),
            'strengths': result.get('strengths', []),
            'gaps': result.get('gaps', []),
            'improvement_suggestions': result.get('improvement_suggestions', []),
            'market_interpretation': str(result.get('market_interpretation', '')),
            'career_stage': str(result.get('career_stage', '')),
        }

    def _build_analysis_prompt(self, capability, market, city, education,
                                experience, job_type):
        """构建分析提示词 —— 只包含已有数据，不要求LLM推断新数字"""
        total_score = capability['total_score']
        dimensions = capability['dimensions']

        parts = []

        # 基础画像
        parts.append(f"""## 求职者基础条件
- 目标城市: {city}
- 学历: {education}
- 工作经验: {experience}
- 求职岗位: {job_type}""")

        # 能力画像
        dim_labels = {
            'skills': '技能体系', 'competitions': '竞赛履历',
            'internships': '实习经历', 'papers': '论文产出',
            'projects': '项目经验', 'certificates': '证书',
            'education': '学历层次',
        }

        dim_lines = [f"## 7维能力画像（总分: {total_score}/100）"]
        for key, label in dim_labels.items():
            dim = dimensions.get(key, {})
            score = dim.get('score', 0)
            weight = dim.get('weight', 0)
            detail = dim.get('detail', {})

            if score > 0:
                detail_parts = []
                if detail.get('count', 0) > 0:
                    detail_parts.append(f"数量:{detail['count']}")
                for dk, dv in detail.items():
                    if dk != 'count' and isinstance(dv, (int, float, str)):
                        detail_parts.append(f"{dk}:{dv}")
                detail_str = ', '.join(detail_parts[:3]) if detail_parts else ''
                dim_lines.append(
                    f"- {label}: {score}分（权重{int(weight*100)}%）[{detail_str}]"
                )
            else:
                dim_lines.append(f"- {label}: 暂无数据")
        parts.append('\n'.join(dim_lines))

        # 市场校准数据
        mc_count = market.get('comparable_count', 0)
        mc_strategy = market.get('comparable_strategy', 'unknown')
        mc_p10 = market.get('market_p10', 0)
        mc_p25 = market.get('market_p25', 0)
        mc_p50 = market.get('market_p50', 0)
        mc_p75 = market.get('market_p75', 0)
        mc_p90 = market.get('market_p90', 0)
        salary_line = f'P10={mc_p10} / P25={mc_p25} / P50={mc_p50} / P75={mc_p75} / P90={mc_p90}'
        parts.append(f"""## 市场校准数据
- 可比人群样本: {mc_count} 个岗位
- 匹配策略: {mc_strategy}
- 市场薪资分布: {salary_line} 元/月""")

        # 分析要求
        parts.append("""## 分析要求
请基于以上数据进行分析。注意：
1. 优势和不足要基于具体的能力维度得分
2. 改进建议要具体（如"建议考取AWS SAA认证"而非"多考证"）
3. 市场解读要结合该城市+岗位的具体数据
4. 仅返回JSON""")

        return '\n\n'.join(parts)


# ══════════════════════════════════════════════════════════════════
# 兼容旧接口
# ══════════════════════════════════════════════════════════════════

class DeepSeekSalaryPredictor:
    """
    保留旧类名兼容，内部已全面重构
    现在的作用：不做预测，只做分析
    """

    def __init__(self):
        self._client = get_client()
        self._analyst = DeepSeekSalaryAnalyst()

    @property
    def api_key(self):
        return self._client.api_key

    def predict_with_context(self, city, education, experience, job_type, scale,
                             industry='', skill='', job_name='', skill_count=3,
                             signals=None, matched_jobs=None):
        """
        旧接口兼容 —— 返回空analysis，实际数值由确定性引擎产出
        """
        return {
            "predicted_salary": 0,
            "confidence_range": [0, 0],
            "confidence": "",
            "analysis": "",
            "factors": [],
            "reasoning": "",
            "source": "deprecated — use capability_scoring_v2",
        }

    def predict(self, city, education, experience, job_type, scale,
                skill_count=3, industry=''):
        """旧接口兼容 —— 委托给新架构"""
        from .predictor import get_predictor
        predictor = get_predictor()
        return predictor.predict_smart(
            city=city, education=education, experience=experience,
            job_type=job_type, scale=scale, industry=industry,
            skill_count=skill_count, use_llm=False,
        )


_analyst = None


def get_analyst():
    global _analyst
    if _analyst is None:
        _analyst = DeepSeekSalaryAnalyst()
    return _analyst
