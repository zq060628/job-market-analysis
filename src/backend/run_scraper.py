#!/usr/bin/env python
"""
全国岗位数据采集系统 — 启动脚本 (猎聘为主)
用法:
    python run_scraper.py test       # 测试采集（北京, 3个关键词）
    python run_scraper.py tier1      # 一线城市 (北京/上海/广州/深圳)
    python run_scraper.py new_tier1  # 新一线城市 (15个)
    python run_scraper.py tier2      # 二线城市 (30个)
    python run_scraper.py tier34     # 三四线城市 (~100个)
    python run_scraper.py all        # 全量采集
    python run_scraper.py report     # 查看数据报告
"""
import sys
import os
import asyncio
import logging

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%H:%M:%S',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(
            os.path.join(os.path.dirname(__file__), 'scraper', 'logs', 'scraper.log'),
            encoding='utf-8'
        ),
    ]
)
# 减少调试日志噪音
logging.getLogger('scraper.cleaner').setLevel(logging.WARNING)
logging.getLogger('scraper.liepin').setLevel(logging.DEBUG)

logger = logging.getLogger('scraper')


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return

    cmd = sys.argv[1]

    from scraper.config import (
        TIER1_CITIES, NEW_TIER1_CITIES, TIER2_CITIES, TIER34_CITIES, ALL_CITIES,
        SEARCH_KEYWORDS,
    )
    from scraper.liepin_scraper import scrape_liepin
    from scraper.db import Database

    tier_map = {
        'test': {'北京': '010'},
        'tier1': TIER1_CITIES,
        'new_tier1': NEW_TIER1_CITIES,
        'tier2': TIER2_CITIES,
        'tier34': TIER34_CITIES,
        'all': ALL_CITIES,
    }

    if cmd == 'report':
        db = Database()
        try:
            stats = db.stats()
            print(f"\n{'='*50}")
            print(f"  数据状态报告")
            print(f"{'='*50}")
            print(f"  总活跃岗位: {stats['total']}")
            print(f"  覆盖城市: {len(stats['cities'])}")
            print(f"\n  --- 城市Top 10 ---")
            for city, cnt in sorted(stats['cities'].items(), key=lambda x: -x[1])[:10]:
                print(f"  {city}: {cnt}")
            print(f"\n  --- 行业分布 ---")
            for ind, cnt in sorted(stats['industries'].items(), key=lambda x: -x[1]):
                print(f"  {ind}: {cnt}")
        finally:
            db.close()
        return

    if cmd not in tier_map:
        print(f"未知命令: {cmd}")
        print(__doc__)
        return

    cities = tier_map[cmd]
    keywords = SEARCH_KEYWORDS[:3] if cmd == 'test' else SEARCH_KEYWORDS

    db = Database()
    try:
        print(f"\n{'='*60}")
        print(f"  猎聘采集: {cmd}")
        print(f"  城市: {len(cities)} 个")
        print(f"  关键词: {len(keywords)} 个")
        print(f"  预计: {len(cities) * len(keywords) * 30}~{len(cities) * len(keywords) * 50} 条")
        print(f"{'='*60}\n")

        results = scrape_liepin(cities, keywords, headless=True, db=db)

        total = sum(results.values())
        print(f"\n{'='*60}")
        print(f"  采集完成!")
        print(f"  城市: {len(results)} 个")
        print(f"  总岗位: {total} 条")
        if total > 0:
            print(f"  平均/城: {total // len(results)} 条")
        print(f"{'='*60}")

    except KeyboardInterrupt:
        print("\n用户中断")
    except Exception as e:
        logger.error(f"采集异常: {e}", exc_info=True)
    finally:
        db.close()


if __name__ == '__main__':
    main()
