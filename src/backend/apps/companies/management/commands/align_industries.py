"""
行业名称对齐命令 — 将种子数据中的通俗行业名映射到 classifier.py 的12大门类
运行: python manage.py align_industries [--dry-run]
"""
from django.core.management.base import BaseCommand
from apps.companies.models import Company


# 种子数据显示行业名 → classifier.py 行业门类 映射表
INDUSTRY_ALIGN_MAP = {
    '互联网/科技': '信息传输/软件/IT',
    '金融': '金融业',
    '汽车/新能源': '制造业',
    '半导体/芯片': '制造业',
    '医疗健康': '医疗健康',
    '通信': '信息传输/软件/IT',
    '消费/零售': '批发/零售/电商',
    '房地产/建筑': '房地产/建筑',
    '制造/工业': '制造业',
    '物流': '交通运输/物流',
    '教育/培训': '教育/培训',
    'AI/大模型': '信息传输/软件/IT',
    '能源': '能源/环保',
    '传媒/娱乐': '文化/传媒/娱乐',
    '化工': '制造业',
    '钢铁/金属': '制造业',
    '航空航天/军工': '制造业',
    '交通运输': '交通运输/物流',
}

# normalized_name 生成规则: 从公司名中提取最短可识别名称
def generate_normalized_name(name):
    """从公司全称中提取简短名称用于模糊匹配"""
    # 常见后缀模式
    suffixes = [
        '股份有限公司', '有限责任公司', '有限公司', '集团', '控股',
        '技术有限公司', '科技有限公司', '（集团）', '(集团)',
        '国际控股', '（开曼）', '(开曼)',
    ]
    result = name
    for suffix in suffixes:
        result = result.replace(suffix, '')
    return result.strip()


class Command(BaseCommand):
    help = '将 Company 表中的行业名对齐到 classifier.py 的12大门类体系'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='仅预览不实际更新')

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        companies = Company.objects.all()
        updated = 0
        skipped = 0

        self.stdout.write(f'{"[DRY RUN] " if dry_run else ""}开始处理 {companies.count()} 条公司记录...\n')

        for co in companies:
            # 设置 classifier_industry
            mapped = INDUSTRY_ALIGN_MAP.get(co.industry)
            if mapped and co.classifier_industry != mapped:
                if not dry_run:
                    co.classifier_industry = mapped
                self.stdout.write(f'  {"[WOULD] " if dry_run else ""}行业映射: {co.name} | {co.industry} → {mapped}')
                updated += 1
            elif not mapped:
                self.stdout.write(self.style.WARNING(
                    f'  {"[WOULD] " if dry_run else ""}未找到映射: {co.name} | industry={co.industry}'
                ))
                skipped += 1

            # 设置 normalized_name
            norm = generate_normalized_name(co.name)
            if norm != co.name and co.normalized_name != norm:
                if not dry_run:
                    co.normalized_name = norm
                self.stdout.write(f'  {"[WOULD] " if dry_run else ""}名称规范化: {co.name} → {norm}')

            if not dry_run and (mapped or norm != co.name):
                co.save(update_fields=['classifier_industry', 'normalized_name'])

        self.stdout.write(self.style.SUCCESS(
            f'\n{"[DRY RUN] " if dry_run else ""}完成! 更新: {updated}, 跳过: {skipped}'
        ))
