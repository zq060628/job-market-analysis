"""
定时爬取任务 — 增量调度主入口
============================
替代手动逐脚本执行，提供一键式爬取→清洗→入库全流程自动化。

运行模式:
  增量 (increment): 日常定时任务，少量城市 + 少页数，快速更新  [每日]
  全量 (full):      深度采集，多城市 + 多页数，完整刷新          [每周/月]
  重试 (retry):     重试上次失败的任务组合                        [手动/自动]

用法:
  # 日常增量（推荐每日凌晨2点）
  python scheduled_crawl.py --mode increment --cities 10 --pages 3

  # 每周全量刷新
  python scheduled_crawl.py --mode full --cities 25 --pages 5

  # 自定义平台
  python scheduled_crawl.py --mode increment --platforms boss --cities 15

  # 预演模式（不写数据库）
  python scheduled_crawl.py --mode increment --dry-run

  # 重试上次失败
  python scheduled_crawl.py --mode retry

  # 查看历史运行记录
  python scheduled_crawl.py --history

Windows 任务计划程序:
  触发: 每日 2:00 AM
  程序: python
  参数: scheduled_crawl.py --mode increment --cities 10 --pages 3
  起始于: spider 目录
"""
import os
import sys
import json
import time
import logging
import argparse
from datetime import datetime
from typing import List, Dict, Optional

# 确保可以 import 同目录模块
SPIDER_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SPIDER_DIR)

from scheduler import StateManager, IncrementDetector
from industry_keywords import INDUSTRY_KEYWORDS, ALL_KEYWORDS, INDUSTRY_NAMES

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler(
            os.path.join(SPIDER_DIR, 'scheduler.log'),
            encoding='utf-8',
        ),
        logging.StreamHandler(),
    ]
)
logger = logging.getLogger(__name__)


# ============================================================
# 调度任务
# ============================================================

