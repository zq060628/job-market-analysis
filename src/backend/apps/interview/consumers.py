"""
Django Channels WebSocket Consumer — AI视频面试核心协议处理
处理：帧分析、语音处理、问题流转、评估
"""
import json
import time
import logging
import asyncio
from datetime import datetime
from channels.generic.websocket import AsyncWebsocketConsumer

from .models import InterviewSession
from .analyzers.face import FaceAnalyzer
from .analyzers.voice import VoiceAnalyzer
from .analyzers.evaluator import InterviewEvaluator
from .question_generator import QuestionGenerator
from .prompts import DIFFICULTY_CONFIG

logger = logging.getLogger(__name__)


class InterviewConsumer(AsyncWebsocketConsumer):
    """
    面试 WebSocket Consumer
    连接: ws://host/ws/interview/<session_id>/?token=<jwt_token>
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.session_id = None
        self.session = None
        self.user = None
        self.face_analyzer = None
        self.voice_analyzer = None
        self.question_gen = None
        self.evaluator = None

        # 面试状态
        self.start_time = None
        self.transcript = []
        self.expression_timeline = []
        self.voice_timeline = []
        self.current_question = None
        self.questions_asked = []
        self.is_listening = False
        self._cancelled = False  # 用户主动结束面试标志

    # ===================== 连接管理 =====================

    async def connect(self):
        """WebSocket 连接建立 — JWT 认证"""
        # 从 query string 取 token
        query = self.scope.get('query_string', b'').decode()
        token = ''
        for param in query.split('&'):
            if param.startswith('token='):
                token = param[6:]
                break

        if not token:
            logger.warning(f"WS connect rejected: no token, session={self.scope['url_route']['kwargs'].get('session_id')}")
            await self.close(code=4001)
            return

        try:
            from rest_framework_simplejwt.tokens import AccessToken
            access_token = AccessToken(token)
            from apps.users.models import Users
            self.user = await Users.objects.aget(id=access_token['user_id'])
        except Exception as e:
            logger.warning(f"WS auth failed: {e}")
            await self.close(code=4001)
            return

        self.session_id = self.scope['url_route']['kwargs']['session_id']
        try:
            self.session = await InterviewSession.objects.aget(
                id=self.session_id, user=self.user
            )
        except InterviewSession.DoesNotExist:
            await self.close(code=4004)
            return

        await self.accept()
        logger.info(f"Interview WS connected: user={self.user.username}, session={self.session_id}")

    async def disconnect(self, close_code):
        """断开连接 — 自动保存会话"""
        logger.info(f"Interview WS disconnected: session={self.session_id}, code={close_code}")
        if self.session and self.session.status == 'in_progress':
            try:
                await self._end_session(aborted=True)
            except Exception as e:
                logger.error(f"Failed to end session on disconnect: {e}")

    # ===================== 消息路由 =====================

    async def receive(self, text_data=None, bytes_data=None):
        """接收消息并路由到处理函数"""
        if text_data is None:
            await self._send_error('不支持二进制消息')
            return

        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            await self._send_error('消息格式错误')
            return

        msg_type = data.get('type', '')

        handlers = {
            'start_session': self._handle_start,
            'frame': self._handle_frame,
            'voice_features': self._handle_voice_features,
            'answer_text': self._handle_answer,
            'ready': self._handle_ready,
            'end_session': self._handle_end_request,
        }

        handler = handlers.get(msg_type)
        if handler:
            try:
                await handler(data.get('data', {}))
            except Exception as e:
                logger.exception(f"Handler error for {msg_type}")
                await self._send_error('处理消息时发生内部错误，请稍后重试')
        else:
            await self._send_error(f'未知消息类型: {msg_type}')

    # ===================== DeepFace 预热 =====================

    async def _warmup_deepface(self):
        """后台预热 DeepFace 模型，避免首帧时阻塞过久"""
        try:
            await asyncio.wait_for(
                asyncio.to_thread(self.face_analyzer._ensure_deepface),
                timeout=30.0
            )
            logger.info(f"DeepFace warmup complete for session {self.session_id}")
        except asyncio.TimeoutError:
            logger.warning(f"DeepFace warmup timed out for session {self.session_id}")
        except Exception as e:
            logger.warning(f"DeepFace warmup failed for session {self.session_id}: {e}")

    # ===================== 开始面试 =====================

    async def _handle_start(self, data: dict):
        """开始面试会话"""
        if self.session.status == 'in_progress':
            await self._send_error('面试已在进行中')
            return

        # 更新会话状态
        self.session.status = 'in_progress'
        self.session.started_at = datetime.now()
        self.session.position = data.get('position', self.session.position)
        self.session.industry = data.get('industry', self.session.industry)
        self.session.difficulty = data.get('difficulty', self.session.difficulty)
        await self.session.asave(update_fields=['status', 'started_at', 'position', 'industry', 'difficulty'])

        self.start_time = time.time()
        self._cancelled = False  # 重置取消标志

        # 初始化分析器
        self.face_analyzer = FaceAnalyzer()
        self.voice_analyzer = VoiceAnalyzer()
        self.question_gen = QuestionGenerator()
        self.evaluator = InterviewEvaluator()

        # 后台预热 DeepFace 模型（避免首帧时长时间阻塞）
        asyncio.create_task(self._warmup_deepface())

        # 生成初始问题（在线程池中运行，避免阻塞 event loop）
        config = DIFFICULTY_CONFIG.get(self.session.difficulty, DIFFICULTY_CONFIG['medium'])
        questions = await asyncio.to_thread(
            self.question_gen.generate_initial_questions,
            self.session.position, self.session.industry, self.session.difficulty
        )

        await self.send_json({
            'type': 'session_started',
            'data': {
                'session_id': self.session.id,
                'total_questions': config['question_count'],
                'difficulty': self.session.difficulty,
                'config_description': config['description'],
            }
        })

        # 发送第一个问题
        if questions:
            self.current_question = questions[0]
            self.questions_asked.append(self.current_question)
            await self.send_json({
                'type': 'question',
                'data': self.current_question,
            })
            self.is_listening = True

    # ===================== 帧处理 =====================

    async def _handle_frame(self, data: dict):
        """处理视频帧 — 在线程池中运行DeepFace分析"""
        if not self.is_listening:
            return

        frame_base64 = data.get('image', '')
        timestamp = time.time() - self.start_time if self.start_time else 0

        if not frame_base64:
            return

        # 限制帧大小: 超过 500KB 的 base64 拒绝处理
        if len(frame_base64) > 700000:  # base64 比原始大约 1.33x，700KB ≈ 500KB JPEG
            logger.warning(f"Frame too large: {len(frame_base64)} bytes, ignored")
            return

        # 在线程池中运行同步的 DeepFace 分析
        result = await asyncio.to_thread(
            self.face_analyzer.process_frame, frame_base64, timestamp
        )

        if result:
            self.expression_timeline.append(result)

            # 推送分析结果给前端
            await self.send_json({
                'type': 'face_analysis',
                'data': {
                    'timestamp': result.get('timestamp', timestamp),
                    'dominant_emotion': result.get('dominant_emotion', 'neutral'),
                    'emotion_label': FaceAnalyzer.emotion_label_zh(
                        result.get('dominant_emotion', 'neutral')
                    ),
                    'attention_score': result.get('attention_score', 0.8),
                    'face_detected': result.get('face_detected', False),
                }
            })

    # ===================== 语音特征处理 =====================

    async def _handle_voice_features(self, data: dict):
        """处理前端发送的语音特征"""
        if not self.is_listening:
            return

        timestamp = time.time() - self.start_time if self.start_time else 0
        features = {
            'timestamp': round(timestamp, 1),
            'pitch_mean': data.get('pitch_mean'),
            'pitch_variance': data.get('pitch_variance'),
            'rms_mean': data.get('rms_mean'),
            'rms_variance': data.get('rms_variance'),
            'speaking_rate_wpm': data.get('speaking_rate_wpm'),
            'hesitation_count': data.get('hesitation_count'),
            'filler_word_count': data.get('filler_word_count', 0),
        }

        # 在线程池中分析
        analysis = await asyncio.to_thread(
            self.voice_analyzer.analyze_segment, features
        )

        features.update(analysis)
        self.voice_timeline.append(features)

        # 推送分析结果
        await self.send_json({
            'type': 'voice_analysis',
            'data': {
                'stress_indicator': analysis.get('stress_indicator', 0.5),
                'confidence_level': analysis.get('confidence_level', 0.5),
                'speech_quality': analysis.get('speech_quality', 0.5),
                'anomalies': analysis.get('anomalies', []),
            }
        })

    # ===================== 回答处理 =====================

    async def _handle_answer(self, data: dict):
        """处理候选人的文字回答（来自Web Speech API识别结果）"""
        if not self.current_question:
            return

        text = data.get('text', '')
        if not isinstance(text, str):
            text = str(text) if text is not None else ''
        text = text.strip()
        if not text:
            return

        # 限制回答长度: 超过 5000 字符截断
        if len(text) > 5000:
            text = text[:5000]
            logger.warning(f"Answer text truncated to 5000 chars for session {self.session_id}")

        timestamp = time.time() - self.start_time if self.start_time else 0

        # 保存回答到对话记录
        self.transcript.append({
            'role': 'candidate',
            'content': text,
            'timestamp': round(timestamp, 1),
            'question_id': self.current_question.get('sequence', self.current_question.get('question_id', 0)),
            'question_type': self.current_question.get('type', ''),
            'voice_features': data.get('voice_features', {}),
        })

        self.is_listening = False

        # 如果用户已请求结束，不再生成追问
        if self._cancelled:
            return

        # 获取当前情绪和语音状态
        expr_state = self.expression_timeline[-1] if self.expression_timeline else {}
        voice_state = self.voice_timeline[-1] if self.voice_timeline else {}

        # 在线程池中生成追问（带超时保护，避免长时间阻塞消息处理）
        question_history = [q.get('text', '') for q in self.questions_asked] if self.questions_asked else []
        try:
            next_q = await asyncio.wait_for(
                asyncio.to_thread(
                    self.question_gen.generate_follow_up,
                    self.session.position, text, expr_state, voice_state, question_history
                ),
                timeout=10.0  # 最多等待10秒
            )
        except asyncio.TimeoutError:
            logger.warning(f"Follow-up generation timed out for session {self.session_id}")
            # 超时时使用回退问题
            next_q = self.question_gen._fallback_follow_up(question_history)

        # 再次检查取消标志
        if self._cancelled:
            return

        # 推送单题简要评估
        await self.send_json({
            'type': 'answer_received',
            'data': {
                'question_id': self.current_question.get('sequence', 0),
                'answer_length': len(text),
                'next_question_ready': bool(next_q),
            }
        })

        # 发送追问或提示面试即将结束
        if next_q and next_q.get('text'):
            self.current_question = next_q
            self.questions_asked.append(next_q)

            # 检查是否到收尾阶段
            config = DIFFICULTY_CONFIG.get(self.session.difficulty, DIFFICULTY_CONFIG['medium'])
            if len(self.questions_asked) >= config['question_count']:
                await self.send_json({
                    'type': 'closing_phase',
                    'data': {'message': '即将进入面试收尾阶段'},
                })

            await self.send_json({
                'type': 'question',
                'data': next_q,
            })
            self.is_listening = True
        else:
            # 无更多问题，结束面试
            await self._end_session(aborted=False)

    # ===================== 就绪信号 =====================

    async def _handle_ready(self, data: dict):
        """候选人准备好听下一个问题"""
        self.is_listening = True
        if self.current_question:
            await self.send_json({
                'type': 'question',
                'data': self.current_question,
            })

    # ===================== 结束面试 =====================

    async def _handle_end_request(self, data: dict):
        """候选人主动请求结束面试"""
        self._cancelled = True  # 通知 _handle_answer 停止生成追问
        await self._end_session(aborted=False)

    async def _end_session(self, aborted: bool = False):
        """结束面试会话，保存数据并生成评估"""
        self.is_listening = False

        if not self.session:
            return

        self.session.status = 'completed' if not aborted else 'aborted'
        self.session.ended_at = datetime.now()
        if self.start_time:
            self.session.duration_seconds = int(time.time() - self.start_time)

        self.session.transcript = self.transcript
        self.session.expression_timeline = self.expression_timeline
        self.session.voice_timeline = self.voice_timeline

        # 同步生成评估报告
        if self.transcript and not aborted:
            # 先告知前端正在生成报告
            await self.send_json({
                'type': 'evaluating',
                'data': {'message': '正在生成综合评估报告，请稍候...'}
            })

            # 执行评估（带超时保护，避免阻塞过久）
            try:
                evaluation = await asyncio.wait_for(
                    asyncio.to_thread(self.evaluator.evaluate, self.session),
                    timeout=25.0  # 评估最多等待25秒
                )
                self.session.overall_score = evaluation['overall_score']
                self.session.dimension_scores = evaluation['dimension_scores']
                self.session.evaluation_report = evaluation['evaluation_report']
                self.session.source = evaluation['source']
            except asyncio.TimeoutError:
                logger.warning(f"Evaluation timed out for session {self.session_id}")
                self.session.overall_score = 0
                self.session.dimension_scores = {}
                self.session.evaluation_report = {
                    'overall_assessment': '评估超时，请稍后重试',
                    'strengths': [],
                    'weaknesses': [],
                    'improvement_plan': {},
                }
                self.session.source = 'evaluation_timeout'
            except Exception as e:
                logger.exception(f"Evaluation failed for session {self.session_id}: {e}")
                self.session.overall_score = 0
                self.session.dimension_scores = {}
                self.session.evaluation_report = {
                    'overall_assessment': '评估生成失败，请稍后重试',
                    'strengths': [],
                    'weaknesses': [],
                    'improvement_plan': {},
                }
                self.session.source = 'evaluation_error'

            await self.session.asave(update_fields=[
                'status', 'ended_at', 'duration_seconds',
                'transcript', 'expression_timeline', 'voice_timeline',
                'overall_score', 'dimension_scores', 'evaluation_report', 'source',
            ])

            # 一次性推送完整评估数据（前端无需二次请求）
            await self.send_json({
                'type': 'evaluation_complete',
                'data': {
                    'session_id': self.session.id,
                    'overall_score': self.session.overall_score,
                    'dimension_scores': self.session.dimension_scores,
                    'evaluation_report': self.session.evaluation_report,
                    'source': self.session.source,
                    'position': self.session.position,
                    'duration_seconds': self.session.duration_seconds,
                }
            })
        else:
            await self.session.asave(update_fields=[
                'status', 'ended_at', 'duration_seconds',
                'transcript', 'expression_timeline', 'voice_timeline',
            ])

            if aborted:
                await self.send_json({
                    'type': 'session_aborted',
                    'data': {
                        'message': '面试已中断，部分数据已保存',
                        'session_id': self.session.id,
                    }
                })
            else:
                # 正常结束但无回答记录（用户直接点击结束）
                await self.send_json({
                    'type': 'session_ended',
                    'data': {
                        'session_id': self.session.id,
                        'message': '面试已结束，无回答记录',
                        'position': self.session.position,
                        'duration_seconds': self.session.duration_seconds,
                    }
                })

    # ===================== 辅助方法 =====================

    async def send_json(self, data: dict):
        """发送 JSON 消息（连接关闭时静默失败）"""
        try:
            await self.send(text_data=json.dumps(data, ensure_ascii=False))
        except Exception:
            pass  # 连接已关闭，无法发送

    async def _send_error(self, message: str):
        """发送错误消息"""
        await self.send_json({
            'type': 'error',
            'data': {'message': message}
        })
