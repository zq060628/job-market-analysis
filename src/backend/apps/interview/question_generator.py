"""
DeepSeek 自适应问题生成器
参考 DeepSeekSalaryPredictor 模式 — 相同的 API 调用方式
根据面试上下文 + 实时情绪/语音信号动态生成追问
"""
import json
import logging
import random
import requests
from django.conf import settings
from .prompts import (
    QUESTION_GENERATOR_SYSTEM,
    FALLBACK_QUESTIONS,
    DIFFICULTY_CONFIG,
)

logger = logging.getLogger(__name__)


class QuestionGenerator:
    """
    自适应面试问题生成器
    根据岗位、回答内容、情绪状态生成下一个问题
    """

    def __init__(self):
        self.api_key = getattr(settings, 'DEEPSEEK_API_KEY', '')
        self.base_url = getattr(settings, 'DEEPSEEK_API_URL', 'https://api.deepseek.com/v1/chat/completions')
        self.model = getattr(settings, 'DEEPSEEK_MODEL', 'deepseek-chat')
        self._asked_questions = []
        self._question_index = 0
        self._phase = 'opening'  # opening → behavioral → technical → stress → closing

    # ========== 初始问题生成 ==========

    def generate_initial_questions(self, position: str, industry: str = '',
                                   difficulty: str = 'medium') -> list:
        """
        生成初始问题批次
        返回: [{text, type, sequence}, ...]
        """
        config = DIFFICULTY_CONFIG.get(difficulty, DIFFICULTY_CONFIG['medium'])
        count = config['question_count']

        if not self.api_key:
            return self._fallback_questions(position, count)

        prompt = f"""为以下岗位面试生成{count}个初始问题：
- 岗位：{position}
- 行业：{industry or '未指定'}
- 难度：{config['description']}
- 压力题数量：{config['stress_questions']}

问题分配：
- 开场题（自我介绍/动机）：1-2题
- 行为面试题（STAR情境）：2-3题
- 技术题（专业能力）：2-3题
- 压力题（挑战/质疑）：{config['stress_questions']}题
- 收尾题：1题

要求：
- 问题简洁（20-60字），中文
- 适合该难度级别
- 不同类型的问题交叉排列（不要连出同类题）

返回JSON: {{"questions": [
  {{"text": "问题内容", "type": "opening|behavioral|technical|stress|closing"}}
]}}"""

        try:
            result = self._call_deepseek(prompt)
            questions = result.get('questions', [])
            self._asked_questions = [q.get('text', '') for q in questions]
            self._question_index = 0
            return [
                {
                    'text': q.get('text', ''),
                    'type': q.get('type', 'behavioral'),
                    'sequence': i + 1,
                }
                for i, q in enumerate(questions[:count])
            ]
        except Exception as e:
            logger.error(f"Question generation failed: {e}")
            return self._fallback_questions(position, count)

    # ========== 自适应追问 ==========

    def generate_follow_up(self, position: str, last_answer: str,
                           expression_state: dict, voice_features: dict,
                           question_history: list) -> dict:
        """
        基于最后回答 + 实时状态生成追问
        返回: {text, type, reason}
        """
        if not self.api_key:
            return self._fallback_follow_up(question_history)

        # 推断压力和阶段
        stress = self._infer_stress(expression_state, voice_features)
        phase = self._determine_phase(question_history)

        context = {
            'position': position,
            'last_answer': last_answer[:300],
            'dominant_emotion': expression_state.get('dominant_emotion', 'neutral'),
            'attention_score': expression_state.get('attention_score', 0.8),
            'stress_level': stress,
            'current_phase': phase,
            'previous_questions': question_history[-3:] if question_history else [],
            'questions_asked_count': len(question_history),
        }

        prompt = f"""基于以下面试上下文，生成下一个追问：

{json.dumps(context, ensure_ascii=False)}

出题规则：
- 当前阶段：{phase}
- 压力水平：{stress}（high→给缓冲题，low→提升难度）
- 如果回答<20字 → 追问"能具体展开说说吗？"
- 情绪显示紧张 → 给肯定和鼓励，降低问题难度
- 情绪显示自信 → 追加深度或挑战题
- 避免与previous_questions重复
- 问题30-60字，中文

返回JSON: {{"question": "问题内容", "type": "opening|behavioral|technical|stress|closing|follow_up", "reason": "追问理由(简短)"}}"""

        try:
            result = self._call_deepseek(prompt)
            q_text = result.get('question', '')
            q_type = result.get('type', 'follow_up')
            reason = result.get('reason', '')

            self._asked_questions.append(q_text)
            self._question_index += 1

            return {
                'text': q_text,
                'type': q_type,
                'reason': reason,
                'sequence': self._question_index,
            }
        except Exception as e:
            logger.error(f"Follow-up generation failed: {e}")
            return self._fallback_follow_up(question_history)

    # ========== 信号推断 ==========

    def _infer_stress(self, expression: dict, voice: dict) -> str:
        """从表情+语音推断压力水平"""
        score = 0
        emotions = expression.get('emotions', {})

        if emotions.get('fear', 0) > 20:
            score += 2
        if emotions.get('sad', 0) > 15:
            score += 1
        if emotions.get('angry', 0) > 10:
            score += 1
        if expression.get('attention_score', 1.0) < 0.4:
            score += 1

        if voice:
            wpm = voice.get('speaking_rate_wpm', 150)
            if wpm > 200 or wpm < 80:
                score += 1
            if voice.get('hesitation_count', 0) > 8:
                score += 1
            if voice.get('pitch_variance', 30) > 60:
                score += 1

        if score >= 4:
            return 'high'
        elif score >= 2:
            return 'medium'
        return 'low'

    def _determine_phase(self, history: list) -> str:
        """根据已问问题数量确定面试阶段"""
        n = len(history)
        if n <= 1:
            return 'opening'
        elif n <= 4:
            return 'behavioral'
        elif n <= 7:
            return 'technical'
        elif n <= 9:
            return 'stress'
        return 'closing'

    # ========== DeepSeek API 调用 ==========

    def _call_deepseek(self, user_prompt: str) -> dict:
        """调用 DeepSeek API（与 DeepSeekSalaryPredictor 相同模式）"""
        resp = requests.post(
            self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": QUESTION_GENERATOR_SYSTEM},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.7,
                "max_tokens": 1000,
                "response_format": {"type": "json_object"},
            },
            timeout=20,
        )
        resp.raise_for_status()
        result = resp.json()
        return json.loads(result['choices'][0]['message']['content'])

    # ========== 回退（API 不可用时） ==========

    def _fallback_questions(self, position: str, count: int) -> list:
        """基于预设题库生成问题（API不可用时）"""
        all_qs = (
            FALLBACK_QUESTIONS['opening'][:2] +
            FALLBACK_QUESTIONS['behavioral'][:3] +
            FALLBACK_QUESTIONS['technical'][:3] +
            FALLBACK_QUESTIONS['stress'][:1] +
            FALLBACK_QUESTIONS['closing'][:1]
        )
        questions = []
        for i, text in enumerate(all_qs[:count]):
            if i == 0:
                qtype = 'opening'
            elif i < 3:
                qtype = 'behavioral'
            elif i < 6:
                qtype = 'technical'
            elif i < count - 1:
                qtype = 'stress'
            else:
                qtype = 'closing'
            questions.append({
                'text': text,
                'type': qtype,
                'sequence': i + 1,
            })
        self._asked_questions = [q['text'] for q in questions]
        self._question_index = 0
        return questions

    def _fallback_follow_up(self, history: list) -> dict:
        """回退追问"""
        n = len(history)
        if n < 3:
            category = 'behavioral' if n > 0 else 'opening'
        elif n < 6:
            category = 'technical'
        else:
            category = random.choice(['stress', 'closing'])

        pool = FALLBACK_QUESTIONS.get(category, FALLBACK_QUESTIONS['behavioral'])
        # 去重
        available = [q for q in pool if q not in history]
        if not available:
            available = pool

        chosen = random.choice(available)
        self._question_index += 1

        return {
            'text': chosen,
            'type': category,
            'reason': '使用预设题库',
            'sequence': self._question_index,
        }
