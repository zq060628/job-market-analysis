"""
行业分类模型
"""
from django.db import models


class IndustryCategory(models.Model):
    """行业分类字典表"""
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=50, unique=True, verbose_name='行业门类')
    code = models.CharField(max_length=10, unique=True, verbose_name='分类代码(GB/T 4754)')
    sort_order = models.IntegerField(default=0, verbose_name='排序序号')
    is_active = models.BooleanField(default=True, verbose_name='是否启用')

    class Meta:
        db_table = 'industry_category'
        verbose_name = '行业门类'
        verbose_name_plural = verbose_name

    def __str__(self):
        return f"{self.code} - {self.name}"


class IndustrySubCategory(models.Model):
    """行业子类字典表"""
    id = models.AutoField(primary_key=True)
    parent = models.ForeignKey(
        IndustryCategory, on_delete=models.CASCADE,
        related_name='sub_categories', verbose_name='所属门类'
    )
    name = models.CharField(max_length=50, verbose_name='子类名称')
    sort_order = models.IntegerField(default=0, verbose_name='排序序号')
    is_active = models.BooleanField(default=True, verbose_name='是否启用')

    class Meta:
        db_table = 'industry_sub_category'
        verbose_name = '行业子类'
        verbose_name_plural = verbose_name
        constraints = [
            models.UniqueConstraint(fields=['parent', 'name'], name='unique_parent_sub_name'),
        ]

    def __str__(self):
        return f"{self.parent.name} → {self.name}"
