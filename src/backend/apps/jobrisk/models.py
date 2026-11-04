"""
岗位AI替代风险评估模型 — 风险分析、任务拆解、转型建议
"""
from django.db import models


class JobRiskAnalysis(models.Model):
    """岗位风险分析记录"""

    RISK_LEVEL_CHOICES = (
        ('极低风险', '极低风险'),
        ('低风险', '低风险'),
        ('中风险', '中风险'),
        ('较高风险', '较高风险'),
        ('高风险', '高风险'),
    )

    TREND_CHOICES = (
        ('风险下降', '风险下降'),
        ('风险稳定', '风险稳定'),
        ('风险上升', '风险上升'),
    )

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        'users.Users',
        on_delete=models.CASCADE,
        related_name='job_risk_analyses',
        null=True, blank=True,
        verbose_name='用户'
    )
    job_name = models.CharField(max_length=200, verbose_name='岗位名称')
    jd_text = models.TextField(blank=True, default='', verbose_name='岗位描述')
    city = models.CharField(max_length=50, blank=True, default='', verbose_name='城市')
    industry = models.CharField(max_length=100, blank=True, default='', verbose_name='行业')

    # 综合评分
    risk_score = models.FloatField(default=0, verbose_name='替代风险分数(0-100)')
    risk_level = models.CharField(
        max_length=20, choices=RISK_LEVEL_CHOICES, default='中风险', verbose_name='风险等级'
    )
    trend = models.CharField(
        max_length=20, choices=TREND_CHOICES, default='风险稳定', verbose_name='未来趋势'
    )

    # 比例
    automation_ratio = models.FloatField(default=0, verbose_name='任务自动化比例(%)')
    augmentation_ratio = models.FloatField(default=0, verbose_name='AI增强比例(%)')
    human_only_ratio = models.FloatField(default=0, verbose_name='人类不可替代比例(%)')

    # 详细结果 (JSON)
    dimension_scores = models.JSONField(default=dict, verbose_name='7维度评分')
    # {repetitive, digital, rule_based, ai_maturity, text_data, human_interaction, offline, market_trend}

    task_analysis = models.JSONField(default=list, verbose_name='任务拆解分析')
    # [{task_name, task_type, weight, risk_score, risk_level, explanation}]

    main_reasons = models.JSONField(default=list, verbose_name='主要风险来源')
    explanation = models.TextField(blank=True, default='', verbose_name='风险解释文案')

    suggestions = models.JSONField(default=list, verbose_name='转型建议')
    # [{direction, missing_skills, learning_path, similarity}]

    created_at = models.DateTimeField(auto_now_add=True, verbose_name='分析时间')

    class Meta:
        db_table = 'job_risk_analysis'
        verbose_name = '岗位风险分析'
        verbose_name_plural = verbose_name
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.job_name} — {self.risk_score}分 ({self.risk_level})"

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'job_name': self.job_name,
            'jd_text': self.jd_text,
            'city': self.city,
            'industry': self.industry,
            'risk_score': round(self.risk_score, 1),
            'risk_level': self.risk_level,
            'trend': self.trend,
            'automation_ratio': round(self.automation_ratio, 1),
            'augmentation_ratio': round(self.augmentation_ratio, 1),
            'human_only_ratio': round(self.human_only_ratio, 1),
            'dimension_scores': self.dimension_scores,
            'task_analysis': self.task_analysis,
            'main_reasons': self.main_reasons,
            'explanation': self.explanation,
            'suggestions': self.suggestions,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else '',
        }


class JobTask(models.Model):
    """岗位任务拆解 — 单个任务的风险评分"""

    RISK_LEVEL_CHOICES = JobRiskAnalysis.RISK_LEVEL_CHOICES

    id = models.BigAutoField(primary_key=True)
    analysis = models.ForeignKey(
        JobRiskAnalysis,
        on_delete=models.CASCADE,
        related_name='tasks',
        verbose_name='所属分析',
    )
    task_name = models.CharField(max_length=200, verbose_name='任务名称')
    task_type = models.CharField(max_length=50, verbose_name='任务类型')
    task_weight = models.FloatField(default=0.1, verbose_name='任务权重')
    risk_score = models.FloatField(default=0, verbose_name='任务风险分')
    risk_level = models.CharField(
        max_length=20, choices=RISK_LEVEL_CHOICES, default='中风险', verbose_name='风险等级'
    )

    # 7维度详细评分
    dimensions = models.JSONField(default=dict, verbose_name='维度评分')
    # {repetitive, rule_based, digital, text_data_processing, ai_maturity, human_interaction, offline_dependency}

    explanation = models.TextField(blank=True, default='', verbose_name='风险说明')

    class Meta:
        db_table = 'job_task_risk'
        verbose_name = '任务风险评分'
        verbose_name_plural = verbose_name

    def __str__(self):
        return f"{self.task_name} — {self.risk_score}分"

    def to_dict(self):
        return {
            'id': self.id,
            'task_name': self.task_name,
            'task_type': self.task_type,
            'task_weight': round(self.task_weight, 2),
            'risk_score': round(self.risk_score, 1),
            'risk_level': self.risk_level,
            'dimensions': self.dimensions,
            'explanation': self.explanation,
        }


class CareerTransition(models.Model):
    """职业转型建议库"""

    id = models.BigAutoField(primary_key=True)
    source_job = models.CharField(max_length=200, verbose_name='当前岗位')
    target_job = models.CharField(max_length=200, verbose_name='推荐转型岗位')
    similarity_score = models.FloatField(default=0, verbose_name='转型相似度(0-100)')
    missing_skills = models.JSONField(default=list, verbose_name='缺失技能')
    learning_path = models.TextField(blank=True, default='', verbose_name='学习路径')

    class Meta:
        db_table = 'career_transition'
        verbose_name = '职业转型建议'
        verbose_name_plural = verbose_name

    def __str__(self):
        return f"{self.source_job} → {self.target_job}"

    def to_dict(self):
        return {
            'id': self.id,
            'source_job': self.source_job,
            'target_job': self.target_job,
            'similarity_score': round(self.similarity_score, 1),
            'missing_skills': self.missing_skills,
            'learning_path': self.learning_path,
        }


class StandardJob(models.Model):
    """标准岗位库 — 用于岗位名标准化匹配"""

    id = models.BigAutoField(primary_key=True)
    standard_name = models.CharField(max_length=200, unique=True, verbose_name='标准岗位名称')
    category = models.CharField(max_length=100, verbose_name='岗位类别')
    aliases = models.JSONField(default=list, verbose_name='别名列表')
    typical_tasks = models.JSONField(default=list, verbose_name='典型任务')
    # [{task_name, task_type, typical_weight}]

    class Meta:
        db_table = 'standard_job'
        verbose_name = '标准岗位'
        verbose_name_plural = verbose_name

    def __str__(self):
        return f"{self.standard_name} [{self.category}]"
