"""
招聘数据模型 - 映射现有 employment 表
"""
from django.db import models


class Employment(models.Model):
    """就业信息表（已存在于MySQL，使用 managed=False）"""
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=255, blank=True, null=True, verbose_name='职位名称')
    region = models.CharField(max_length=255, blank=True, null=True, verbose_name='地区')
    company = models.CharField(max_length=255, blank=True, null=True, verbose_name='公司名称')
    scale = models.CharField(max_length=50, blank=True, null=True, verbose_name='公司规模')
    min_salary = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True, verbose_name='最低薪资')
    max_salary = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True, verbose_name='最高薪资')
    avg_salary = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True, verbose_name='平均薪资')
    education = models.CharField(max_length=50, blank=True, null=True, verbose_name='学历要求')
    experience = models.CharField(max_length=50, blank=True, null=True, verbose_name='工作经验')
    label = models.CharField(max_length=255, blank=True, null=True, verbose_name='职位标签')
    skill = models.TextField(blank=True, null=True, verbose_name='技能要求')
    welfare = models.TextField(blank=True, null=True, verbose_name='福利待遇')
    city = models.CharField(max_length=50, blank=True, null=True, verbose_name='城市')
    type = models.CharField(max_length=50, blank=True, null=True, verbose_name='职位类型')
    # 全行业拓展新增字段
    industry_category = models.CharField(max_length=50, blank=True, null=True, verbose_name='行业门类')
    industry_sub = models.CharField(max_length=50, blank=True, null=True, verbose_name='行业子类')
    data_source = models.CharField(max_length=50, blank=True, null=True, verbose_name='数据来源')
    post_time = models.DateField(blank=True, null=True, verbose_name='发布时间')
    job_tags = models.TextField(blank=True, null=True, verbose_name='职位标签(JSON)')
    is_active = models.BooleanField(default=True, verbose_name='是否活跃')

    class Meta:
        managed = False
        db_table = 'employment'
        verbose_name = '招聘信息'
        verbose_name_plural = verbose_name

    def __str__(self):
        return f"{self.name} - {self.company}"
