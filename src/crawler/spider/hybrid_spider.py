"""
混合爬虫 v2 — 浏览器仅获取Cookie + requests全量翻页
=====================================================
策略：
  1. 浏览器打开BOSS搜索页（用于生成安全Token/Cookie）
  2. 所有API请求（包括第1页）都用requests + 浏览器Cookie
  3. 被拦截时刷新浏览器Cookie
  4. 大幅减少浏览器操作，提高效率

用法:
  python hybrid_spider.py --cities 10 --pages 5 --output real_jobs.csv
"""
import csv
import json
import os
import sys
import time
import random
import logging
import argparse
from urllib.parse import quote

import requests
from DrissionPage import ChromiumPage

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from industry_keywords import INDUSTRY_KEYWORDS, ALL_KEYWORDS
except ImportError:
    INDUSTRY_KEYWORDS = {}
    ALL_KEYWORDS = ['Java开发', 'Python开发', '前端开发', '数据分析', '产品经理']

BOSS_CITIES = {
    '全国': 100010000,
    '北京': 101010100, '上海': 101020100, '天津': 101030100, '重庆': 101040100,
    '哈尔滨': 101050100, '长春': 101060100, '吉林': 101060200,
    '沈阳': 101070100, '大连': 101070200, '呼和浩特': 101080100,
    '石家庄': 101090100, '张家口': 101090300, '唐山': 101090500, '廊坊': 101090600,
    '秦皇岛': 101091100, '太原': 101100100,
    '西安': 101110100, '济南': 101120100, '青岛': 101120200, '烟台': 101120500,
    '潍坊': 101120600, '泰安': 101120800, '聊城': 101121700, '威海': 101121300,
    '乌鲁木齐': 101130100, '西宁': 101150100, '兰州': 101160100,
    '银川': 101170100, '郑州': 101180100, '洛阳': 101180900, '南阳': 101180700,
    '南京': 101190100, '苏州': 101190400, '无锡': 101190200, '常州': 101191100,
    '南通': 101190500, '徐州': 101190800, '扬州': 101190600, '镇江': 101190300,
    '盐城': 101190700, '泰州': 101191200,
    '武汉': 101200100, '宜昌': 101200900,
    '杭州': 101210100, '宁波': 101210400, '温州': 101210700, '湖州': 101210200,
    '绍兴': 101210500, '金华': 101210900, '台州': 101210600, '嘉兴': 101210300,
    '合肥': 101220100, '芜湖': 101220300, '蚌埠': 101220200,
    '福州': 101230100, '厦门': 101230200, '泉州': 101230500, '莆田': 101230400,
    '南昌': 101240100, '九江': 101240200,
    '长沙': 101250100, '株洲': 101250300, '湘潭': 101250200, '衡阳': 101250400,
    '岳阳': 101251000,
    '贵阳': 101260100, '遵义': 101260200,
    '成都': 101270100, '绵阳': 101270400, '宜宾': 101271100, '泸州': 101271000,
    '广州': 101280100, '深圳': 101280600, '东莞': 101281600, '佛山': 101280800,
    '珠海': 101280700, '惠州': 101280300, '中山': 101281700, '汕头': 101280500,
    '湛江': 101281000, '江门': 101281100,
    '昆明': 101290100, '南宁': 101300100, '桂林': 101300500, '柳州': 101300300,
    '海口': 101310100, '三亚': 101310200, '拉萨': 101140100,
}

BASE_URL = 'https://www.zhipin.com'
API_URL = 'https://www.zhipin.com/wapi/zpgeek/search/joblist.json'

CSV_HEADERS = [
    'job_name', 'job_place', 'job_company', 'job_scale', 'job_salary',
    'job_education', 'job_experience', 'job_label', 'job_skill', 'job_welfare',
    'city', 'type', 'industry_category', 'industry_sub', 'data_source'
]

