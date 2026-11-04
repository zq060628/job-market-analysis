"""
综合评估引擎
整合微表情、语音特征、回答内容三大维度
生成最终面试评分 + DeepSeek AI 定性报告
"""
import json
import logging
import numpy as np
import requests
from django.conf import settings
from .face import FaceAnalyzer
from .voice import VoiceAnalyzer
from ..prompts import (
    EVALUATION_REPORT_SYSTEM,
    EXPRESSION_BASELINE,
    VOICE_BASELINE,
)

logger = logging.getLogger(__name__)


class InterviewEvaluator:
    """
    面试综合评估引擎
    输入：完整面试会话数据
    输出：维度评分 + AI评估报告
    """

    # 评分权重
    WEIGHTS = {
        'content': 0.35,       # 回答内容质量
        'expression': 0.25,    # 微表情
        'voice': 0.25,         # 语音特征
        'interaction': 0.15,   # 交互质量
    }

    def __init__(self):
        self.api_key = getattr(settings, 'DEEPSEEK_API_KEY', '')
        self.base_url = getattr(settings, 'DEEPSEEK_API_URL',
                                'https://api.deepseek.com/v1/chat/completions')
        self.model = getattr(settings, 'DEEPSEEK_MODEL', 'deepseek-chat')
        self.voice_analyzer = VoiceAnalyzer()

    def evaluate(self, session) -> dict:
        """
        执行综合评估
        session: InterviewSession 实例（已含 transcript, expression_timeline, voice_timeline）
        返回：{overall_score, dimension_scores, evaluation_report}
        """
        transcript = session.transcript or []
        expression_timeline = session.expression_timeline or []
        voice_timeline = session.voice_timeline or []

        # 1. 各维度独立评分
        expression_scores = self._score_expressions(expression_timeline)
        voice_scores = self._score_voice_timeline(voice_timeline)
        content_scores = self._score_content(transcript)
        interaction_score = self._score_interaction(transcript, expression_timeline)

        # 2. 加权综合
        dimension_scores = {
            'stress_tolerance': round(
                expression_scores['stress'] * 0.4 +
                voice_scores['stress'] * 0.4 +
                content_scores.get('stress_handling', 50) * 0.2
            ),
            'communication': round(
                content_scores['communication'] * 0.45 +
                voice_scores['communication'] * 0.35 +
                expression_scores['engagement'] * 0.2
            ),
            'confidence': round(
                voice_scores['confidence'] * 0.35 +
                expression_scores['confidence'] * 0.4 +
                content_scores.get('assertiveness', 50) * 0.25
            ),
            'emotional_stability': round(
                expression_scores['stability'] * 0.5 +
                voice_scores['stability'] * 0.3 +
                content_scores.get('consistency', 50) * 0.2
            ),
            'professional_fit': round(
                content_scores['relevance'] * 0.5 +
                content_scores['logic'] * 0.3 +
                voice_scores['engagement'] * 0.2
            ),
        }

        overall_score = round(
            sum(dimension_scores.values()) / len(dimension_scores), 1
        )

        # 3. AI 定性报告
        evaluation_report = None
        source = 'heuristic'
        if self.api_key:
            try:
                evaluation_report = self._generate_ai_report(
                    session.position, transcript,
                    expression_timeline, voice_timeline,
                    dimension_scores, overall_score
                )
                source = 'deepseek_ai'
            except Exception as e:
                logger.error(f"AI evaluation report failed: {e}")
                evaluation_report = self._fallback_report(
                    dimension_scores, expression_timeline, voice_timeline, transcript
                )
                source = 'heuristic_fallback'
        else:
            evaluation_report = self._fallback_report(
                dimension_scores, expression_timeline, voice_timeline, transcript
            )

        return {
            'overall_score': overall_score,
            'dimension_scores': dimension_scores,
            'evaluation_report': evaluation_report,
            'source': source,
        }

    # ===================== 微表情评分 =====================

    def _score_expressions(self, timeline: list) -> dict:
        """从表情时间线计算维度评分"""
        if not timeline:
            return self._default_expression_scores()

        frames_with_emotions = [t for t in timeline if 'emotions' in t and t['emotions']]
        if not frames_with_emotions:
            return self._default_expression_scores()

        # 汇总情绪分布
        all_emotions = {}
        for t in frames_with_emotions:
            for emo, val in t['emotions'].items():
                all_emotions.setdefault(emo, []).append(val)

        avg_emotions = {k: np.mean(v) for k, v in all_emotions.items()}

        fear = avg_emotions.get('fear', 3)
        sad = avg_emotions.get('sad', 3)
        angry = avg_emotions.get('angry', 2)
        happy = avg_emotions.get('happy', 25)
        neutral = avg_emotions.get('neutral', 55)

        # 情绪稳定性：中性+开心占比高=稳定
        positive_ratio = happy + neutral
        negative_ratio = fear + sad + angry
        stability = round(min(100, max(30, positive_ratio * 0.8 + 30 - negative_ratio * 1.5)))

        # 抗压能力（表情维度）：恐惧+悲伤少=抗压强
        stress = round(min(100, max(25, 100 - fear * 2 - sad * 1.5 - angry)))

        # 自信度（表情维度）：开心多+恐惧少=自信
        confidence = round(min(100, max(25, happy * 0.4 + neutral * 0.2 + 45 - fear * 2)))

        # 投入度：注意力分数平均
        attentions = [t.get('attention_score', 0.7) for t in timeline if 'attention_score' in t]
        engagement = round(np.mean(attentions) * 100) if attentions else 60

        # 表情波动性（越小越稳定）
        if len(frames_with_emotions) > 1:
            dominant_seq = [t.get('dominant_emotion', '') for t in frames_with_emotions]
            changes = sum(1 for i in range(1, len(dominant_seq)) if dominant_seq[i] != dominant_seq[i - 1])
            change_rate = changes / (len(dominant_seq) - 1)
            if change_rate > 0.5:
                stability = max(30, stability - 15)  # 情绪变化太快 = 不稳定
        else:
            change_rate = 0

        return {
            'stability': stability,
            'stress': stress,
            'confidence': confidence,
            'engagement': engagement,
            'change_rate': round(change_rate, 2) if isinstance(change_rate, float) else 0,
        }

    # ===================== 语音评分 =====================

    def _score_voice_timeline(self, voice_timeline: list) -> dict:
        """从语音特征时间线计算维度评分"""
        if not voice_timeline:
            return self._default_voice_scores()

        analysis = self.voice_analyzer.analyze_timeline(voice_timeline)

        # 压力：stress_indicator 0→100（反转，越低压力代表分数越高）
        stress = round((1 - analysis['stress_indicator']) * 100)

        # 沟通：speech_quality
        communication = round(analysis['speech_quality'] * 100)

        # 自信：confidence_level
        confidence = round(analysis['confidence_level'] * 100)

        # 情绪稳定性：stress_trend 反相关
        stability = round((1 - analysis['stress_indicator']) * 80 + 20)

        # 投入度：engagement_score
        engagement = round(analysis['engagement_score'] * 100)

        # 如果压力趋势上升，降低稳定性分
        if analysis.get('stress_trend') == 'increasing':
            stability = max(25, stability - 15)

        return {
            'stress': min(100, max(20, stress)),
            'communication': min(100, max(20, communication)),
            'confidence': min(100, max(20, confidence)),
            'stability': min(100, max(20, stability)),
            'engagement': min(100, max(20, engagement)),
        }

    # ===================== 内容评分 =====================

    def _score_content(self, transcript: list) -> dict:
        """启发式内容评分（回退用，完整评分由DeepSeek完成）"""
        answers = [t for t in transcript if t.get('role') == 'candidate']
        if not answers:
            return self._default_content_scores()

        # 平均回答长度
        avg_len = np.mean([len(a.get('content', '')) for a in answers])

        # 沟通：回答长度适中（20-200字）
        if avg_len < 10:
            communication = 30
        elif avg_len < 30:
            communication = 50
        elif avg_len < 200:
            communication = 75
        else:
            communication = 85

        # 逻辑：基于回答数推断（回答越多→越能跟上面试节奏）
        logic = min(85, 45 + len(answers) * 5)

        # 内容相关性（启发式）
        relevance = min(80, 50 + avg_len * 0.3)

        return {
            'communication': round(min(100, communication)),
            'logic': round(min(100, logic)),
            'relevance': round(min(100, relevance)),
            'consistency': 65,
            'stress_handling': 55,
            'assertiveness': 55,
        }

    # ===================== 交互评分 =====================

    def _score_interaction(self, transcript: list, expression_timeline: list) -> int:
        """交互质量评分"""
        score = 60  # baseline

        # 有问答互动
        q_count = len([t for t in transcript if t.get('role') == 'interviewer'])
        a_count = len([t for t in transcript if t.get('role') == 'candidate'])
        if a_count >= q_count - 1:
            score += 10  # 每问都有答

        # 回答速度（响应时间）
        if len(transcript) >= 2:
            # 检查问答时间差
            pairs = []
            for i in range(1, len(transcript)):
                if transcript[i - 1]['role'] == 'interviewer' and transcript[i]['role'] == 'candidate':
                    t_diff = transcript[i].get('timestamp', 0) - transcript[i - 1].get('timestamp', 0)
                    if 1 < t_diff < 30:
                        pairs.append(t_diff)
            if pairs:
                avg_response = np.mean(pairs)
                if avg_response < 5:
                    score += 10  # 快速响应
                elif avg_response < 15:
                    score += 5
                else:
                    score -= 5  # 响应慢

        # 注意力
        attentions = [t.get('attention_score', 0.7) for t in expression_timeline if 'attention_score' in t]
        if attentions:
            avg_attention = np.mean(attentions)
            score += round((avg_attention - 0.5) * 30)

        return min(100, max(20, score))

    # ===================== AI 报告生成 =====================

    def _generate_ai_report(self, position: str, transcript: list,
                            expression_timeline: list, voice_timeline: list,
                            dimension_scores: dict, overall_score: float) -> dict:
        """调用 DeepSeek 生成定性评估报告"""
        summary = {
            'position': position,
            'overall_score': overall_score,
            'dimension_scores': dimension_scores,
            'total_questions': len([t for t in transcript if t.get('role') == 'interviewer']),
            'total_answers': len([t for t in transcript if t.get('role') == 'candidate']),
            'average_answer_length': round(
                np.mean([len(t.get('content', '')) for t in transcript if t.get('role') == 'candidate'] or [0])
            ),
            'dominant_expressions': self._summarize_emotions(expression_timeline),
            'voice_summary': self._summarize_voice(voice_timeline),
            'attention_avg': round(
                np.mean([t.get('attention_score', 0.7) for t in expression_timeline if 'attention_score' in t] or [0.7]), 2
            ),
        }

        prompt = f"""作为资深HR面试评估专家，请根据以下数据生成面试评估报告：

{json.dumps(summary, ensure_ascii=False)}

请返回JSON格式：
{{
    "overall_assessment": "150-200字的整体评价，概括候选人的面试表现、突出亮点和主要不足",
    "strengths": ["3-4个具体优点，每条结合数据说明"],
    "weaknesses": ["3-4个需要改进的方面，每条说明影响"],
    "expression_analysis": "50-80字微表情分析总结，说明情绪稳定性、自信度相关的表情特征",
    "voice_analysis": "50-80字语音语调分析总结，说明语速、音调变化对沟通的影响",
    "content_quality": "50-80字回答内容质量评价，说明逻辑性、专业度、表达清晰度",
    "improvement_plan": {{
        "urgent": ["1-2条面试前必须改进的紧急问题，每条15字以内"],
        "short_term": ["2-3条1-2周内可改善的建议，配合具体练习方法"],
        "long_term": ["1-2条长期发展的建议"]
    }},
    "key_takeaways": ["面试中表现最好的3个时刻或回答"],
    "suitability_score": 0-100,
    "suitability_analysis": "60-100字岗位匹配度分析，说明适合/不适合的原因"
}}"""


        resp = requests.post(
            self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": EVALUATION_REPORT_SYSTEM},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.4,
                "max_tokens": 1500,
                "response_format": {"type": "json_object"},
            },
            timeout=30,
        )
        resp.raise_for_status()
        result = resp.json()
        return json.loads(result['choices'][0]['message']['content'])

    # ===================== 辅助方法 =====================

    def _summarize_emotions(self, timeline: list) -> dict:
        """汇总表情时间线"""
        if not timeline:
            return {'summary': '无数据'}
        from collections import Counter
        dominants = [t.get('dominant_emotion', 'unknown') for t in timeline]
        counter = Counter(dominants)
        total = len(dominants)
        result = {}
        for k, v in counter.most_common(5):
            result[k] = f"{v / total * 100:.0f}%"
        return result

    def _summarize_voice(self, voice_timeline: list) -> dict:
        """汇总语音时间线"""
        if not voice_timeline:
            return {'summary': '无数据'}
        wpms = [v.get('speaking_rate_wpm', 0) for v in voice_timeline if v.get('speaking_rate_wpm')]
        pitches = [v.get('pitch_mean', 0) for v in voice_timeline if v.get('pitch_mean')]
        if wpms:
            return {
                'avg_wpm': round(np.mean(wpms)),
                'wpm_range': f"{min(wpms)}-{max(wpms)}",
                'avg_pitch': round(np.mean(pitches)) if pitches else None,
            }
        return {'summary': '无数据'}

    def _fallback_report(self, dimension_scores: dict, expression_timeline: list,
                         voice_timeline: list, transcript: list = None) -> dict:
        """回退规则报告（API不可用时）— 生成详细的综合评估与分级改进建议"""
        overall = round(sum(dimension_scores.values()) / len(dimension_scores))

        # 维度中文映射与诊断
        dim_labels = {
            'stress_tolerance': '抗压能力',
            'communication': '沟通能力',
            'confidence': '自信度',
            'emotional_stability': '情绪稳定性',
            'professional_fit': '专业匹配度',
        }

        # 根据分数生成详细评价
        strengths = []
        weaknesses = []
        urgent_improvements = []
        short_term_improvements = []
        long_term_improvements = []

        for dim, score in dimension_scores.items():
            label = dim_labels.get(dim, dim)
            if score >= 80:
                strengths.append(f"{label}优秀（{score}分）：该维度表现突出，是候选人的核心优势")
            elif score >= 65:
                strengths.append(f"{label}良好（{score}分）：表现稳定，进一步提升可成为亮点")
            elif score >= 45:
                weaknesses.append(f"{label}一般（{score}分）：存在可察觉的不足，需要针对性训练")
                short_term_improvements.append(self._get_dimension_advice(dim, 'short'))
            else:
                weaknesses.append(f"{label}较弱（{score}分）：是影响面试表现的关键短板")
                urgent_improvements.append(self._get_dimension_advice(dim, 'urgent'))
                short_term_improvements.append(self._get_dimension_advice(dim, 'short'))

        # 长期建议
        long_term_improvements = [
            "定期进行模拟面试训练，培养面试节奏感和临场应变能力",
            "深入学习目标行业知识，建立系统的专业框架，提升回答深度",
        ]

        # 整体评价
        if overall >= 85:
            assessment = f"候选人整体表现优秀（{overall}分），各项能力均衡突出。在面试过程中展现了良好的职业素养和沟通能力，具备较强的岗位匹配度。建议在保持优势的同时，进一步提升专业深度和行业视野。"
        elif overall >= 70:
            assessment = f"候选人整体表现良好（{overall}分），多数维度达到预期水平。沟通表达较为流畅，但在压力情境下略有波动。建议针对薄弱维度进行专项训练，有望在短期内显著提升。"
        elif overall >= 55:
            assessment = f"候选人表现中等（{overall}分），基本完成了面试流程，但多项能力指标存在可改进空间。建议制定系统的面试提升计划，重点关注表达逻辑和自信度培养。"
        else:
            assessment = f"候选人面试表现有待提高（{overall}分），多个关键维度未达预期。建议从基础面试技巧开始，通过充分准备和反复练习来提升整体表现。"

        # 表情分析
        if expression_timeline and len(expression_timeline) > 5:
            emotion_counts = {}
            for t in expression_timeline:
                dom = t.get('dominant_emotion', 'unknown')
                emotion_counts[dom] = emotion_counts.get(dom, 0) + 1
            top_emotion = max(emotion_counts, key=emotion_counts.get)
            emotion_label = FaceAnalyzer.emotion_label_zh(top_emotion)
            expression_analysis = f"面试过程中主要呈现「{emotion_label}」表情，共分析了{len(expression_timeline)}个时间点。建议保持自然微笑和适度的眼神交流，增强亲和力。"
        else:
            expression_analysis = '未采集到足够的表情数据，建议在光线充足的环境下面向摄像头进行面试。'

        # 语音分析
        if voice_timeline:
            wpms = [v.get('speaking_rate_wpm', 0) for v in voice_timeline if v.get('speaking_rate_wpm')]
            if wpms:
                avg_wpm = round(sum(wpms) / len(wpms))
                if avg_wpm > 180:
                    voice_note = f"平均语速{avg_wpm}字/分钟，偏快，建议放慢至120-160字/分钟以显得更沉稳"
                elif avg_wpm < 100:
                    voice_note = f"平均语速{avg_wpm}字/分钟，偏慢，建议适当加快以展现思维敏捷度"
                else:
                    voice_note = f"平均语速{avg_wpm}字/分钟，处于理想范围"
                voice_analysis = f"共采集{len(voice_timeline)}段语音数据。{voice_note}。注意控制语调和停顿节奏，避免长时间沉默或过快表达。"
            else:
                voice_analysis = '语音数据不足，建议在安静环境中清晰表达。'
        else:
            voice_analysis = '未采集到语音数据，无法进行语音分析。'

        # 默认填值
        if not strengths:
            strengths = ["能够完成基本的面试问答流程"]
        if not weaknesses:
            weaknesses = ["建议通过更多练习来发现和改善潜在短板"]
        if not urgent_improvements:
            urgent_improvements = ["面试前做好公司和岗位背景调研，准备3-5个针对性问题"]
        if not short_term_improvements:
            short_term_improvements = [
                "每天进行10分钟模拟问答练习，录音回听自我评估",
                "准备3个STAR法则案例（情境-任务-行动-结果），覆盖不同能力维度",
            ]

        key_takeaways = strengths[:3] if len(strengths) >= 3 else strengths + ["完成全部面试环节"]

        return {
            'overall_assessment': assessment,
            'strengths': strengths,
            'weaknesses': weaknesses,
            'expression_analysis': expression_analysis,
            'voice_analysis': voice_analysis,
            'content_quality': f"共回答了{sum(1 for t in (transcript or []) if t.get('role') == 'candidate')}轮问题。建议使用STAR法则组织回答结构，增强逻辑性和说服力。",
            'improvement_plan': {
                'urgent': urgent_improvements[:2],
                'short_term': short_term_improvements[:3],
                'long_term': long_term_improvements,
            },
            'key_takeaways': key_takeaways,
            'suitability_score': overall,
            'suitability_analysis': f'基于{len(dimension_scores)}个维度的综合评估，候选人当前匹配度为{overall}分。建议针对薄弱环节进行针对性提升后再进行面试。',
        }

    @staticmethod
    def _get_dimension_advice(dim: str, level: str) -> str:
        """根据维度和紧急程度返回具体改进建议"""
        advice_map = {
            'stress_tolerance': {
                'urgent': '进行深呼吸放松训练，面试前做3次深呼吸可有效降低紧张感',
                'short': '每天模拟1次压力面试场景，逐步适应被追问和质疑的感觉',
            },
            'communication': {
                'urgent': '使用STAR法则（情境-任务-行动-结果）重组你的回答结构',
                'short': '录音自己的回答并回听，找出表达不清或啰嗦的地方并修正',
            },
            'confidence': {
                'urgent': '准备并背诵一段30秒的自我介绍，确保开头就给面试官好印象',
                'short': '对着镜子练习回答，注意面部表情和肢体语言的配合',
            },
            'emotional_stability': {
                'urgent': '遇到不会的问题先坦诚承认，再谈自己的理解思路，避免慌乱',
                'short': '录制自己的面试练习视频，观察并改善紧张时的小动作',
            },
            'professional_fit': {
                'urgent': '深入研究目标岗位的JD，逐条对照自己的经验和技能准备案例',
                'short': '阅读行业最新动态和趋势报告，在回答中展现行业视野和思考深度',
            },
        }
        default = {'urgent': '针对该维度进行专项强化训练', 'short': '制定每周提升计划并坚持练习'}
        return advice_map.get(dim, default).get(level, default['short'])

    # ===================== 默认分值 =====================

    @staticmethod
    def _default_expression_scores() -> dict:
        return {'stability': 60, 'stress': 55, 'confidence': 55, 'engagement': 55, 'change_rate': 0}

    @staticmethod
    def _default_voice_scores() -> dict:
        return {'stress': 55, 'communication': 55, 'confidence': 55, 'stability': 55, 'engagement': 55}

    @staticmethod
    def _default_content_scores() -> dict:
        return {
            'communication': 50, 'logic': 50, 'relevance': 50,
            'consistency': 50, 'stress_handling': 50, 'assertiveness': 50,
        }
