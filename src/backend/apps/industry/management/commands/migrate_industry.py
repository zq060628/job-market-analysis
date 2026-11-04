"""
Django Management Command: 为 employment 表添加全行业拓展字段 + 回溯分类
用法: python manage.py migrate_industry [--backfill] [--batch-size 500]
"""
from django.core.management.base import BaseCommand
from django.db import connection, transaction
from apps.industry.classifier import classify_industry, classify_batch


ADD_COLUMNS_SQL = """
ALTER TABLE employment
ADD COLUMN IF NOT EXISTS industry_category VARCHAR(50) DEFAULT NULL COMMENT '行业门类',
ADD COLUMN IF NOT EXISTS industry_sub VARCHAR(50) DEFAULT NULL COMMENT '行业子类',
ADD COLUMN IF NOT EXISTS data_source VARCHAR(50) DEFAULT 'BOSS直聘' COMMENT '数据来源',
ADD COLUMN IF NOT EXISTS post_time DATE DEFAULT NULL COMMENT '发布时间',
ADD COLUMN IF NOT EXISTS job_tags TEXT DEFAULT NULL COMMENT '职位标签JSON';
"""

# MySQL 5.x compatible version (no IF NOT EXISTS)
ADD_COLUMNS_SQL_FALLBACK = [
    """ALTER TABLE employment ADD COLUMN industry_category VARCHAR(50) DEFAULT NULL COMMENT '行业门类';""",
    """ALTER TABLE employment ADD COLUMN industry_sub VARCHAR(50) DEFAULT NULL COMMENT '行业子类';""",
    """ALTER TABLE employment ADD COLUMN data_source VARCHAR(50) DEFAULT 'BOSS直聘' COMMENT '数据来源';""",
    """ALTER TABLE employment ADD COLUMN post_time DATE DEFAULT NULL COMMENT '发布时间';""",
    """ALTER TABLE employment ADD COLUMN job_tags TEXT DEFAULT NULL COMMENT '职位标签JSON';""",
]

INDEX_SQLS = [
    "CREATE INDEX idx_industry_cat ON employment(industry_category);",
    "CREATE INDEX idx_post_time ON employment(post_time);",
    "CREATE INDEX idx_city_industry ON employment(city, industry_category);",
]


class Command(BaseCommand):
    help = '为 employment 表添加行业字段并进行回溯分类'

    def add_arguments(self, parser):
        parser.add_argument('--backfill', action='store_true', help='回溯分类已有数据')
        parser.add_argument('--batch-size', type=int, default=500, help='每批处理记录数')
        parser.add_argument('--force', action='store_true', help='强制重新分类(覆盖已有分类)')

    def handle(self, *args, **options):
        # 第1步: 添加字段
        self.stdout.write('=' * 60)
        self.stdout.write('阶段1: 添加数据库字段')
        self.stdout.write('=' * 60)

        self._add_columns()

        # 第2步: 创建索引
        self.stdout.write('\n阶段2: 创建索引')
        self._create_indexes()

        # 第3步: 分类回溯
        if options['backfill']:
            self.stdout.write('\n阶段3: 行业分类回溯')
            self._backfill(options['batch_size'], options['force'])
        else:
            self.stdout.write('\n提示: 使用 --backfill 参数运行行业分类回溯')

        self.stdout.write(self.style.SUCCESS('\n[OK] 迁移完成!'))

    def _add_columns(self):
        """添加新字段"""
        try:
            with connection.cursor() as cursor:
                cursor.execute(ADD_COLUMNS_SQL)
            self.stdout.write(self.style.SUCCESS('字段添加成功 (MySQL 8+)'))
        except Exception:
            # MySQL 5.x fallback
            self.stdout.write('尝试 MySQL 5.x 兼容模式...')
            with connection.cursor() as cursor:
                existing = self._get_existing_columns(cursor)
                for sql in ADD_COLUMNS_SQL_FALLBACK:
                    col_name = self._extract_column_name(sql)
                    if col_name not in existing:
                        try:
                            cursor.execute(sql)
                            self.stdout.write(f'  + 添加字段: {col_name}')
                        except Exception as e:
                            self.stdout.write(self.style.WARNING(f'  ~ 跳过 {col_name}: {e}'))
                    else:
                        self.stdout.write(f'  = 字段已存在: {col_name}')

    def _get_existing_columns(self, cursor):
        """获取现有字段列表"""
        cursor.execute("SHOW COLUMNS FROM employment")
        return {row[0] for row in cursor.fetchall()}

    def _extract_column_name(self, sql):
        """从 ALTER TABLE SQL 中提取字段名"""
        import re
        m = re.search(r'ADD COLUMN\s+(\w+)', sql, re.IGNORECASE)
        return m.group(1) if m else ''

    def _create_indexes(self):
        """创建索引"""
        with connection.cursor() as cursor:
            for sql in INDEX_SQLS:
                try:
                    cursor.execute(sql)
                except Exception:
                    pass  # 索引可能已存在
        self.stdout.write(self.style.SUCCESS('索引创建完成'))

    def _backfill(self, batch_size, force):
        """回溯分类已有的 employment 记录"""
        from apps.jobs.models import Employment

        total = Employment.objects.count()
        if force:
            qs = Employment.objects.all()
        else:
            qs = Employment.objects.filter(industry_category__isnull=True)

        to_process = qs.count()
        if to_process == 0:
            self.stdout.write(self.style.SUCCESS('没有需要分类的记录'))
            return

        self.stdout.write(f'待分类记录: {to_process}/{total}')

        stats = {}
        processed = 0
        offset = 0

        while offset < to_process:
            batch = list(
                qs.values('id', 'name', 'company', 'label', 'type', 'skill')[offset:offset + batch_size]
            )

            if not batch:
                break

            updates = []
            for r in batch:
                cat, sub = classify_industry(
                    name=r['name'] or '',
                    company=r['company'] or '',
                    label=r['label'] or '',
                    job_type=r['type'] or '',
                    skill=r['skill'] or '',
                )
                updates.append((cat, sub, r['id']))
                stats[cat] = stats.get(cat, 0) + 1

            # 批量更新
            with connection.cursor() as cursor:
                for cat, sub, rid in updates:
                    cursor.execute(
                        "UPDATE employment SET industry_category=%s, industry_sub=%s WHERE id=%s",
                        [cat, sub, rid]
                    )

            processed += len(batch)
            self.stdout.write(f'  进度: {processed}/{to_process} ({processed/to_process*100:.1f}%)')

            offset += batch_size

        classified = sum(v for k, v in stats.items() if k != '其他')
        coverage = classified / total * 100 if total > 0 else 0

        self.stdout.write(self.style.SUCCESS(
            f'回溯完成: {classified}/{total} 分类成功 ({coverage:.1f}%)'
        ))
        self.stdout.write('行业分布:')
        for cat, cnt in sorted(stats.items(), key=lambda x: x[1], reverse=True):
            bar = '█' * int(cnt / max(stats.values()) * 30)
            self.stdout.write(f'  {cat:20s} {cnt:6d} {bar}')
