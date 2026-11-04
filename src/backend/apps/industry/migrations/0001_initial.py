"""
行业分类字典表初始迁移
"""
from django.db import migrations, models


def seed_industry_categories(apps, schema_editor):
    """初始化行业分类数据"""
    IndustryCategory = apps.get_model('industry', 'IndustryCategory')
    IndustrySubCategory = apps.get_model('industry', 'IndustrySubCategory')

    categories_data = [
        ('I', '信息传输/软件/IT', 1, [
            '软件/互联网', '人工智能/大数据', '云计算/基础设施', '移动/游戏开发',
        ]),
        ('J', '金融业', 2, [
            '银行', '证券/基金/期货', '保险', '金融科技',
        ]),
        ('C', '制造业', 3, [
            '电子/半导体', '汽车制造', '机械/设备', '化工/材料',
        ]),
        ('Q', '医疗健康', 4, [
            '医疗服务', '医药/生物技术', '医疗器械',
        ]),
        ('P', '教育/培训', 5, [
            'K12/基础教育', '高等教育/科研', '职业培训', '在线教育',
        ]),
        ('F', '批发/零售/电商', 6, [
            '电子商务', '传统零售', '批发/贸易',
        ]),
        ('K', '房地产/建筑', 7, [
            '房地产开发', '建筑工程', '装修/物业',
        ]),
        ('G', '交通运输/物流', 8, [
            '快递/物流', '客运/出行',
        ]),
        ('D', '能源/环保', 9, [
            '新能源', '传统能源', '环保服务',
        ]),
        ('R', '文化/传媒/娱乐', 10, [
            '广告/营销/公关', '影视/传媒', '游戏/电竞', '新媒体/MCN',
        ]),
        ('H', '住宿/餐饮/旅游', 11, [
            '餐饮服务', '酒店/旅游',
        ]),
        ('S', '政府/非营利/科研', 12, [
            '政府/公共管理', '科研机构', '非营利组织',
        ]),
    ]

    for code, name, sort, subs in categories_data:
        cat = IndustryCategory.objects.create(code=code, name=name, sort_order=sort)
        for i, sub_name in enumerate(subs):
            IndustrySubCategory.objects.create(
                parent=cat, name=sub_name, sort_order=i + 1
            )


class Migration(migrations.Migration):
    initial = True
    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='IndustryCategory',
            fields=[
                ('id', models.AutoField(primary_key=True, serialize=False)),
                ('name', models.CharField(max_length=50, unique=True, verbose_name='行业门类')),
                ('code', models.CharField(max_length=10, unique=True, verbose_name='分类代码')),
                ('sort_order', models.IntegerField(default=0, verbose_name='排序序号')),
                ('is_active', models.BooleanField(default=True, verbose_name='是否启用')),
            ],
            options={'db_table': 'industry_category', 'verbose_name': '行业门类', 'verbose_name_plural': '行业门类'},
        ),
        migrations.CreateModel(
            name='IndustrySubCategory',
            fields=[
                ('id', models.AutoField(primary_key=True, serialize=False)),
                ('name', models.CharField(max_length=50, verbose_name='子类名称')),
                ('sort_order', models.IntegerField(default=0, verbose_name='排序序号')),
                ('is_active', models.BooleanField(default=True, verbose_name='是否启用')),
                ('parent', models.ForeignKey(
                    on_delete=models.CASCADE, related_name='sub_categories',
                    to='industry.industrycategory', verbose_name='所属门类'
                )),
            ],
            options={
                'db_table': 'industry_sub_category',
                'verbose_name': '行业子类',
                'verbose_name_plural': '行业子类',
                'unique_together': {('parent', 'name')},
            },
        ),
        migrations.RunPython(seed_industry_categories, migrations.RunPython.noop),
    ]
