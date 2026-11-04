"""
爬虫基类 — 多平台统一抽象
所有招聘平台爬虫的通用接口定义
"""
import csv
import os
import time
import random
import logging
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)

# 通用 User-Agent 池
USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36',
]


def random_delay(base=1.5, jitter=1.0):
    """随机延时"""
    time.sleep(base + random.uniform(0, jitter))


def get_random_ua():
    """获取随机 User-Agent"""
    return random.choice(USER_AGENTS)


class BaseSpider(ABC):
    """
    招聘爬虫基类
    所有平台爬虫需实现: crawl_city_keyword(), parse_job()
    """

    # 子类必须设置的属性
    PLATFORM_NAME = 'unknown'       # 平台名称，如 'BOSS直聘'
    BASE_URL = ''                   # 平台首页URL

    def __init__(self, keywords=None, cities=20, output='job_data.csv'):
        self.keywords = keywords or []
        self.max_cities = cities
        self.output_file = output
        self.total_collected = 0
        self.headers = [
            'job_name', 'job_place', 'job_company', 'job_scale', 'job_salary',
            'job_education', 'job_experience', 'job_label', 'job_skill', 'job_welfare',
            'city', 'type', 'industry_category', 'industry_sub', 'data_source'
        ]
        logger.info(f"[{self.PLATFORM_NAME}] 爬虫初始化: {cities}个城市 × {len(self.keywords)}个关键词")

    def _get_csv_writer(self):
        """获取 CSV writer，自动写入表头"""
        file_exists = os.path.isfile(self.output_file)
        f = open(self.output_file, 'a' if file_exists else 'w', encoding='utf-8-sig', newline='')
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(self.headers)
        return f, writer

    def classify_industry(self, job_name='', company='', label='', job_type='', skill=''):
        """行业分类（安全封装）"""
        try:
            import sys
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'backend'))
            from apps.industry.classifier import classify_industry
            return classify_industry(
                name=job_name, company=company, label=label,
                job_type=job_type, skill=skill
            )
        except ImportError:
            return ('', '')

    def make_row(self, name='', place='', company='', scale='', salary='',
                 education='', experience='', labels='', skills='', welfare='',
                 city='', job_type=''):
        """构造统一格式的数据行"""
        industry_cat, industry_sub = self.classify_industry(
            job_name=name, company=company, label=labels,
            job_type=job_type, skill=skills
        )
        return [
            name, place, company, scale, salary, education, experience,
            labels, skills, welfare, city, job_type,
            industry_cat, industry_sub, self.PLATFORM_NAME,
        ]

    @abstractmethod
    def crawl_city_keyword(self, city_name, keyword):
        """
        爬取单个城市+关键词的数据
        返回: list of rows (每个row就是make_row的返回值)
        """
        pass

    def run(self):
        """执行完整的爬取流程"""
        logger.info(f"{'='*60}")
        logger.info(f"[{self.PLATFORM_NAME}] 开始爬取: {self.max_cities} 城市 × {len(self.keywords)} 关键词")
        logger.info(f"{'='*60}")

        for city_num in range(1, self.max_cities + 1):
            city_name = self.switch_city(city_num)
            if not city_name:
                logger.warning(f"[{self.PLATFORM_NAME}] 跳过城市 #{city_num}")
                continue

            for keyword in self.keywords:
                logger.info(f"[{self.PLATFORM_NAME}] 城市: {city_name} | 岗位: {keyword}")
                try:
                    rows = self.crawl_city_keyword(city_name, keyword)
                    if rows:
                        f, writer = self._get_csv_writer()
                        writer.writerows(rows)
                        f.close()
                        self.total_collected += len(rows)
                        logger.info(f"[{self.PLATFORM_NAME}] 获取 {len(rows)} 条 (累计 {self.total_collected})")
                    else:
                        logger.warning(f"[{self.PLATFORM_NAME}] 无数据: {city_name}/{keyword}")
                except Exception as e:
                    logger.error(f"[{self.PLATFORM_NAME}] 爬取失败 {city_name}/{keyword}: {e}")
                    random_delay(3, 2)

        logger.info(f"[{self.PLATFORM_NAME}] 完成: 共 {self.total_collected} 条记录")
        return self.total_collected

    def switch_city(self, city_num):
        """切换城市 — 子类可以覆写"""
        raise NotImplementedError("子类需实现 switch_city()")


# ==================== 平台蜘蛛实现 ====================

class ZhilianSpider(BaseSpider):
    """
    智联招聘爬虫（框架模板）
    TODO: 实现智联招聘的页面解析逻辑
    智联使用 JSONP 接口，需要逆向分析 API 参数
    """
    PLATFORM_NAME = '智联招聘'
    BASE_URL = 'https://www.zhaopin.com/'

    def switch_city(self, city_num):
        logger.info(f"[智联] 城市切换暂未实现 (城市#{city_num})")
        return None

    def crawl_city_keyword(self, city_name, keyword):
        logger.info(f"[智联] 数据采集暂未实现")
        return []


class LiepinSpider(BaseSpider):
    """
    猎聘网爬虫（框架模板）
    TODO: 实现猎聘的页面解析逻辑
    猎聘使用 GraphQL API，需要模拟登录获取 token
    """
    PLATFORM_NAME = '猎聘网'
    BASE_URL = 'https://www.liepin.com/'

    def switch_city(self, city_num):
        logger.info(f"[猎聘] 城市切换暂未实现 (城市#{city_num})")
        return None

    def crawl_city_keyword(self, city_name, keyword):
        logger.info(f"[猎聘] 数据采集暂未实现")
        return []


class Job51Spider(BaseSpider):
    """
    前程无忧爬虫（框架模板）
    TODO: 实现51job的页面解析逻辑
    51job 使用传统 HTML 页面，可用 requests + BeautifulSoup
    """
    PLATFORM_NAME = '前程无忧'
    BASE_URL = 'https://www.51job.com/'

    def switch_city(self, city_num):
        logger.info(f"[51job] 城市切换暂未实现 (城市#{city_num})")
        return None

    def crawl_city_keyword(self, city_name, keyword):
        logger.info(f"[51job] 数据采集暂未实现")
        return []


# 平台注册表
# 注意: 'boss' 主方案为 API 爬虫 (boss_api_spider.BossAPISpider)，
#       由 spider_manager 直接调用；浏览器版本为降级方案。
SPIDER_REGISTRY = {
    'boss': None,               # BOSS直聘 → 见 boss_api_spider.py (API主力) / spider.py (浏览器降级)
    'boss-browser': None,       # BOSS直聘浏览器降级 → spider.BossZhipinSpider
    'zhilian': ZhilianSpider,
    'liepin': LiepinSpider,
    '51job': Job51Spider,
}
