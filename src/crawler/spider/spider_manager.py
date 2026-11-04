"""
爬虫管理器 — 多平台多行业爬取编排
====================================
支持: BOSS直聘(API主力/浏览器降级)、智联、猎聘、前程无忧

用法:
  python spider_manager.py --platforms boss --industry 金融业 --cities 10
  python spider_manager.py --all-platforms --all-industries --cities 5
  python spider_manager.py --platforms boss --backend browser   # 浏览器降级
  python spider_manager.py --platforms boss --backend auto      # 自动切换
"""
import os
import sys
import time
import logging
import argparse

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from industry_keywords import INDUSTRY_KEYWORDS, ALL_KEYWORDS, INDUSTRY_NAMES


class SpiderManager:
    """多平台爬虫编排器"""

    def __init__(self):
        self.results = {}
        self.fallback_triggered = {}  # 记录哪些平台触发了降级

    # ---- BOSS 直聘 ----

    def run_boss_api(self, keywords, cities, output, pages=5, resume=True):
        """运行 BOSS 直聘 API 爬虫（主力方案）"""
        logger.info("=" * 60)
        logger.info("[BOSS API] 启动 API 直连爬虫（主力方案）")
        logger.info("=" * 60)
        try:
            from boss_api_spider import BossAPISpider
            spider = BossAPISpider(
                keywords=keywords,
                cities=None,
                city_count=cities,
                output=output,
                max_pages=pages,
                resume=resume,
            )
            total = spider.run()
            self.results['BOSS直聘(API)'] = total
            return total
        except Exception as e:
            logger.error(f"[BOSS API] 爬虫异常: {e}", exc_info=True)
            return -1  # 负数表示失败

    def run_boss_browser(self, keywords, cities, output):
        """运行 BOSS 直聘浏览器爬虫（降级方案）"""
        logger.warning("=" * 60)
        logger.warning("[BOSS Browser] [WARN] 使用浏览器降级方案，稳定性可能较差")
        logger.warning("=" * 60)
        try:
            from spider import BossZhipinSpider
            spider = BossZhipinSpider(city_count=cities, keywords=keywords)
            total = spider.run()
            self.results['BOSS直聘(浏览器)'] = total
            return total
        except Exception as e:
            logger.error(f"[BOSS Browser] 爬虫异常: {e}", exc_info=True)
            return 0

    def run_boss_auto(self, keywords, cities, output, pages=5, resume=True):
        """自动模式：优先 API，连续 403 后降级浏览器"""
        logger.info("[BOSS Auto] 自动模式：优先 API，异常时降级浏览器")
        result = self.run_boss_api(keywords, cities, output, pages, resume)

        if result < 0:
            # API 完全失败，降级到浏览器
            logger.warning("[BOSS Auto] API 方案失败，自动降级到浏览器方案...")
            self.fallback_triggered['boss'] = True
            result = self.run_boss_browser(keywords, cities, output)
        elif result == 0:
            logger.warning("[BOSS Auto] API 方案返回 0 条数据，尝试浏览器方案...")
            self.fallback_triggered['boss'] = True
            result = self.run_boss_browser(keywords, cities, output)

        return result

    # ---- 通用平台入口 ----

    def run_platform(self, platform_name, keywords, cities, output,
                     backend='api', pages=5, resume=True):
        """运行指定平台爬虫

        Args:
            platform_name: 平台标识 (boss, zhilian, liepin, 51job)
            keywords: 关键词列表
            cities: 城市数量
            output: 输出文件
            backend: 'api' | 'browser' | 'auto' （仅 boss 平台有效）
            pages: 每关键词最大页数
            resume: 是否启用断点续爬
        """
        if platform_name == 'boss':
            if backend == 'browser':
                return self.run_boss_browser(keywords, cities, output)
            elif backend == 'auto':
                return self.run_boss_auto(keywords, cities, output, pages, resume)
            else:  # api (default)
                result = self.run_boss_api(keywords, cities, output, pages, resume)
                if result < 0:
                    logger.error("[BOSS API] API 方案失败，可尝试 --backend browser 或 --backend auto")
                return max(result, 0)

        # 其他平台（框架占位）
        from base_spider import SPIDER_REGISTRY
        spider_cls = SPIDER_REGISTRY.get(platform_name)
        if not spider_cls:
            logger.error(f"未知平台: {platform_name}")
            return 0

        logger.info(f"[{platform_name}] 启动爬虫")
        spider = spider_cls(keywords=keywords, cities=cities, output=output)
        try:
            total = spider.run()
            self.results[platform_name] = total
            return total
        except Exception as e:
            logger.error(f"[{platform_name}] 爬虫异常: {e}")
            return 0

    # ---- 汇总 ----

    def print_summary(self):
        """打印汇总统计"""
        logger.info("\n" + "=" * 60)
        logger.info("  爬取汇总")
        logger.info("=" * 60)
        grand_total = 0
        for platform, count in self.results.items():
            logger.info(f"  {platform:20s}: {count:>8,} 条")
            grand_total += count
        logger.info(f"  {'─' * 28}")
        logger.info(f"  {'合计':20s}: {grand_total:>8,} 条")

        if self.fallback_triggered:
            logger.info(f"  [WARN] 降级触发: {', '.join(self.fallback_triggered.keys())}")
        logger.info("=" * 60)
        return grand_total


