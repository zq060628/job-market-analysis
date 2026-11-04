# Generated migration: add classifier_industry and normalized_name fields

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('companies', '0002_alter_company_stock_code'),
    ]

    operations = [
        migrations.AddField(
            model_name='company',
            name='classifier_industry',
            field=models.CharField(
                blank=True, max_length=50, null=True,
                verbose_name='分类器行业门类',
                help_text='与 Employment 表的 industry_category 对齐'
            ),
        ),
        migrations.AddField(
            model_name='company',
            name='normalized_name',
            field=models.CharField(
                blank=True, max_length=100, null=True,
                verbose_name='规范化名称',
                help_text='用于与 Employment 表 company 字段模糊匹配的短名称'
            ),
        ),
        migrations.AddIndex(
            model_name='company',
            index=models.Index(fields=['classifier_industry'], name='co_cls_ind_idx'),
        ),
        migrations.AddIndex(
            model_name='company',
            index=models.Index(fields=['normalized_name'], name='co_norm_nm_idx'),
        ),
    ]