class ScheduledCrawlJob:
    """
    一次完整的定时爬取任务。

    执行流程（4 个阶段）:

      Phase 1 —  采集 (Collect)
        ├── BossAPISpider:  成熟 API 方案
        ├── LiepinSpider:   猎聘（待实现）
        ├── ZhilianSpider:  智联（待实现）
        └── 51jobSpider:    前程无忧（待实现）
        → 输出: raw_{platform}_{run_id}.csv

      Phase 2 —  清洗与合并 (Clean & Merge)
        ├── 薪资格式标准化 (clean.py)
        ├── 跨平台去重 (name + company + city)
        ├── 行业分类 (classifier)
        └── 质量检查 (DataQualityMonitor)
        → 输出: clean_{run_id}.csv

      Phase 3 —  入库 (Load)
        ├── UpsertManager → MySQL (增量 Upsert)
        └── to_hdfs.py → HDFS 模拟存储
        → 输出: MySQL employment 表 + /data/hdfs/

      Phase 4 —  报告 (Report)
        └── 汇总统计 + 状态持久化

    推荐配置:
      日常增量: --mode increment --cities 10 --pages 3    (~15-20 分钟)
      每周全量: --mode full --cities 25 --pages 5          (~60-90 分钟)
    """

    def __init__(self, mode: str = 'increment',
                 platforms: List[str] = None,
                 cities: int = 10,
                 pages: int = 3,
                 industries: List[str] = None,
                 resume: bool = True,
                 dry_run: bool = False,
                 output_dir: str = None):
        self.mode = mode
        self.platforms = platforms or ['boss']
        self.cities = cities
        self.pages = pages
        self.industries = industries
        self.resume = resume
        self.dry_run = dry_run
        self.output_dir = output_dir or SPIDER_DIR

        self.state_mgr = StateManager()
        self.run_id: Optional[str] = None
        self.platform_results: Dict[str, int] = {}
        self.start_time: float = 0

    # ================================================================
    # 主流程
    # ================================================================

    def run(self) -> Dict:
        """执行完整的定时爬取任务"""
        self.start_time = time.time()

        # 初始化：获取上次运行信息
        last_run = self.state_mgr.get_last_successful(self.platforms[0])
        last_time_str = last_run['finished_at'][:19] if last_run else '从未'

        keywords = self._get_keywords()
        self.run_id = self.state_mgr.start_run(
            mode=self.mode,
            platforms=self.platforms,
            keywords_count=len(keywords),
            cities=self.cities,
            pages=self.pages,
        )

        # 打印任务头
        logger.info("=" * 70)
        logger.info(f" 增量爬虫调度任务启动")
        logger.info(f"  Run ID:      {self.run_id}")
        logger.info(f"  模式:        {self.mode}")
        logger.info(f"  平台:        {', '.join(self.platforms)}")
        logger.info(f"  城市数:      {self.cities}")
        logger.info(f"  每关键词页数: {self.pages}")
        logger.info(f"  关键词数:    {len(keywords)}")
        logger.info(f"  断点续爬:    {'' if self.resume else ''}")
        logger.info(f"  Dry Run:     {' 是（不写DB）' if self.dry_run else ''}")
        logger.info(f"  上次成功:    {last_time_str}")
        logger.info("=" * 70)

        raw_files = []

        # ===== Phase 1: 采集 =====
        logger.info("\n Phase 1/4: 数据采集")
        logger.info("-" * 50)

        for platform in self.platforms:
            logger.info(f"  [{platform}] 开始: {len(keywords)} 关键词 × {self.cities} 城市")
            try:
                output_file = os.path.join(
                    self.output_dir, f"raw_{platform}_{self.run_id}.csv"
                )
                count = self._crawl_platform(platform, keywords, output_file)
                if count > 0:
                    raw_files.append(output_file)
                    self.platform_results[platform] = count
                    logger.info(f"  [{platform}]  采集 {count} 条 → {os.path.basename(output_file)}")
                elif count == 0:
                    logger.warning(f"  [{platform}]  采集到 0 条数据")
                    self.platform_results[platform] = 0
                else:
                    logger.error(f"  [{platform}]  爬取失败（返回 {count}）")
                    self.platform_results[platform] = count
            except Exception as e:
                logger.error(f"  [{platform}]  异常: {e}", exc_info=True)
                self.platform_results[platform] = -1

        # 检查是否有任何数据
        total_raw = sum(v for v in self.platform_results.values() if v > 0)
        failed_platforms = [
            p for p, v in self.platform_results.items() if v < 0
        ]

        self.state_mgr.update_run(
            self.run_id,
            total_raw_collected=total_raw,
            platform_details=self.platform_results,
            failed_platforms=failed_platforms,
        )

        if not raw_files:
            logger.error(" 所有平台均未采集到数据，任务终止")
            self.state_mgr.complete_run(
                self.run_id, status='failed',
                total_raw_collected=0,
            )
            return {'status': 'failed', 'reason': 'no_data_collected'}

        # ===== Phase 2: 清洗与合并 =====
        logger.info("\n Phase 2/4: 数据清洗与合并")
        logger.info("-" * 50)

        cleaned_path = os.path.join(self.output_dir, f"clean_{self.run_id}.csv")
        merged_count = self._clean_and_merge(raw_files, cleaned_path)
        if merged_count == 0:
            logger.error(" 清洗合并后无有效数据，任务终止")
            self.state_mgr.complete_run(
                self.run_id, status='failed',
                total_raw_collected=total_raw,
            )
            return {'status': 'failed', 'reason': 'no_valid_data_after_clean'}

        logger.info(f"  清洗后数据: {merged_count} 条 → {os.path.basename(cleaned_path)}")

        # 质量检查
        quality_score = self._quality_check(cleaned_path)
        logger.info(f"  质量评分: {quality_score:.0f}%")

        # ===== Phase 3: 入库 =====
        logger.info("\n Phase 3/4: 增量入库")
        logger.info("-" * 50)

        if self.dry_run:
            logger.info("   DRY RUN 模式 — 预览分析（不写入数据库）")

        from upsert_manager import UpsertManager
        upsert = UpsertManager()

        try:
            upsert_stats = upsert.upsert(
                cleaned_path,
                dry_run=self.dry_run,
                version=self.run_id,
            )
            logger.info(
                f"  入库统计: +{upsert_stats.get('inserted', 0)} 新增, "
                f"~{upsert_stats.get('updated', 0)} 更新, "
                f"−{upsert_stats.get('skipped', 0)} 跳过"
            )
        except Exception as e:
            logger.error(f" 入库失败: {e}", exc_info=True)
            self.state_mgr.complete_run(
                self.run_id, status='failed',
                total_raw_collected=total_raw,
                error_messages=[str(e)],
            )
            return {'status': 'failed', 'reason': f'upsert_failed: {e}'}

        # 更新 HDFS 模拟存储
        if not self.dry_run:
            logger.info("  更新 HDFS 模拟存储...")
            try:
                from to_hdfs import save_to_hdfs
                save_to_hdfs(cleaned_path)
                logger.info("  HDFS 更新完成 ")
            except Exception as e:
                logger.warning(f"  HDFS 更新失败（不阻断）: {e}")

        # ===== Phase 4: 完成报告 =====
        elapsed = time.time() - self.start_time
        logger.info("\n Phase 4/4: 任务完成")
        logger.info("-" * 50)
        logger.info(f"  总耗时:        {elapsed/60:.1f} 分钟")
        logger.info(f"  平台采集:      {self.platform_results}")
        logger.info(f"  采集总量:      {total_raw}")
        logger.info(f"  清洗后:        {merged_count} 条")
        logger.info(f"  新增入库:      {upsert_stats.get('inserted', 0)}")
        logger.info(f"  更新入库:      {upsert_stats.get('updated', 0)}")
        logger.info(f"  跳过(未变):    {upsert_stats.get('skipped', 0)}")
        logger.info(f"  质量评分:      {quality_score:.0f}%")
        if failed_platforms:
            logger.warning(f"  失败平台:      {failed_platforms}")
        logger.info("=" * 70)

        # 最终状态持久化
        status = 'completed'
        if failed_platforms and total_raw > 0:
            status = 'partial'
        elif total_raw == 0:
            status = 'failed'

        self.state_mgr.complete_run(
            self.run_id,
            status=status,
            total_raw_collected=total_raw,
            total_inserted=upsert_stats.get('inserted', 0),
            total_updated=upsert_stats.get('updated', 0),
            total_skipped=upsert_stats.get('skipped', 0),
            total_errors=upsert_stats.get('errors', 0),
            quality_score=quality_score,
            failed_platforms=failed_platforms,
            data_version=self.run_id,
        )

        return {
            'status': status,
            'run_id': self.run_id,
            'total_raw': total_raw,
            'total_inserted': upsert_stats.get('inserted', 0),
            'total_updated': upsert_stats.get('updated', 0),
            'elapsed_minutes': round(elapsed / 60, 1),
            'quality_score': quality_score,
        }

    # ================================================================
    # 关键词策略
    # ================================================================

    def _get_keywords(self) -> List[str]:
        """
        根据模式和行业配置确定搜索关键词列表。

        策略:
          增量模式: 每个行业取 3 个关键词（减少采集量，覆盖全行业）
          全量模式: 每个行业取 5 个关键词
          指定行业: 使用该行业全部关键词
        """
        if self.industries:
            keywords = []
            for ind in self.industries:
                if ind in INDUSTRY_KEYWORDS:
                    keywords.extend(INDUSTRY_KEYWORDS[ind])
                else:
                    logger.warning(f"未知行业: {ind}，可用: {INDUSTRY_NAMES}")
            return sorted(set(keywords))

        if self.mode == 'increment':
            per_industry = 3
        elif self.mode == 'full':
            per_industry = 5
        else:
            per_industry = 3

        keywords = []
        for ind, kws in INDUSTRY_KEYWORDS.items():
            keywords.extend(kws[:per_industry])
        return sorted(set(keywords))

    # ================================================================
    # 平台爬虫适配
    # ================================================================

    def _crawl_platform(self, platform: str, keywords: List[str],
                        output_file: str) -> int:
        """
        调用具体平台爬虫。

        支持的平台:
          - boss:    BossAPISpider (成熟方案，API 直连)
          - boss-browser:  BOSS 浏览器降级方案
          - liepin:  LiepinSpider (框架已有，待实现 search 逻辑)
          - zhilian: ZhilianSpider (框架已有，待实现 search 逻辑)
          - 51job:   Job51Spider (框架已有，待实现 search 逻辑)
        """
        if platform == 'boss':
            from boss_api_spider import BossAPISpider
            spider = BossAPISpider(
                keywords=keywords,
                city_count=self.cities,
                output=output_file,
                max_pages=self.pages,
                resume=self.resume,
            )
            return spider.run()

        elif platform == 'boss-browser':
            from spider import BossZhipinSpider
            spider = BossZhipinSpider(
                city_count=self.cities,
                keywords=keywords,
            )
            total = spider.run()
            logger.info(f"  [boss-browser] 浏览器降级完成: {total} 条")
            return total

        elif platform in ('liepin', 'zhilian', '51job'):
            from base_spider import SPIDER_REGISTRY
            spider_cls = SPIDER_REGISTRY.get(platform)
            if spider_cls is None:
                logger.error(f"  平台 {platform} 未注册")
                return -1
            spider = spider_cls(
                keywords=keywords,
                cities=self.cities,
                output=output_file,
            )
            total = spider.run()
            # 如果返回 0，可能是空壳实现
            if total == 0:
                logger.warning(
                    f"  [{platform}] 返回 0 条 — 该平台爬虫可能尚未实现 "
                    f"（base_spider.py 中的 {spider_cls.__name__} 是模板）"
                )
            return total

        else:
            logger.error(f"未知平台: {platform}")
            return -1

    # ================================================================
    # 清洗 & 合并
    # ================================================================

    def _clean_and_merge(self, raw_files: List[str],
                         output_path: str) -> int:
        """
        合并多个平台的原始 CSV → 清洗 → 输出干净的 CSV。

        复用现有 clean.py 的薪资解析逻辑和 merge_and_quality.py 的去重逻辑。
        """
        import pandas as pd
        import numpy as np

        # 1. 加载并合并
        dfs = []
        for f in raw_files:
            if os.path.exists(f):
                try:
                    df = pd.read_csv(f, encoding='utf-8-sig')
                    if len(df) > 0:
                        dfs.append(df)
                        logger.info(f"  加载 {os.path.basename(f)}: {len(df)} 条")
                except Exception as e:
                    logger.warning(f"  加载 {f} 失败: {e}")

        if not dfs:
            return 0

        merged = pd.concat(dfs, ignore_index=True)
        logger.info(f"  合并总计: {len(merged)} 条")

        # 2. 列名标准化
        rename_map = {
            'job_name': 'name', 'job_place': 'region', 'job_company': 'company',
            'job_scale': 'scale', 'job_salary': 'salary_desc',
            'job_education': 'education', 'job_experience': 'experience',
            'job_label': 'label', 'job_skill': 'skill', 'job_welfare': 'welfare',
        }
        for old, new in rename_map.items():
            if old in merged.columns and new not in merged.columns:
                merged = merged.rename(columns={old: new})

        # 3. 薪资格式解析（复用 clean.py 逻辑）
        if 'salary_desc' in merged.columns:
            merged = self._parse_salary(merged)
        elif 'min_salary' not in merged.columns or merged['min_salary'].isna().all():
            logger.warning("  薪资字段缺失，跳过解析")

        # 4. 过滤异常薪资
        if 'avg_salary' in merged.columns:
            abnormal = (merged['avg_salary'] > 200000) | (merged['avg_salary'] < 500)
            merged.loc[abnormal, ['min_salary', 'max_salary', 'avg_salary']] = np.nan
            logger.info(f"  过滤 {abnormal.sum()} 条异常薪资")

        # 5. 跨平台去重 (name+company+city)
        if 'name' in merged.columns and 'company' in merged.columns:
            before = len(merged)
            merged = merged.drop_duplicates(
                subset=['name', 'company', 'city'],
                keep='first',
            )
            logger.info(f"  去重: {before} → {len(merged)} (-{before - len(merged)})")

        # 6. 补全缺失字段
        for col in ['industry_category', 'industry_sub', 'data_source']:
            if col not in merged.columns:
                merged[col] = ''

        if 'data_source' in merged.columns:
            merged['data_source'] = merged['data_source'].fillna('BOSS直聘')
            merged['data_source'] = merged['data_source'].replace('', 'BOSS直聘')

        # 7. 保存
        merged.to_csv(output_path, index=False, encoding='utf-8-sig')
        logger.info(f"  保存清洗数据: {os.path.basename(output_path)} ({len(merged)} 条)")

        return len(merged)

    @staticmethod
    def _parse_salary(df):  # -> pd.DataFrame (pandas lazy import)
        """薪资格式解析（从 clean.py 提取核心逻辑）"""
        import numpy as np
        salary_col = 'salary_desc'
        if salary_col not in df.columns:
            return df

        s = df[salary_col].astype(str)
        min_sal = pd.Series(np.nan, index=df.index)
        max_sal = pd.Series(np.nan, index=df.index)

        # K格式: 15-25K
        k = s.str.match(r'\d+-\d+K', na=False)
        if k.any():
            kk = s[k].str.extract(r'(\d+)-(\d+)K')
            min_sal[k] = kk[0].astype(float) * 1000
            max_sal[k] = kk[1].astype(float) * 1000

        # 万/月: 1.5-2.5万/月
        wm = s.str.contains(r'万/月', na=False) & min_sal.isna()
        if wm.any():
            ws = s[wm].str.extract(r'(\d+\.?\d*)-(\d+\.?\d*)万/月')
            min_sal[wm] = ws[0].astype(float) * 10000
            max_sal[wm] = ws[1].astype(float) * 10000

        # 万/年: 18-30万/年
        wy = s.str.contains(r'万/年', na=False) & min_sal.isna()
        if wy.any():
            ws2 = s[wy].str.extract(r'(\d+\.?\d*)-(\d+\.?\d*)万/年')
            min_sal[wy] = ws2[0].astype(float) * 10000 / 12
            max_sal[wy] = ws2[1].astype(float) * 10000 / 12

        # 元/月: 8000-12000元/月
        ym = s.str.contains(r'元/月', na=False) & min_sal.isna()
        if ym.any():
            ys = s[ym].str.extract(r'(\d+)-(\d+)元/月')
            min_sal[ym] = ys[0].astype(float)
            max_sal[ym] = ys[1].astype(float)

        # 元/天
        yd = s.str.contains(r'元/天', na=False) & min_sal.isna()
        if yd.any():
            ds = s[yd].str.extract(r'(\d+)-(\d+)元/天')
            min_sal[yd] = ds[0].astype(float) * 21.75
            max_sal[yd] = ds[1].astype(float) * 21.75

        df['min_salary'] = min_sal
        df['max_salary'] = max_sal
        df['avg_salary'] = (min_sal + max_sal) / 2

        parsed = df['avg_salary'].notna().sum()
        logger.info(f"  薪资解析: {parsed}/{len(df)} ({parsed/len(df)*100:.1f}%)")

        return df

    # ================================================================
    # 质量检查
    # ================================================================

    def _quality_check(self, csv_path: str) -> float:
        """
        对清洗后的数据做质量检查。

        Returns:
            0-100 的综合评分
        """
        try:
            from quality_monitor import DataQualityMonitor
            import pandas as pd

            df = pd.read_csv(csv_path, encoding='utf-8-sig')
            monitor = DataQualityMonitor(df)
            report = monitor.run_all_checks()
            return report.get('overall_score', 0)
        except Exception as e:
            logger.warning(f"质量检查失败: {e}")
            return 0