def main():
    parser = argparse.ArgumentParser(
        description='全行业多平台招聘数据爬虫管理器',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # API 主力模式（默认）
  python spider_manager.py --all-industries --cities 10

  # 指定行业
  python spider_manager.py --industry 金融业 --industry 医疗健康 --cities 20

  # 浏览器降级模式
  python spider_manager.py --platforms boss --backend browser --cities 5

  # 自动模式（API 优先，失败降级浏览器）
  python spider_manager.py --platforms boss --backend auto --all-industries

  # 全量模式
  python spider_manager.py --full --cities 5

  # 单平台 + 自定义关键词
  python spider_manager.py --platforms boss --keywords "大模型" "AIGC" --cities 10

  # 跑完后质量检查
  python spider_manager.py --all-industries --cities 10 --quality-check
        """
    )
    parser.add_argument('--platforms', type=str, nargs='*', default=['boss'],
                        help='爬取平台 (默认: boss). 可选: boss zhilian liepin 51job')
    parser.add_argument('--all-platforms', action='store_true',
                        help='使用全部可用平台')
    parser.add_argument('--backend', type=str, default='api',
                        choices=['api', 'browser', 'auto'],
                        help='BOSS 后端方案: api(默认,纯请求), browser(浏览器降级), auto(自动切换)')
    parser.add_argument('--industry', type=str, nargs='*',
                        help='指定行业门类（可多个）')
    parser.add_argument('--all-industries', action='store_true',
                        help='爬取全部12个行业')
    parser.add_argument('--full', action='store_true',
                        help='全量模式：120个关键词全部爬取')
    parser.add_argument('--keywords', type=str, nargs='*',
                        help='自定义关键词列表')
    parser.add_argument('--cities', type=int, default=10,
                        help='爬取城市数量 (默认: 10)')
    parser.add_argument('--pages', type=int, default=5,
                        help='每关键词最大页数 (默认: 5)')
    parser.add_argument('--output', type=str, default='job_data.csv',
                        help='输出文件名 (默认: job_data.csv)')
    parser.add_argument('--no-resume', action='store_true',
                        help='禁用断点续爬，强制重新爬取')
    parser.add_argument('--quality-check', action='store_true',
                        help='爬取完成后运行数据质量检查')
    args = parser.parse_args()

    # 解析平台
    if args.all_platforms:
        platforms = ['boss', 'zhilian', 'liepin', '51job']
    else:
        platforms = args.platforms

    # 解析关键词
    if args.keywords:
        keywords = args.keywords
    elif args.industry:
        keywords = []
        for ind in args.industry:
            if ind in INDUSTRY_KEYWORDS:
                keywords.extend(INDUSTRY_KEYWORDS[ind])
            else:
                logger.error(f"未知行业: {ind}")
                logger.info(f"可用: {INDUSTRY_NAMES}")
                sys.exit(1)
        keywords = sorted(set(keywords))
    elif args.all_industries:
        keywords = []
        for ind, kws in INDUSTRY_KEYWORDS.items():
            keywords.extend(kws[:5])  # 每个行业取5个
        keywords = sorted(set(keywords))
    elif args.full:
        keywords = ALL_KEYWORDS
    else:
        keywords = ALL_KEYWORDS[:30]

    logger.info(f"配置: {len(platforms)} 个平台 × {len(keywords)} 个关键词 × {args.cities} 个城市")
    logger.info(f"平台: {platforms}")
    if 'boss' in platforms:
        logger.info(f"BOSS后端: {args.backend}")
    logger.info(f"关键词: {keywords[:10]}{'...' if len(keywords) > 10 else ''}")

    start_time = time.time()
    manager = SpiderManager()

    for platform in platforms:
        output_file = args.output
        if len(platforms) > 1:
            # 多平台时，每个平台输出到独立文件
            base, ext = os.path.splitext(args.output)
            output_file = f"{base}_{platform}{ext}"

        # boss 平台传递 backend/pages/resume 参数
        if platform == 'boss':
            manager.run_platform(
                platform, keywords, args.cities, output_file,
                backend=args.backend, pages=args.pages,
                resume=not args.no_resume,
            )
        else:
            manager.run_platform(platform, keywords, args.cities, output_file)

    elapsed = time.time() - start_time
    logger.info(f"总耗时: {elapsed/60:.1f} 分钟")
    manager.print_summary()

    # 质量检查
    if args.quality_check:
        try:
            from quality_monitor import monitor_csv
            monitor_csv(args.output)
        except ImportError:
            logger.warning("质量监控模块不可用")


if __name__ == '__main__':
    main()