PROGRESS_FILE = 'hybrid_progress.json'
COOKIE_REFRESH_INTERVAL = 8  # 每N个组合后刷新Cookie


class ProgressTracker:
    def __init__(self, file_path=PROGRESS_FILE):
        self.file_path = file_path
        self.completed = self._load()

    def _load(self):
        if os.path.isfile(self.file_path):
            try:
                with open(self.file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    return set((item['city'], item['keyword']) for item in data.get('completed', []))
            except Exception:
                pass
        return set()

    def _save(self):
        data = {
            'completed': [{'city': c, 'keyword': k} for c, k in sorted(self.completed)],
            'count': len(self.completed),
        }
        with open(self.file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def is_done(self, city, keyword):
        return (city, keyword) in self.completed

    def mark_done(self, city, keyword):
        self.completed.add((city, keyword))
        self._save()


class HybridSpiderV2:
    """浏览器获取Cookie + requests全量翻页"""

    def __init__(self, keywords, cities=None, city_count=10,
                 output='real_jobs.csv', max_pages=5, resume=True):
        self.keywords = keywords
        self.city_list = list(cities) if cities else list(BOSS_CITIES.keys())[:city_count]
        self.output_file = output
        self.max_pages = max_pages
        self.resume_enabled = resume
        self.progress = ProgressTracker() if resume else None
        self.total = 0
        self.browser = None
        self.session = None
        self.request_count = 0
        self.combo_count = 0
        self.failed_combos = []

    def _get_browser(self):
        if self.browser is None:
            logger.info('[Hybrid] 启动Chrome浏览器...')
            self.browser = ChromiumPage()
        return self.browser

    def _refresh_cookies(self):
        """刷新浏览器获取新的Cookie"""
        if self.browser:
            try:
                self.browser.quit()
            except Exception:
                pass
        self.browser = None

        # 新建session
        self.session = requests.Session()

        dp = self._get_browser()
        # 访问BOSS首页让浏览器生成Cookie
        try:
            dp.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
            time.sleep(random.uniform(3, 5))
        except Exception as e:
            logger.warning(f'浏览器预热失败: {e}')

        # 提取Cookie
        cookies = {}
        try:
            if hasattr(dp, 'cookies'):
                raw = dp.cookies()
            elif hasattr(dp, 'get_cookies'):
                raw = dp.get_cookies()
            else:
                raw = []

            if isinstance(raw, dict):
                cookies = raw
            else:
                for c in raw:
                    try:
                        name = c.get('name', '') if isinstance(c, dict) else getattr(c, 'name', '')
                        value = c.get('value', '') if isinstance(c, dict) else getattr(c, 'value', '')
                        if name:
                            cookies[name] = value
                    except Exception:
                        pass
        except Exception as e:
            logger.warning(f'Cookie提取失败: {e}')

        # 更新session cookies
        for name, value in cookies.items():
            self.session.cookies.set(name, value, domain='.zhipin.com')

        self.request_count = 0
        logger.info(f'[Hybrid] Cookie已刷新 ({len(cookies)} 个)')

    def _build_headers(self, city_name, keyword, page):
        """构建请求头"""
        city_code = BOSS_CITIES.get(city_name, 100010000)
        safe_kw = quote(keyword)
        return {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Referer': f'{BASE_URL}/web/geek/job?city={city_code}&query={safe_kw}&page={page}',
            'Origin': BASE_URL,
            'Connection': 'keep-alive',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'same-origin',
        }

    def _api_search(self, city_name, keyword):
        """requests搜索一个城市+关键词，返回所有页面数据"""
        city_code = BOSS_CITIES.get(city_name, 100010000)
        all_jobs = []
        total_count = 0

        for page in range(1, self.max_pages + 1):
            headers = self._build_headers(city_name, keyword, page)
            params = {
                'scene': '1',
                'query': keyword,
                'city': str(city_code),
                'page': str(page),
                'pageSize': '30',
            }

            success = False
            for attempt in range(3):
                try:
                    resp = self.session.get(API_URL, params=params,
                                          headers=headers, timeout=20)
                    self.request_count += 1

                    if resp.status_code == 200:
                        data = resp.json()
                        code = data.get('code', -1)

                        if code == 0:
                            zp = data.get('zpData', {})
                            jobs = zp.get('jobList', [])

                            if page == 1:
                                total_count = zp.get('resCount', 0)
                                logger.info(f'  [{city_name}] {keyword}: 共{total_count}条')

                            if not jobs:
                                success = True
                                break

                            all_jobs.extend(jobs)
                            success = True

                            if len(jobs) < 30:
                                # 不足30条，自然结束
                                break
                            break
                        elif code == 35:
                            logger.warning(f'  code=35 被拦截 (page={page}, attempt={attempt+1})')
                            time.sleep(random.uniform(3, 5))
                        else:
                            logger.debug(f'  API code={code} page={page}')
                            time.sleep(random.uniform(1, 2))
                    elif resp.status_code == 403:
                        logger.warning(f'  403 page={page}')
                        time.sleep(random.uniform(3, 5))
                    else:
                        logger.debug(f'  HTTP {resp.status_code}')
                        time.sleep(random.uniform(1, 2))

                except requests.Timeout:
                    logger.debug(f'  超时 page={page}')
                    time.sleep(random.uniform(2, 3))
                except Exception as e:
                    logger.debug(f'  异常 page={page}: {e}')
                    time.sleep(random.uniform(1, 2))

            if not success:
                if page == 1 and not all_jobs:
                    # 首页就失败 → 需要刷新Cookie
                    return None, []
                logger.debug(f'  翻页终止于 page={page}')
                break

            # 页间延时
            time.sleep(random.uniform(2.0, 4.0))

        return total_count, all_jobs

    def parse_jobs(self, jobs, city_name, keyword):
        rows = []
        for j in jobs:
            rows.append([
                j.get('jobName', ''),
                j.get('areaDistrict', ''),
                j.get('brandName', ''),
                j.get('brandScaleName', ''),
                j.get('salaryDesc', ''),
                j.get('jobDegree', ''),
                j.get('jobExperience', ''),
                ','.join(j.get('jobLabels', [])),
                ','.join(j.get('skills', [])),
                ','.join(j.get('welfareList', [])),
                j.get('cityName', city_name),
                keyword,
                '',
                '',
                'BOSS直聘',
            ])
        return rows

    def save(self, rows):
        if not rows:
            return
        exists = os.path.isfile(self.output_file)
        with open(self.output_file, 'a' if exists else 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f)
            if not exists:
                writer.writerow(CSV_HEADERS)
            writer.writerows(rows)
        self.total += len(rows)

    def run(self):
        logger.info(f'{"="*60}')
        logger.info(f'[Hybrid v2] 启动: {len(self.city_list)}城市 × {len(self.keywords)}关键词')
        logger.info(f'[Hybrid v2] 每关键词最多{self.max_pages}页 (max {self.max_pages*30}条/组合)')
        logger.info(f'[Hybrid v2] 输出: {self.output_file}')
        logger.info(f'{"="*60}')

        # 初始Cookie
        self._refresh_cookies()

        try:
            for ci, city_name in enumerate(self.city_list):
                logger.info(f'--- [{ci+1}/{len(self.city_list)}] 城市: {city_name} ---')

                for keyword in self.keywords:
                    # 断点续爬
                    if self.resume_enabled and self.progress and self.progress.is_done(city_name, keyword):
                        logger.info(f'  [跳过] {keyword} (已完成)')
                        continue

                    # 定期刷新Cookie
                    if self.combo_count > 0 and self.combo_count % COOKIE_REFRESH_INTERVAL == 0:
                        logger.info(f'  定期刷新Cookie (已完成{self.combo_count}个组合)')
                        self._refresh_cookies()
                        time.sleep(random.uniform(3, 5))

                    total_count, jobs = self._api_search(city_name, keyword)

                    if jobs:
                        rows = self.parse_jobs(jobs, city_name, keyword)
                        self.save(rows)
                        self.combo_count += 1
                        logger.info(f'  [+] {keyword}: {len(rows)}条 (共{total_count}条可用) | 累计{self.total}条')

                        if self.resume_enabled and self.progress:
                            self.progress.mark_done(city_name, keyword)
                    elif total_count is None:
                        # Cookie过期，刷新后重试
                        logger.warning(f'  [!] Cookie过期，刷新后重试 {keyword}...')
                        self._refresh_cookies()
                        time.sleep(random.uniform(5, 8))
                        total_count2, jobs2 = self._api_search(city_name, keyword)
                        if jobs2:
                            rows = self.parse_jobs(jobs2, city_name, keyword)
                            self.save(rows)
                            self.combo_count += 1
                            logger.info(f'  [+] {keyword}(重试): {len(rows)}条 | 累计{self.total}条')
                            if self.resume_enabled and self.progress:
                                self.progress.mark_done(city_name, keyword)
                        else:
                            logger.warning(f'  [!] {keyword}: 重试仍失败')
                            self.failed_combos.append((city_name, keyword))
                    elif total_count == 0:
                        logger.info(f'  [-] {keyword}: 无数据')
                        if self.resume_enabled and self.progress:
                            self.progress.mark_done(city_name, keyword)
                    else:
                        logger.warning(f'  [!] {keyword}: 有{total_count}条但获取失败')
                        self.failed_combos.append((city_name, keyword))

                    # 关键词间延时
                    time.sleep(random.uniform(2.0, 4.0))

                # 城市间延时
                if ci < len(self.city_list) - 1:
                    delay = random.uniform(5, 10)
                    logger.info(f'  城市间休息 {delay:.0f}s...')
                    time.sleep(delay)

        except KeyboardInterrupt:
            logger.info('[Hybrid] 用户中断（进度已保存）')
        finally:
            if self.browser:
                try:
                    self.browser.quit()
                except Exception:
                    pass

        logger.info(f'{"="*60}')
        logger.info(f'[Hybrid v2] 完成! 总计 {self.total} 条 → {self.output_file}')
        if self.failed_combos:
            logger.warning(f'失败组合 ({len(self.failed_combos)}):')
            for c, kw in self.failed_combos:
                logger.warning(f'  - {c}/{kw}')
        return self.total


def main():
    parser = argparse.ArgumentParser(description='浏览器+API混合爬虫 v2')
    parser.add_argument('--cities', type=int, default=10)
    parser.add_argument('--keywords', type=str, nargs='*')
    parser.add_argument('--all-industries', action='store_true')
    parser.add_argument('--pages', type=int, default=5)
    parser.add_argument('--output', type=str, default='real_jobs.csv')
    parser.add_argument('--no-resume', action='store_true')
    args = parser.parse_args()

    if args.keywords:
        keywords = args.keywords
    elif args.all_industries:
        keywords = []
        for ind, kws in INDUSTRY_KEYWORDS.items():
            keywords.extend(kws[:3])
        keywords = sorted(set(keywords))
    else:
        # 高产量关键词：覆盖主要岗位类型，数据量大
        keywords = [
            # IT/互联网（数据量最大）
            'Java开发', 'Python开发', '前端开发', '数据分析', '产品经理',
            '算法工程师', '测试工程师', '运维工程师', 'C++开发',
            # 通用职能
            '销售', '会计', '行政', '人力资源',
            # 新兴岗位
            '新媒体运营', '电商运营',
            # 传统行业
            '护士', '教师', '采购', '电气工程师',
        ]

    spider = HybridSpiderV2(
        keywords=keywords,
        city_count=args.cities,
        output=args.output,
        max_pages=args.pages,
        resume=not args.no_resume,
    )

    total = spider.run()
    return total


if __name__ == '__main__':
    main()
