"""
面试模型 — AI模拟视频面试会话、评估数据
参考 Resume 模型模式，核心分析结果用 JSONField 存储
"""
from django.db import models


class InterviewSession(models.Model):
    """面试会话表 — 一次完整面试的所有数据"""
    STATUS_CHOICES = (
        ('pending', '待开始'),
        ('in_progress', '进行中'),
        ('completed', '已完成'),
        ('aborted', '已中断'),
    )

    DIFFICULTY_CHOICES = (
        ('easy', '初级'),
        ('medium', '中级'),
        ('hard', '高级'),
    )

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        'users.Users',
        on_delete=models.CASCADE,
        related_name='interview_sessions',
        verbose_name='用户'
    )
    position = models.CharField(max_length=255, verbose_name='应聘岗位')
    industry = models.CharField(max_length=100, blank=True, default='', verbose_name='行业')
    difficulty = models.CharField(
        max_length=20, choices=DIFFICULTY_CHOICES, default='medium', verbose_name='难度'
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name='状态'
    )

    # 会话时间
    started_at = models.DateTimeField(null=True, blank=True, verbose_name='开始时间')
    ended_at = models.DateTimeField(null=True, blank=True, verbose_name='结束时间')
    duration_seconds = models.IntegerField(default=0, verbose_name='时长(秒)')

    # 综合评分（完成后回填）
    overall_score = models.FloatField(null=True, blank=True, verbose_name='综合评分(0-100)')

    # 5维度评分
    dimension_scores = models.JSONField(null=True, blank=True, verbose_name='维度评分')
    # 格式: {"stress_tolerance": 75, "communication": 82, "confidence": 68,
    #        "emotional_stability": 80, "professional_fit": 73}

    # 对话记录 (Q&A transcript)
    transcript = models.JSONField(null=True, blank=True, verbose_name='对话记录')
    # 格式: [{"role": "interviewer", "content": "...", "timestamp": 0.0},
    #        {"role": "candidate", "content": "...", "timestamp": 5.2,
    #         "voice_features": {"pitch_mean": 210, "speaking_rate_wpm": 145, ...}}]

    # 表情时间线
    expression_timeline = models.JSONField(null=True, blank=True, verbose_name='表情时间线')
    # 格式: [{"timestamp": 0.5, "dominant_emotion": "neutral",
    #         "emotions": {"happy": 0.03, "neutral": 0.85, ...}, "attention_score": 0.78}]

    # 语音特征时间线
    voice_timeline = models.JSONField(null=True, blank=True, verbose_name='语音特征时间线')
    # 格式: [{"timestamp": 5.0, "pitch_mean": 210.5, "pitch_variance": 35.2,
    #         "rms_mean": 0.15, "speaking_rate_wpm": 145, "hesitation_count": 3}]

    # DeepSeek AI 评估报告
    evaluation_report = models.JSONField(null=True, blank=True, verbose_name='AI评估报告')
    # 格式: {"overall_assessment": "...", "strengths": [...], "weaknesses": [...],
    #        "expression_summary": "...", "voice_summary": "...",
    #        "recommendations": [...], "suitability_analysis": "..."}

    # 来源标记
    source = models.CharField(max_length=30, default='deepseek_ai', verbose_name='评估来源')

    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'interview_sessions'
        verbose_name = '面试会话'
        verbose_name_plural = verbose_name
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.position} ({self.get_status_display()})"

    def to_dict(self):
        """API 序列化"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'position': self.position,
            'industry': self.industry,
            'difficulty': self.difficulty,
            'status': self.status,
            'started_at': self.started_at.strftime('%Y-%m-%d %H:%M:%S') if self.started_at else '',
            'ended_at': self.ended_at.strftime('%Y-%m-%d %H:%M:%S') if self.ended_at else '',
            'duration_seconds': self.duration_seconds,
            'overall_score': self.overall_score,
            'dimension_scores': self.dimension_scores,
            'transcript': self.transcript,
            'expression_timeline': self.expression_timeline,
            'voice_timeline': self.voice_timeline,
            'evaluation_report': self.evaluation_report,
            'source': self.source,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else '',
            'updated_at': self.updated_at.strftime('%Y-%m-%d %H:%M:%S') if self.updated_at else '',
        }
