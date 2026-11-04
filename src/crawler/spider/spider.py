"""
BOSS直聘招聘数据爬虫 — 浏览器自动化版本（[WARN] 降级方案）
=====================================================
[WARN] 此文件为降级兜底方案，使用 DrissionPage 浏览器自动化，较重且稳定性较差。
   主力方案请使用 boss_api_spider.py（纯 API 请求，轻量稳定）。

   仅在以下场景使用本文件：
   1. API 方案被 BOSS 反爬严重拦截（连续 403）
   2. 需要浏览器指纹的极端情况
   3. 通过 spider_manager.py --backend browser 显式指定

特性：
- 12 个行业门类关键词配置
- 随机User-Agent池
- 请求间隔随机化
- 失败重试机制
- 命令行参数支持（--industry / --all-industries）
- 数据质量监控
- 日志系统
"""
import csv
import math
import os
import sys
import time
import random
import logging
import argparse
from urllib.parse import urlparse, parse_qs

import requests
from DrissionPage import ChromiumPage

# 添加后端路径以导入行业分类器
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'backend'))
try:
    from apps.industry.classifier import classify_industry
    HAS_CLASSIFIER = True
except ImportError:
    HAS_CLASSIFIER = False
    print("[WARN] 行业分类器不可用，将跳过行业分类")

try:
    from industry_keywords import INDUSTRY_KEYWORDS, ALL_KEYWORDS
    HAS_INDUSTRY_KW = True
except ImportError:
    INDUSTRY_KEYWORDS = {}
    ALL_KEYWORDS = ['数据开发', '大模型', 'Java', 'Python', 'C++', '运维']
    HAS_INDUSTRY_KW = False

# ===== 日志配置 =====
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('spider.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ===== 随机 User-Agent 池 =====
USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
]

# ===== 默认关键词和城市 =====
DEFAULT_KEYWORDS = ALL_KEYWORDS[:30]  # 默认取前30个全行业关键词
DEFAULT_MAX_CITY = 20
INDUSTRY_NAMES = list(INDUSTRY_KEYWORDS.keys()) if HAS_INDUSTRY_KW else []


def random_delay(base=1.5, jitter=1.0):
    """随机延时，避免请求过于规律"""
    delay = base + random.uniform(0, jitter)
    time.sleep(delay)


def get_random_ua():
    """获取随机 User-Agent"""
    return random.choice(USER_AGENTS)


def get_session_cookies(dp):
    """从 DrissionPage 浏览器获取 cookies 并转为 requests 可用格式"""
    cookies = {}
    try:
        # 尝试多种 DrissionPage API (不同版本方法名不同)
        if hasattr(dp, 'cookies'):
            raw = dp.cookies()
        elif hasattr(dp, 'get_cookies'):
            raw = dp.get_cookies()
        else:
            # 通过 page 属性获取
            raw = dp._page.get_cookies() if hasattr(dp, '_page') else []
        if isinstance(raw, dict):
            return raw
        for cookie in raw:
            if isinstance(cookie, dict):
                cookies[cookie.get('name', '')] = cookie.get('value', '')
    except Exception as e:
        logger.warning(f"获取cookies失败: {e}")
    return cookies