# ============================================================
# 命令行入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description='增量爬虫定时调度任务',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  推荐配置
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  日常增量（每日凌晨2点）:
    python scheduled_crawl.py --mode increment --cities 10 --pages 3

  每周全量刷新:
    python scheduled_crawl.py --mode full --cities 25 --pages 5

  预演（不写数据库，先看看）:
    python scheduled_crawl.py --mode increment --dry-run

  仅 BOSS + 指定行业:
    python scheduled_crawl.py --platforms boss --industries 金融业 医疗健康

  查看最近运行记录:
    python scheduled_crawl.py --history

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  Windows 任务计划程序配置:
    程序: python
    参数: scheduled_crawl.py --mode increment --cities 10 --pages 3
    起始于: src/crawler/spider 目录
    触发器: 每日 2:00
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
        """
    )
    # 运行模式
    parser.add_argument('--mode', choices=['full', 'increment', 'retry'],
                        default='increment',
                        help='运行模式: increment=增量(默认), full=全量, retry=重试失败')

    # 平台选择
    parser.add_argument('--platforms', nargs='*', default=['boss'],
                        help='爬取平台 (默认: boss). 可选: boss liepin zhilian 51job')
    parser.add_argument('--all-platforms', action='store_true',
                        help='使用全部可用平台')

    # 采集参数
    parser.add_argument('--cities', type=int, default=10,
                        help='城市数量 (增量建议: 10, 全量建议: 25, 默认: 10)')
    parser.add_argument('--pages', type=int, default=3,
                        help='每关键词页数 (增量建议: 3, 全量建议: 5, 默认: 3)')
    parser.add_argument('--industries', nargs='*',
                        help='指定行业门类（不指定=全部行业各取N个关键词）')

    # 控制参数
    parser.add_argument('--dry-run', action='store_true',
                        help='预演模式：爬取+分析，但不写入数据库')
    parser.add_argument('--no-resume', action='store_true',
                        help='禁用断点续爬，强制重新爬取每个关键词')

    # 信息查看
    parser.add_argument('--history', action='store_true',
                        help='查看历史运行记录并退出')
    parser.add_argument('--stats', action='store_true',
                        help='查看调度统计信息并退出')

    args = parser.parse_args()

    # 信息查看模式
    if args.history:
        mgr = StateManager()
        mgr.print_recent(10)
        return

    if args.stats:
        mgr = StateManager()
        stats = mgr.get_stats()
        print(f"\nScheduler stats:")
        print(f"  Total runs:   {stats['total_runs']}")
        print(f"  OK: {stats['completed']}  |  Failed: {stats['failed']}  |  Partial: {stats['partial']}")
        print(f"  Success rate: {stats['success_rate']}%")
        print(f"  Total inserted: {stats['total_inserted']:,}")
        print(f"  Total collected: {stats['total_raw_collected']:,}")
        print(f"  First run: {stats.get('first_run', 'N/A')[:19]}")
        print(f"  Last run: {stats.get('last_run', 'N/A')[:19]}")
        mgr.print_recent(5)
        return

    # 处理 --all-platforms
    platforms = args.platforms
    if args.all_platforms:
        platforms = ['boss', 'liepin', 'zhilian', '51job']
        logger.info("已选择全部平台模式")

    # 创建并运行任务
    job = ScheduledCrawlJob(
        mode=args.mode,
        platforms=platforms,
        cities=args.cities,
        pages=args.pages,
        industries=args.industries,
        resume=not args.no_resume,
        dry_run=args.dry_run,
    )

    try:
        result = job.run()
        status = result.get('status', 'unknown')
        if status == 'completed':
            logger.info(f" 任务成功完成 (run_id={result.get('run_id')})")
            sys.exit(0)
        elif status == 'partial':
            logger.warning(f" 任务部分完成 (run_id={result.get('run_id')})")
            sys.exit(2)
        else:
            logger.error(f" 任务失败: {result.get('reason', 'unknown')}")
            sys.exit(1)
    except KeyboardInterrupt:
        logger.info(" 用户中断（进度已保存，可使用 --mode retry 续跑）")
        if job.run_id:
            job.state_mgr.complete_run(
                job.run_id, status='failed',
                error_messages=['用户手动中断 (KeyboardInterrupt)'],
            )
        sys.exit(130)
    except Exception as e:
        logger.error(f" 未预期异常: {e}", exc_info=True)
        if job.run_id:
            job.state_mgr.complete_run(
                job.run_id, status='failed',
                error_messages=[str(e)[:500]],
            )
        sys.exit(1)


if __name__ == '__main__':
    main()
