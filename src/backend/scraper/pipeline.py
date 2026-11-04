"""
数据采集主管道 — 协调多平台采集、进度追踪、数据入库
"""
import time
import json
import logging
import os
from datetime import datetime
from pathlib import Path

from .config import (
    TIER1_CITIES, NEW_TIER1_CITIES, TIER2_CITIES, TIER34_CITIES,
    SEARCH_KEYWORDS, TIER_TARGETS, PROGRESS_DIR, DB_CONFIG,
)
from .db import Database
from .cleaner import clean_job

logger = logging.getLogger('scraper.pipeline')


class ScrapePipeline:
    """采集主管道"""

    def __init__(self):
        self.db = Database()
        self.results = {}
        self.start_time = None

    def close(self):
        self.db.close()

    # ==================== 存量数据修正 ====================

    def fix_existing_data(self):
        """修正现有数据：删除综合生成数据，标记备份"""
        logger.info("=" * 60)
        logger.info("步骤1：存量数据修正")
        logger.info("=" * 60)

        # 软删除：标记综合生成数据
        count = self.db.deactivate_synthetic_backup()
        logger.info(f"已标记 {count} 条综合生成数据为不活跃")

        # 检查当前状态
        total = self.db.get_total_count()
        cities = self.db.get_city_counts()
        logger.info(f"当前活跃岗位: {total} 条, {len(cities)} 个城市")

        return {
            'deactivated': count,
            'remaining_active': total,
            'cities': len(cities),
        }

    # ==================== 进度管理 ====================

    def _progress_file(self, scraper_name: str) -> Path:
        return Path(PROGRESS_DIR) / f'{scraper_name}_progress.json'

    def load_progress(self, scraper_name: str) -> dict:
        """加载采集进度"""
        f = self._progress_file(scraper_name)
        if f.exists():
            with open(f, 'r', encoding='utf-8') as fh:
                return json.load(fh)
        return {'completed_cities': [], 'total_jobs': 0, 'last_update': ''}

    def save_progress(self, scraper_name: str, city: str, count: int):
        """保存采集进度"""
        progress = self.load_progress(scraper_name)
        if city not in progress['completed_cities']:
            progress['completed_cities'].append(city)
        progress['total_jobs'] += count
        progress['last_update'] = datetime.now().isoformat()

        with open(self._progress_file(scraper_name), 'w', encoding='utf-8') as f:
            json.dump(progress, f, ensure_ascii=False, indent=2)

    # ==================== 51job 城市编码（6位数字） ====================
    # 51job 使用不同的城市编码系统
    JOB51_CITY_CODES = {
        '北京': '010000', '上海': '020000', '广州': '030200', '深圳': '040000',
        '成都': '090200', '杭州': '080200', '重庆': '060000', '武汉': '180200',
        '西安': '200200', '苏州': '070300', '南京': '070200', '天津': '050000',
        '长沙': '190200', '东莞': '030800', '宁波': '080400', '佛山': '030500',
        '合肥': '150200', '青岛': '120300', '郑州': '170200',
        '无锡': '070400', '昆明': '220200', '大连': '110400', '厦门': '110200',
        '济南': '120200', '福州': '110300', '温州': '080300', '嘉兴': '080300',
        '珠海': '030600', '泉州': '110300', '烟台': '120400', '常州': '070500',
        '南通': '070600', '徐州': '071100', '绍兴': '080400', '贵阳': '230200',
        '南宁': '140200', '海口': '220300', '乌鲁木齐': '310200', '兰州': '240200',
        '呼和浩特': '100200', '银川': '250200', '西宁': '260200', '拉萨': '270200',
        '石家庄': '130200', '太原': '160200', '沈阳': '110200', '长春': '190300',
        '哈尔滨': '210200', '南昌': '180300',
        '唐山': '130300', '保定': '130600', '廊坊': '131000',
        '邯郸': '131000', '沧州': '130700', '秦皇岛': '130400',
        '大同': '160300', '临汾': '160700', '运城': '160800',
        '鞍山': '110300', '锦州': '110300', '营口': '110300',
        '吉林': '190400', '四平': '190400', '延边': '190400',
        '齐齐哈尔': '210300', '牡丹江': '210300', '大庆': '210300',
        '扬州': '070800', '镇江': '071000', '泰州': '071200',
        '盐城': '071300', '淮安': '071400', '连云港': '071500',
        '湖州': '080400', '金华': '080300', '台州': '080300',
        '衢州': '080400', '丽水': '080400',
        '芜湖': '150300', '马鞍山': '150300', '安庆': '150300',
        '阜阳': '150300', '滁州': '150300',
        '漳州': '110300', '莆田': '110300', '龙岩': '110300',
        '九江': '180300', '赣州': '180300', '宜春': '180300',
        '潍坊': '120400', '济宁': '120400', '临沂': '120400',
        '威海': '120400', '淄博': '120400', '日照': '120400',
        '泰安': '120400', '聊城': '120400', '菏泽': '120400',
        '洛阳': '170200', '南阳': '170300', '开封': '170200',
        '新乡': '170200', '许昌': '170200', '商丘': '170200',
        '宜昌': '180200', '襄阳': '180200', '荆州': '180200',
        '十堰': '180200', '黄冈': '180200',
        '株洲': '190200', '岳阳': '190200', '常德': '190200',
        '衡阳': '190200', '湘潭': '190200',
        '惠州': '030700', '中山': '030400', '汕头': '030300',
        '江门': '030300', '湛江': '030300', '肇庆': '030300',
        '茂名': '030300', '清远': '030300',
        '桂林': '140300', '柳州': '140300', '北海': '140300',
        '三亚': '220300',
        '绵阳': '090200', '德阳': '090200', '宜宾': '090200',
        '南充': '090200', '泸州': '090200',
        '遵义': '230200', '毕节': '230200',
        '曲靖': '220200', '大理': '220200', '丽江': '220200',
        '日喀则': '270200', '林芝': '270200',
        '咸阳': '200200', '宝鸡': '200200', '榆林': '200200',
        '天水': '240200', '酒泉': '240200',
        '海东': '260200',
        '石嘴山': '250200', '吴忠': '250200',
        '克拉玛依': '310200', '昌吉': '310200', '伊犁': '310200',
        '包头': '100300', '赤峰': '100300', '鄂尔多斯': '100300',
    }

    def _get_job51_code(self, city: str) -> str:
        """获取51job城市编码，默认使用全省代码"""
        return self.JOB51_CITY_CODES.get(city, '000000')

    # ==================== 主采集流程 ====================

    def run_51job(self, cities: dict, keywords: list = None):
        """运行51job采集（requests方案，较稳定）"""
        from .job51 import Job51Scraper

        if keywords is None:
            keywords = SEARCH_KEYWORDS

        logger.info("=" * 60)
        logger.info(f"启动51job采集: {len(cities)} 个城市, {len(keywords)} 个关键词")
        logger.info("=" * 60)

        scraper = Job51Scraper()
        try:
            results = scraper.scrape_cities(cities, keywords, db=self.db)
            for city, count in results.items():
                self.save_progress('51job', city, count)
            return results
        finally:
            scraper.session.close()

    def run_zhipin(self, cities: dict, keywords: list = None, headless: bool = True):
        """运行BOSS直聘采集（Playwright方案）"""
        from .zhipin import scrape_zhipin

        if keywords is None:
            keywords = SEARCH_KEYWORDS

        logger.info("=" * 60)
        logger.info(f"启动BOSS直聘采集: {len(cities)} 个城市, {len(keywords)} 个关键词")
        logger.info("=" * 60)

        results = scrape_zhipin(cities, keywords, headless=headless, db=self.db)
        for city, count in results.items():
            self.save_progress('boss_zhipin', city, count)
        return results

    def run_tier(self, tier_name: str, keywords: list = None):
        """运行指定城市等级的采集"""
        tier_map = {
            'tier1': TIER1_CITIES,
            'new_tier1': NEW_TIER1_CITIES,
            'tier2': TIER2_CITIES,
            'tier34': TIER34_CITIES,
        }
        cities = tier_map.get(tier_name, {})
        target = TIER_TARGETS.get(tier_name, 500)

        logger.info(f"\n{'#'*60}")
        logger.info(f"采集批次: {tier_name} ({len(cities)}个城市, 目标{target}条/城)")
        logger.info(f"{'#'*60}")

        # 先尝试51job（requests方案更稳定）
        try:
            logger.info("--- 阶段1: 51job采集 ---")
            self.run_51job(cities, keywords)
        except Exception as e:
            logger.error(f"51job采集失败: {e}")

        # 再尝试BOSS直聘
        try:
            logger.info("--- 阶段2: BOSS直聘采集 ---")
            self.run_zhipin(cities, keywords, headless=False)
        except Exception as e:
            logger.error(f"BOSS直聘采集失败: {e}")

    def run_all(self, keywords: list = None):
        """运行全量采集"""
        self.start_time = datetime.now()
        logger.info("=" * 70)
        logger.info(f"全量采集启动: {self.start_time.isoformat()}")
        logger.info(f"目标: 4个城市等级, 约150个城市")
        logger.info("=" * 70)

        all_results = {}

        for tier_name in ['tier1', 'new_tier1', 'tier2', 'tier34']:
            try:
                results = self.run_tier(tier_name, keywords)
                if results:
                    all_results.update(results)
            except KeyboardInterrupt:
                logger.warning(f"用户中断于 {tier_name}")
                break
            except Exception as e:
                logger.error(f"{tier_name} 采集异常: {e}")
                continue

        elapsed = (datetime.now() - self.start_time).total_seconds()
        total_jobs = sum(all_results.values())

        logger.info("\n" + "=" * 70)
        logger.info(f"全量采集完成!")
        logger.info(f"耗时: {elapsed/3600:.1f} 小时")
        logger.info(f"采集城市: {len(all_results)} 个")
        logger.info(f"采集岗位: {total_jobs} 条")
        logger.info("=" * 70)

        return all_results

    # ==================== 数据统计 ====================

    def report(self):
        """生成数据状态报告"""
        stats = self.db.stats()
        total = stats['total']
        city_counts = stats['cities']
        industries = stats['industries']

        report_lines = [
            "=" * 60,
            "  全国岗位数据状态报告",
            f"  生成时间: {datetime.now().isoformat()}",
            "=" * 60,
            f"  总岗位数: {total}",
            f"  覆盖城市: {len(city_counts)}",
            "",
            "  --- 城市分布 (Top 20) ---",
        ]

        for city, count in sorted(city_counts.items(), key=lambda x: -x[1])[:20]:
            report_lines.append(f"  {city}: {count}")

        report_lines.append("")
        report_lines.append("  --- 行业分布 ---")
        for ind, count in sorted(industries.items(), key=lambda x: -x[1]):
            pct = count / total * 100 if total > 0 else 0
            report_lines.append(f"  {ind}: {count} ({pct:.1f}%)")

        report_lines.append("=" * 60)

        report = '\n'.join(report_lines)
        logger.info('\n' + report)
        return report
