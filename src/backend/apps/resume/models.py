"""
简历模型 — 存储用户上传的简历及AI分析结果
"""
import os
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver


class Resume(models.Model):
    """简历表"""
    FILE_TYPE_CHOICES = (
        ('pdf', 'PDF'),
        ('docx', 'DOCX'),
        ('doc', 'DOC'),
        ('txt', 'TXT'),
    )

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        'users.Users',
        on_delete=models.CASCADE,
        related_name='resumes',
        verbose_name='用户'
    )
    file = models.FileField(upload_to='resumes/%Y/%m/', verbose_name='简历文件')
    original_filename = models.CharField(max_length=255, verbose_name='原始文件名')
    file_type = models.CharField(max_length=10, choices=FILE_TYPE_CHOICES, verbose_name='文件类型')
    raw_text = models.TextField(blank=True, default='', verbose_name='解析后的文本')
    analysis_result = models.JSONField(blank=True, null=True, verbose_name='AI分析结果')
    score = models.IntegerField(blank=True, null=True, verbose_name='综合评分')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='上传时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'resumes'
        verbose_name = '简历'
        verbose_name_plural = verbose_name
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.original_filename}"

    def to_dict(self):
        return {
            'id': self.id,
            'original_filename': self.original_filename,
            'file_type': self.file_type,
            'score': self.score,
            'analysis_result': self.analysis_result,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else '',
            'updated_at': self.updated_at.strftime('%Y-%m-%d %H:%M:%S') if self.updated_at else '',
        }


@receiver(post_delete, sender=Resume)
def resume_post_delete_cleanup(sender, instance, **kwargs):
    """删除 Resume 时清理物理文件（admin/批量删除等路径的安全网）"""
    if instance.file:
        try:
            instance.file.delete(save=False)
        except Exception:
            pass  # 文件可能已被删除或存储不可用
