"""
职鼠精对话模型 — AI助手会话记录
"""
from django.db import models


class ZhishujingSession(models.Model):
    """职鼠精 AI 助手对话会话"""

    STATUS_CHOICES = (
        ('active', '进行中'),
        ('archived', '已归档'),
    )

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        'users.Users',
        on_delete=models.CASCADE,
        related_name='zhishujing_sessions',
        verbose_name='用户',
    )
    title = models.CharField(max_length=200, default='新对话', verbose_name='会话标题')
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='active', verbose_name='状态'
    )
    messages = models.JSONField(default=list, verbose_name='消息记录')
    # messages 格式:
    # [{"role":"user"|"assistant","content":"...","timestamp":"2026-07-09 12:00:00",
    #   "ability":"salary_prediction"|"career_planning"|..., "source":"deepseek_ai"|"fallback"}, ...]

    # 扩展字段
    tool_calls = models.JSONField(default=list, verbose_name='工具调用记录')
    context_snapshot = models.JSONField(default=dict, verbose_name='上下文快照')

    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'zhishujing_sessions'
        verbose_name = '职鼠精对话会话'
        verbose_name_plural = verbose_name
        ordering = ['-updated_at']

    def __str__(self):
        return f"{self.user.username} - {self.title}"

    def to_dict(self):
        """API 序列化"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'title': self.title,
            'status': self.status,
            'messages': self.messages,
            'message_count': len(self.messages or []),
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else '',
            'updated_at': self.updated_at.strftime('%Y-%m-%d %H:%M:%S') if self.updated_at else '',
        }
