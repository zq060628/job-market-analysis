"""
公司信息模型 — 行业头部企业信息库
"""
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver


class Company(models.Model):
    """企业信息表"""
    name = models.CharField(max_length=100, verbose_name='公司名称', unique=True)
    slug = models.SlugField(max_length=100, verbose_name='URL标识', unique=True)
    logo = models.ImageField(
        upload_to='companies/logos/', blank=True, null=True,
        verbose_name='公司Logo', help_text='建议 200x200 PNG 透明背景'
    )
    short_name = models.CharField(max_length=50, blank=True, null=True, verbose_name='简称/英文名')
    industry = models.CharField(max_length=50, verbose_name='所属行业（展示用）')
    classifier_industry = models.CharField(
        max_length=50, blank=True, null=True, verbose_name='分类器行业门类',
        help_text='与 Employment 表的 industry_category 对齐，如: 信息传输/软件/IT'
    )
    description = models.TextField(verbose_name='公司介绍', help_text='公司详细介绍')
    founded_year = models.IntegerField(blank=True, null=True, verbose_name='成立年份')
    headquarters = models.CharField(max_length=50, blank=True, null=True, verbose_name='总部城市')
    employee_count = models.CharField(max_length=50, blank=True, null=True, verbose_name='员工规模')
    is_listed = models.BooleanField(default=False, verbose_name='是否上市')
    stock_code = models.CharField(max_length=80, blank=True, null=True, verbose_name='股票代码')
    stock_market = models.CharField(
        max_length=30, blank=True, null=True, verbose_name='上市交易所',
        help_text='如: 上交所/深交所/港交所/纳斯达克/NYSE'
    )
    website = models.URLField(blank=True, null=True, verbose_name='官网')
    tags = models.JSONField(default=list, blank=True, verbose_name='公司标签')
    normalized_name = models.CharField(
        max_length=100, blank=True, null=True, verbose_name='规范化名称',
        help_text='用于与 Employment 表 company 字段模糊匹配的短名称'
    )
    sort_order = models.IntegerField(default=0, verbose_name='排序权重')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'companies'
        verbose_name = '企业信息'
        verbose_name_plural = verbose_name
        ordering = ['sort_order', '-is_listed', 'name']
        indexes = [
            models.Index(fields=['classifier_industry']),
            models.Index(fields=['normalized_name']),
        ]

    def __str__(self):
        return self.name


@receiver(post_delete, sender=Company)
def company_post_delete_cleanup(sender, instance, **kwargs):
    """删除 Company 时清理 Logo 文件（防止磁盘孤儿文件）"""
    if instance.logo:
        try:
            instance.logo.delete(save=False)
        except Exception:
            pass  # 文件可能已被删除或存储不可用
