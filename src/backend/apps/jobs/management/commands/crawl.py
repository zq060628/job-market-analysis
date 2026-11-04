"""
Django 管理命令: 增量爬虫调度
============================
将爬虫调度集成到 Django 管理体系中，方便在服务器上通过 manage.py 调用。

用法:
  # 日常增量
  python manage.py crawl --mode increment

  # 每周全量
  python manage.py crawl --mode full --cities 25 --pages 5

  # 预演模式
  python manage.py crawl --mode increment --dry-run

  # 查看历史
  python manage.py crawl --history

  # 查看调度统计
  python manage.py crawl --stats

  # 数据库统计
  python manage.py crawl --db-stats

依赖:
  爬虫脚本位于 src/crawler/spider/ 目录下
  需要 pymysql, pandas 等库
"""
import sys
import os
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = '增量爬虫调度任务 — 一键爬取→清洗→入库全流程'

    def add_arguments(self, parser):
        # 运行模式
        parser.add_argument(
            '--mode', type=str, default='increment',
            choices=['full', 'increment', 'retry'],
            help='运行模式: increment=增量(默认), full=全量, retry=重试',
        )
        # 平台
        parser.add_argument(
            '--platforms', nargs='*', default=['boss'],
            help='爬取平台 (默认: boss)',
        )
        parser.add_argument(
            '--all-platforms', action='store_true',
            help='使用全部可用平台',
        )
        # 采集参数
        parser.add_argument(
            '--cities', type=int, default=10,
            help='城市数量 (默认: 10)',
        )
        parser.add_argument(
            '--pages', type=int, default=3,
            help='每关键词页数 (默认: 3)',
        )
        parser.add_argument(
            '--industries', nargs='*',
            help='指定行业门类',
        )
        # 控制
        parser.add_argument(
            '--dry-run', action='store_true',
            help='预演模式，不写入数据库',
        )
        parser.add_argument(
            '--no-resume', action='store_true',
            help='禁用断点续爬',
        )
        # 信息查看
        parser.add_argument(
            '--history', action='store_true',
            help='查看历史运行记录并退出',
        )
        parser.add_argument(
            '--stats', action='store_true',
            help='查看调度统计信息并退出',
        )
        parser.add_argument(
            '--db-stats', action='store_true',
            help='查看数据库当前统计并退出',
        )

    def handle(self, *args, **options):
        # 确定爬虫脚本目录
        # backend/apps/jobs/management/commands/crawl.py
        # → src/backend/ → src/crawler/spider/
        backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        )))
        spider_dir = os.path.join(
            os.path.dirname(backend_dir), 'crawler', 'spider'
        )

        if not os.path.isdir(spider_dir):
            raise CommandError(
                f"爬虫目录不存在: {spider_dir}\n"
                f"请确认项目结构为 src/backend/ 和 src/crawler/spider/"
            )

        sys.path.insert(0, spider_dir)

        # 纯查看模式：不需要爬虫依赖
        if options['history']:
            from scheduler import StateManager
            mgr = StateManager()
            mgr.print_recent(10)
            return

        if options['stats']:
            from scheduler import StateManager
            mgr = StateManager()
            stats = mgr.get_stats()
            self.stdout.write(self.style.SUCCESS(
                f"\n调度统计:\n"
                f"  总运行: {stats['total_runs']}  "
                f"成功: {stats['completed']}  "
                f"失败: {stats['failed']}  "
                f"部分: {stats['partial']}\n"
                f"  成功率: {stats['success_rate']}%\n"
                f"  累计入库: {stats['total_inserted']:,} 条\n"
                f"  累计采集: {stats['total_raw_collected']:,} 条"
            ))
            mgr.print_recent(5)
            return

        if options['db_stats']:
            from upsert_manager import UpsertManager
            mgr = UpsertManager()
            stats = mgr.get_db_stats()
            self.stdout.write(self.style.SUCCESS(
                f"\nemployment 表统计:\n"
                f"  总记录:   {stats['total']:,}\n"
                f"  城市数:   {stats['cities']}\n"
                f"  公司数:   {stats['companies']}\n"
                f"  平均薪资: {stats['avg_salary']:,.0f}\n"
                f"  数据来源: {stats['data_sources']}"
            ))
            if stats['recent_versions']:
                self.stdout.write("  最近版本:")
                for v in stats['recent_versions']:
                    self.stdout.write(f"    {v['version']}: {v['count']:,} 条")
            return

        # 执行模式：导入并运行 ScheduledCrawlJob
        platforms = options['platforms']
        if options['all_platforms']:
            platforms = ['boss', 'liepin', 'zhilian', '51job']

        self.stdout.write(self.style.NOTICE(
            f"启动爬虫调度: mode={options['mode']}, "
            f"platforms={platforms}, cities={options['cities']}, "
            f"pages={options['pages']}"
        ))

        from scheduled_crawl import ScheduledCrawlJob
        job = ScheduledCrawlJob(
            mode=options['mode'],
            platforms=platforms,
            cities=options['cities'],
            pages=options['pages'],
            industries=options['industries'],
            resume=not options['no_resume'],
            dry_run=options['dry_run'],
        )

        try:
            result = job.run()
            status = result.get('status', 'unknown')

            if status == 'completed':
                self.stdout.write(self.style.SUCCESS(
                    f"[OK] 任务完成 (run_id={result.get('run_id')})\n"
                    f"   新增: +{result.get('total_inserted', 0)}  "
                    f"更新: ~{result.get('total_updated', 0)}  "
                    f"耗时: {result.get('elapsed_minutes', 0)}分钟"
                ))
            elif status == 'partial':
                self.stdout.write(self.style.WARNING(
                    f"[WARN] 任务部分完成 (run_id={result.get('run_id')})"
                ))
            else:
                self.stdout.write(self.style.ERROR(
                    f"[ERR] 任务失败: {result.get('reason', '')}"
                ))
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING(
                "[WARN] 用户中断（进度已保存）"
            ))