class BossZhipinSpider:
    """BOSS直聘爬虫"""

    def __init__(self, city_count=DEFAULT_MAX_CITY, keywords=None):
        self.city_count = city_count
        self.keywords = keywords or DEFAULT_KEYWORDS
        self.dp = None
        self.base_url = 'https://www.zhipin.com/'
        logger.info(f"爬虫初始化: 城市数={city_count}, 关键词={self.keywords}")

    def _init_browser(self):
        """初始化浏览器"""
        if self.dp is None:
            logger.info("启动浏览器...")
            self.dp = ChromiumPage()
            self.dp.listen.start('https://www.zhipin.com/wapi/zpgeek/search/joblist.json?')

    def get_index(self, city_num):
        """切换城市并返回城市名"""
        self._init_browser()
        max_retries = 3
        for attempt in range(max_retries):
            try:
                self.dp.get(self.base_url)
                random_delay(2, 1)
                # 点击切换城市
                city_btn = self.dp.ele('xpath://*[@id="header"]/div[1]/div[2]/p/span[2]', timeout=5)
                if city_btn:
                    city_btn.click()
                else:
                    logger.warning("未找到城市切换按钮，重试...")
                    continue

                random_delay(1, 0.5)
                city_tab = self.dp.ele(f'xpath:/html/body/div[6]/div[2]/div[2]/div[2]/div[1]/ul/li[{city_num}]/a', timeout=5)
                if city_tab:
                    city_name = city_tab.text
                    city_tab.click()
                    logger.info(f"切换到城市: {city_name} (#{city_num})")
                    return city_name
                else:
                    logger.warning(f"城市 #{city_num} tab未找到")
            except Exception as e:
                logger.error(f"切换城市 #{city_num} 失败 (attempt {attempt+1}/{max_retries}): {e}")
                if attempt < max_retries - 1:
                    random_delay(3, 2)
        return None

    def search_keyword(self, keyword):
        """搜索关键词 — 先回搜索首页"""
        self._init_browser()
        try:
            # 每次搜索前回到 BOSS 首页，避免搜索结果页布局干扰
            self.dp.get(self.base_url)
            random_delay(2, 1)

            # 查找搜索输入框（首页布局）
            search_input = self.dp.ele('xpath://*[@id="wrap"]/div[3]/div/div[1]/div[1]/form/div[2]/p/input', timeout=5)
            if not search_input:
                # fallback: 尝试其他可能的搜索框位置
                search_input = self.dp.ele('xpath://input[@placeholder="搜索职位、公司"]', timeout=3)
            if not search_input:
                search_input = self.dp.ele('xpath://input[@class="search-input"]', timeout=3)
            if not search_input:
                search_input = self.dp.ele('tag:input@placeholder=搜索', timeout=3)

            if search_input:
                search_input.clear()
                search_input.input(keyword)
                random_delay(0.5, 0.3)

                # 查找搜索按钮
                search_btn = self.dp.ele('xpath://button[contains(text(),"搜索")]', timeout=3)
                if not search_btn:
                    search_btn = self.dp.ele('tag:button@class=search-btn', timeout=2)
                if search_btn:
                    search_btn.click()
                    logger.info(f"搜索关键词: {keyword}")
                    return True
                else:
                    # 按回车搜索
                    self.dp.actions.key_down('ENTER').key_up('ENTER')
                    logger.info(f"搜索关键词(回车): {keyword}")
                    return True
        except Exception as e:
            logger.error(f"搜索 {keyword} 失败: {e}")
        return False

    def get_json(self):
        """获取所有分页数据：首页从浏览器捕获，后续页用 requests"""
        all_data = []
        max_retries_first = 3

        # 获取首页
        for attempt in range(max_retries_first):
            try:
                resp = self.dp.listen.wait(timeout=15)
                if not resp:
                    logger.warning(f"监听超时 (attempt {attempt+1})")
                    continue

                data = resp.response.body
                api_url = resp.url

                if 'zpData' not in data or 'resCount' not in data['zpData']:
                    logger.warning(f"响应格式异常 (attempt {attempt+1})")
                    continue

                total_count = int(data['zpData']['resCount'])
                all_page = math.ceil(total_count / 15)
                logger.info(f"总计 {total_count} 条结果，共 {all_page} 页")

                if 'jobList' in data['zpData']:
                    first_page = data['zpData']['jobList']
                    all_data.extend(first_page)
                    logger.info(f"第 1/{all_page} 页: {len(first_page)} 条记录")

                break  # 首页成功
            except Exception as e:
                logger.error(f"获取首页失败 (attempt {attempt+1}): {e}")
                if attempt < max_retries_first - 1:
                    random_delay(3, 2)
                else:
                    return 0, []

        # 获取后续页面（使用 requests）
        session_cookies = get_session_cookies(self.dp)
        headers = {
            'User-Agent': get_random_ua(),
            'Referer': 'https://www.zhipin.com/',
            'Accept': 'application/json, text/plain, */*',
        }

        for page in range(2, all_page + 1):
            success = False
            for retry in range(3):
                try:
                    # 替换页码
                    if 'page=' in api_url:
                        page_url = api_url.replace(f'page={page-1}', f'page={page}')
                    else:
                        separator = '&' if '?' in api_url else '?'
                        page_url = f'{api_url}{separator}page={page}'

                    random_delay(1.5, 2.0)  # 随机延时
                    headers['User-Agent'] = get_random_ua()  # 每次换UA

                    r = requests.get(page_url, cookies=session_cookies, headers=headers, timeout=20)
                    if r.status_code == 200:
                        page_data = r.json()
                        if 'zpData' in page_data and 'jobList' in page_data['zpData']:
                            jobs = page_data['zpData']['jobList']
                            if jobs:
                                all_data.extend(jobs)
                                logger.info(f"第 {page}/{all_page} 页: {len(jobs)} 条 (累计 {len(all_data)})")
                                success = True
                                break
                            else:
                                logger.info(f"第 {page}/{all_page} 页: 无数据，停止翻页")
                                return all_page, all_data
                    elif r.status_code == 403:
                        logger.warning(f"第 {page} 页 403 被拦截，等待后重试...")
                        random_delay(5, 3)
                    else:
                        logger.warning(f"第 {page} 页 HTTP {r.status_code}")
                        random_delay(2, 1)
                except requests.Timeout:
                    logger.warning(f"第 {page} 页超时 (retry {retry+1}/3)")
                    random_delay(2, 1)
                except Exception as e:
                    logger.error(f"第 {page} 页出错 (retry {retry+1}/3): {e}")
                    random_delay(2, 1)

            if not success:
                logger.warning(f"第 {page} 页获取失败，停止翻页")
                break

        return all_page, all_data

    def parse_data(self, feeds, city, keyword):
        """解析数据，包含行业分类"""
        data_list = []
        for feed in feeds:
            job_name = feed.get('jobName', '')
            company = feed.get('brandName', '')
            label = ','.join(feed.get('jobLabels', []))
            skill = ','.join(feed.get('skills', []))
            job_type = keyword

            # 行业分类
            industry_cat = ''
            industry_sub = ''
            if HAS_CLASSIFIER:
                try:
                    industry_cat, industry_sub = classify_industry(
                        name=job_name, company=company, label=label,
                        job_type=job_type, skill=skill
                    )
                except Exception:
                    pass

            data_list.append([
                job_name,
                feed.get('areaDistrict', ''),
                company,
                feed.get('brandScaleName', ''),
                feed.get('salaryDesc', ''),
                feed.get('jobDegree', ''),
                feed.get('jobExperience', ''),
                label,
                skill,
                ','.join(feed.get('welfareList', [])),
                feed.get('cityName', ''),
                job_type,
                industry_cat,
                industry_sub,
                'BOSS直聘',
            ])
        return data_list

    def save_to_csv(self, data_list, filename='job_data.csv'):
        """保存数据到CSV（含行业字段）"""
        headers = [
            'job_name', 'job_place', 'job_company', 'job_scale', 'job_salary',
            'job_education', 'job_experience', 'job_label', 'job_skill', 'job_welfare',
            'city', 'type', 'industry_category', 'industry_sub', 'data_source'
        ]
        file_exists = os.path.isfile(filename)

        with open(filename, mode='a' if file_exists else 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(headers)
            writer.writerows(data_list)

        logger.info(f"保存 {len(data_list)} 条记录到 {filename}")

    def run(self):
        """执行爬取"""
        total_saved = 0
        logger.info(f"=" * 60)
        logger.info(f"开始爬取: {self.city_count} 个城市 × {len(self.keywords)} 个关键词")
        logger.info(f"=" * 60)

        for city_num in range(1, self.city_count + 1):
            city_name = self.get_index(city_num)
            if not city_name:
                logger.warning(f"跳过城市 #{city_num}")
                continue

            for keyword in self.keywords:
                logger.info(f"--- 城市: {city_name} | 岗位: {keyword} ---")

                if not self.search_keyword(keyword):
                    logger.warning(f"搜索失败，跳过: {city_name}/{keyword}")
                    continue

                all_page, all_feeds = self.get_json()
                if all_feeds:
                    data_list = self.parse_data(all_feeds, city_name, keyword)
                    self.save_to_csv(data_list)
                    total_saved += len(data_list)
                else:
                    logger.warning(f"未获取到数据: {city_name}/{keyword}")

        logger.info(f"=" * 60)
        logger.info(f"爬取完成！总计保存 {total_saved} 条记录")
        logger.info(f"=" * 60)
        return total_saved


def main():
    parser = argparse.ArgumentParser(description='BOSS直聘全行业招聘数据爬虫')
    parser.add_argument('--cities', type=int, default=DEFAULT_MAX_CITY,
                        help=f'爬取城市数量 (默认: {DEFAULT_MAX_CITY})')
    parser.add_argument('--keywords', type=str, nargs='*',
                        help='爬取关键词 (默认: 全行业前30个)')
    parser.add_argument('--industry', type=str,
                        help=f'指定行业门类（自动使用该行业关键词）\n可选: {", ".join(INDUSTRY_NAMES) if INDUSTRY_NAMES else "关键词配置不可用"}')
    parser.add_argument('--all-industries', action='store_true',
                        help='爬取全部12个行业门类的关键词（每个行业取前5个关键词）')
    parser.add_argument('--full', action='store_true',
                        help='爬取全部120个关键词（全量模式，耗时较长）')
    parser.add_argument('--output', type=str, default='job_data.csv',
                        help='输出CSV文件名 (默认: job_data.csv)')
    parser.add_argument('--city-start', type=int, default=1,
                        help='起始城市编号 (默认: 1)')
    parser.add_argument('--quality-check', action='store_true',
                        help='爬取完成后运行数据质量检查')
    args = parser.parse_args()

    # 确定关键词
    if args.keywords:
        keywords = args.keywords
        logger.info(f"使用自定义关键词: {keywords}")
    elif args.industry:
        if not HAS_INDUSTRY_KW:
            logger.error("行业关键词配置不可用，请确保 industry_keywords.py 在同一目录")
            sys.exit(1)
        if args.industry not in INDUSTRY_KEYWORDS:
            logger.error(f"未知行业: {args.industry}")
            logger.info(f"可用行业: {INDUSTRY_NAMES}")
            sys.exit(1)
        keywords = INDUSTRY_KEYWORDS[args.industry]
        logger.info(f"行业 [{args.industry}] 关键词: {keywords}")
    elif args.all_industries:
        if not HAS_INDUSTRY_KW:
            logger.error("行业关键词配置不可用")
            sys.exit(1)
        # 每个行业取前5个关键词（12×5=60个，避免过多）
        keywords = []
        for industry, kws in INDUSTRY_KEYWORDS.items():
            keywords.extend(kws[:5])
        keywords = sorted(set(keywords))
        logger.info(f"全行业模式: {len(keywords)} 个关键词（12行业×5个关键词）")
    elif args.full:
        keywords = ALL_KEYWORDS
        logger.info(f"全量模式: {len(ALL_KEYWORDS)} 个关键词")
    else:
        keywords = DEFAULT_KEYWORDS
        logger.info(f"默认模式: {len(keywords)} 个关键词")

    spider = BossZhipinSpider(city_count=args.cities, keywords=keywords)

    try:
        total = spider.run()
        logger.info(f"成功！共爬取 {total} 条数据")

        # 数据质量检查
        if args.quality_check and total > 0:
            logger.info("运行数据质量检查...")
            try:
                from quality_monitor import monitor_csv
                monitor_csv(args.output)
            except ImportError:
                logger.warning("质量监控模块不可用")

        # 输出行业分布统计
        if total > 0:
            try:
                import pandas as pd
                df = pd.read_csv(args.output)
                if 'industry_category' in df.columns:
                    dist = df['industry_category'].value_counts()
                    logger.info("=== 行业分布 ===")
                    for cat, cnt in dist.items():
                        pct = cnt / len(df) * 100
                        bar = '█' * int(pct / 2)
                        logger.info(f"  {cat:20s} {cnt:6d} ({pct:5.1f}%) {bar}")
            except Exception:
                pass

    except KeyboardInterrupt:
        logger.info("用户中断爬取")
    except Exception as e:
        logger.error(f"爬取出错: {e}", exc_info=True)


if __name__ == "__main__":
    main()
