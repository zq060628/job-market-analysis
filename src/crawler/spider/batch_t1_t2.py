"""
T1+T2 城市定向批量采集脚本
==========================
针对一线（T1）和新一线（T2）城市进行重点采集，修正数据分布偏差。

目标：
  T1（一线4城）：每城 3,000-4,000 条 → 共约 12,000 条
  T2（新一线22城）：每城 500-1,500 条 → 共约 11,000 条

策略：
  - T1 城市：18个高覆盖关键词 × 8页 × 30条 = 每城最多 4,320 条
  - T2 城市：18个高覆盖关键词 × 4页 × 30条 = 每城最多 2,160 条
  - 使用 boss_cookies.json 认证，避免反爬拦截
  - 支持断点续爬，按城市组独立进度

用法:
  python batch_t1_t2.py                          # 全部 T1+T2 城市
  python batch_t1_t2.py --group t1               # 仅 T1 城市
  python batch_t1_t2.py --group t2               # 仅 T2 城市
  python batch_t1_t2.py --city 北京 --city 上海   # 指定城市
  python batch_t1_t2.py --t1-pages 10 --t2-pages 5  # 自定义页数
  python batch_t1_t2.py --cookie-file my_cookies.json
  python batch_t1_t2.py --no-resume              # 强制重新采集
"""

import csv
import json
import os
import sys
import time
import random
import logging
import argparse
from collections import Counter
from urllib.parse import quote

import requests

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# ============================================================
# 城市分组定义
# ============================================================

# T1: 一线城市（4城）— 招聘市场占 38.9%
T1_CITIES = ['北京', '上海', '深圳', '广州']

# T2: 新一线城市（22城）— 招聘市场占 35.7%
T2_CITIES = [
    '杭州', '苏州', '成都', '武汉', '南京', '重庆', '天津',
    '西安', '长沙', '青岛', '郑州', '东莞', '宁波', '合肥',
    '佛山', '无锡', '厦门', '福州', '沈阳', '济南', '昆明', '大连',
]

# 完整 BOSS 城市代码
BOSS_CITIES = {
    '全国': 100010000,
    '北京': 101010100, '上海': 101020100, '天津': 101030100, '重庆': 101040100,
    '哈尔滨': 101050100, '齐齐哈尔': 101050200, '牡丹江': 101050300,
    '长春': 101060100, '吉林': 101060200, '四平': 101060300,
    '沈阳': 101070100, '大连': 101070200, '鞍山': 101070300, '丹东': 101070600,
    '呼和浩特': 101080100, '包头': 101080200,
    '石家庄': 101090100, '保定': 101090200, '张家口': 101090300, '唐山': 101090500,
    '廊坊': 101090600, '邯郸': 101091000, '秦皇岛': 101091100, '沧州': 101090700,
    '太原': 101100100, '大同': 101100200,
    '西安': 101110100, '咸阳': 101110200,
    '济南': 101120100, '青岛': 101120200, '淄博': 101120300, '烟台': 101120500,
    '潍坊': 101120600, '济宁': 101120700, '泰安': 101120800, '临沂': 101120900,
    '威海': 101121300, '聊城': 101121700, '日照': 101121500,
    '乌鲁木齐': 101130100, '西宁': 101150100,
    '兰州': 101160100, '天水': 101160900, '银川': 101170100,
    '郑州': 101180100, '洛阳': 101180900, '南阳': 101180700, '新乡': 101180300,
    '开封': 101180800, '许昌': 101180400, '安阳': 101180200,
    '南京': 101190100, '苏州': 101190400, '无锡': 101190200, '常州': 101191100,
    '南通': 101190500, '徐州': 101190800, '扬州': 101190600, '镇江': 101190300,
    '盐城': 101190700, '淮安': 101190900, '泰州': 101191200,
    '武汉': 101200100, '宜昌': 101200900, '襄阳': 101200200,
    '杭州': 101210100, '宁波': 101210400, '温州': 101210700, '嘉兴': 101210300,
    '湖州': 101210200, '绍兴': 101210500, '金华': 101210900, '台州': 101210600,
    '合肥': 101220100, '芜湖': 101220300, '蚌埠': 101220200, '马鞍山': 101220500,
    '福州': 101230100, '厦门': 101230200, '泉州': 101230500, '莆田': 101230400,
    '南昌': 101240100, '九江': 101240200, '赣州': 101240700,
    '长沙': 101250100, '株洲': 101250300, '湘潭': 101250200, '衡阳': 101250400,
    '岳阳': 101251000, '常德': 101250600,
    '贵阳': 101260100, '遵义': 101260200,
    '成都': 101270100, '绵阳': 101270400, '宜宾': 101271100, '南充': 101270500,
    '泸州': 101271000, '德阳': 101271700,
    '广州': 101280100, '深圳': 101280600, '东莞': 101281600, '佛山': 101280800,
    '珠海': 101280700, '惠州': 101280300, '中山': 101281700, '汕头': 101280500,
    '江门': 101281100, '湛江': 101281000,
    '昆明': 101290100, '曲靖': 101290200,
    '南宁': 101300100, '桂林': 101300500, '柳州': 101300300,
    '海口': 101310100, '三亚': 101310200, '拉萨': 101140100,
}

# ============================================================
# 高覆盖关键词（覆盖各主要行业，确保数据多样性）
# ============================================================
HIGH_COVERAGE_KEYWORDS = [
    # IT/互联网
    'Java开发', '前端开发', 'Python开发', '数据分析', '产品经理',
    '算法工程师', '测试工程师', '运维工程师',
    # 金融
    '金融分析师', '投资经理',
    # 通用职能
    '销售', '会计', '人力资源', '行政专员',
    # 新兴/热门
    '新媒体运营', '电商运营', '人工智能',
    # 传统行业
    '电气工程师', '机械工程师',
]

# ============================================================
# 配置常量
# ============================================================
BASE_URL = 'https://www.zhipin.com'
API_URL = 'https://www.zhipin.com/wapi/zpgeek/search/joblist.json'
PROGRESS_FILE_T1 = 'batch_t1_progress.json'
PROGRESS_FILE_T2 = 'batch_t2_progress.json'

USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15',
]

CSV_HEADERS = [
    'job_name', 'job_place', 'job_company', 'job_scale', 'job_salary',
    'job_education', 'job_experience', 'job_label', 'job_skill', 'job_welfare',
    'city', 'type', 'industry_category', 'industry_sub', 'data_source'
]


class ProgressTracker:
    """断点续爬进度管理"""

    def __init__(self, file_path):
        self.file_path = file_path
        self.completed = self._load()

    def _load(self):
        if os.path.isfile(self.file_path):
            try:
                with open(self.file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    return set((item['city'], item['keyword'], item.get('page', 'all'))
                              for item in data.get('completed', []))
            except Exception:
                pass
        return set()

    def save(self):
        data = {
            'completed': [{'city': c, 'keyword': k, 'page': p}
                         for c, k, p in sorted(self.completed)],
            'count': len(self.completed),
        }
        with open(self.file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def is_done(self, city, keyword):
        return (city, keyword, 'all') in self.completed

    def mark_done(self, city, keyword):
        self.completed.add((city, keyword, 'all'))
        self.save()


class CookieManager:
    """Cookie 加载与刷新"""

    @staticmethod
    def load_from_file(file_path):
        if not file_path or not os.path.isfile(file_path):
            return {}
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}

    @staticmethod
    def inject(session, cookies_dict, domain='.zhipin.com'):
        count = 0
        for name, value in cookies_dict.items():
            if value and isinstance(value, str) and len(value) > 0:
                session.cookies.set(name, value, domain=domain)
                count += 1
        return count

    @staticmethod
    def refresh_from_browser(output_file):
        """从浏览器刷新 Cookie"""
        try:
            from DrissionPage import ChromiumPage
        except ImportError:
            logger.error('需要 DrissionPage: pip install DrissionPage')
            return {}

        logger.info('启动浏览器刷新 Cookie...')
        page = None
        try:
            page = ChromiumPage()
            page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
            time.sleep(5)

            cookies = {}
            try:
                if hasattr(page, 'cookies'):
                    raw = page.cookies()
                elif hasattr(page, 'get_cookies'):
                    raw = page.get_cookies()
                else:
                    raw = []

                if isinstance(raw, dict):
                    cookies = raw
                else:
                    for c in raw:
                        name = c.get('name', '') if isinstance(c, dict) else getattr(c, 'name', '')
                        value = c.get('value', '') if isinstance(c, dict) else getattr(c, 'value', '')
                        if name:
                            cookies[name] = value
            except Exception as e:
                logger.error(f'Cookie 提取失败: {e}')

            if cookies:
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(cookies, f, ensure_ascii=False, indent=2)
                logger.info(f'已保存 {len(cookies)} 个 Cookie → {output_file}')
            return cookies
        except Exception as e:
            logger.error(f'刷新失败: {e}')
            return {}
        finally:
            if page:
                try:
                    page.quit()
                except Exception:
                    pass


class TierBatchCrawler:
    """T1/T2 城市批量采集器"""

    def __init__(self, cities, tier_label, keywords=None, output=None,
                 max_pages=5, resume=True, cookie_file=None):
        self.city_list = [c for c in cities if c in BOSS_CITIES]
        unknown = [c for c in cities if c not in BOSS_CITIES]
        if unknown:
            logger.warning(f'无BOSS代码的城市: {unknown}')

        self.tier_label = tier_label
        self.keywords = keywords or HIGH_COVERAGE_KEYWORDS
        self.output_file = output or f'{tier_label}_jobs.csv'
        self.max_pages = max_pages
        self.resume_enabled = resume
        self.cookie_file = cookie_file
        self.progress = ProgressTracker(
            f'batch_{tier_label}_progress.json'
        ) if resume else None
        self.session = None
        self.total = 0
        self.request_count = 0
        self.failed_combos = []
        self.city_totals = {}

    def _init_session(self, force=False):
        """初始化 Session 并注入 Cookie"""
        if self.session and not force:
            return

        if self.session:
            self.session.close()

        self.session = requests.Session()

        # 加载 Cookie
        cookie_loaded = False
        if self.cookie_file:
            cookies = CookieManager.load_from_file(self.cookie_file)
        else:
            default = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'boss_cookies.json')
            cookies = CookieManager.load_from_file(default)

        if cookies:
            count = CookieManager.inject(self.session, cookies)
            logger.info(f'已注入 {count} 个 Cookie')
            cookie_loaded = True

        # 预热 session
        try:
            warmup_url = f'{BASE_URL}/web/geek/job?city=101010100&query=Java'
            headers = self._build_headers()
            resp = self.session.get(warmup_url, headers=headers, timeout=15)
            logger.debug(f'Session 预热: HTTP {resp.status_code}')
        except Exception as e:
            logger.debug(f'Session 预热异常: {e}')

        self.request_count = 0

        if not cookie_loaded:
            logger.warning('[WARN] 未加载 Cookie，可能被反爬拦截!')
        else:
            logger.info('Session 就绪 (已认证)')

    def _build_headers(self, referer=None):
        ua = random.choice(USER_AGENTS)
        headers = {
            'User-Agent': ua,
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': random.choice([
                'zh-CN,zh;q=0.9,en;q=0.8',
                'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7',
                'zh-CN,zh-TW;q=0.9,zh;q=0.8,en;q=0.7',
            ]),
            'Accept-Encoding': 'gzip, deflate, br',
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
            'Origin': BASE_URL,
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'same-origin',
        }
        if referer:
            try:
                referer.encode('latin-1')
            except UnicodeEncodeError:
                referer = quote(referer, safe='/:?=&%')
            headers['Referer'] = referer
        return headers

    def _api_search(self, city_name, keyword):
        """搜索指定城市+关键词"""
        city_code = BOSS_CITIES.get(city_name)
        if not city_code:
            return 0, []

        all_jobs = []
        total_count = 0
        blocked_count = 0

        for page in range(1, self.max_pages + 1):
            safe_kw = quote(keyword)
            if page == 1:
                referer = f'{BASE_URL}/web/geek/job?city={city_code}&query={safe_kw}'
            else:
                referer = f'{BASE_URL}/web/geek/job?city={city_code}&query={safe_kw}&page={page}'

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
                    headers = self._build_headers(referer=referer)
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

                            if not jobs:
                                success = True
                                break

                            all_jobs.extend(jobs)
                            success = True

                            if len(jobs) < 30:
                                break
                            break
                        elif code == 62 or code == 35:
                            # 限流或被拦截
                            blocked_count += 1
                            time.sleep(random.uniform(5, 8))
                        else:
                            logger.debug(f'  API code={code} page={page}')
                            time.sleep(random.uniform(2, 4))
                    elif resp.status_code == 403:
                        blocked_count += 1
                        logger.debug(f'  403 page={page} attempt={attempt+1}')
                        time.sleep(random.uniform(5, 10))
                    elif resp.status_code == 429:
                        blocked_count += 1
                        logger.debug(f'  429 page={page}')
                        time.sleep(random.uniform(8, 15))
                    else:
                        time.sleep(random.uniform(1, 3))

                except requests.Timeout:
                    time.sleep(random.uniform(3, 5))
                except Exception as e:
                    logger.debug(f'  异常 page={page}: {e}')
                    time.sleep(random.uniform(2, 4))

            # 如果连续被拦截，提前终止
            if blocked_count >= 3:
                logger.warning(f'  连续被拦截 {blocked_count} 次，跳过剩余页面')
                break

            if not success:
                break

            # 页间延时
            time.sleep(random.uniform(2.0, 4.5))

        return total_count, all_jobs

    def parse_jobs(self, jobs, city_name, keyword):
        """解析岗位数据"""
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
        """执行批量采集"""
        total_combos = len(self.city_list) * len(self.keywords)
        logger.info(f'{"="*60}')
        logger.info(f'[{self.tier_label.upper()}] 城市批量采集启动')
        logger.info(f'  目标: {len(self.city_list)} 城市 × {len(self.keywords)} 关键词')
        logger.info(f'  每关键词: 最多 {self.max_pages} 页 (max {self.max_pages * 30} 条)')
        logger.info(f'  理论最大: {total_combos * self.max_pages * 30:,} 条')
        logger.info(f'  输出: {self.output_file}')
        logger.info(f'  城市: {", ".join(self.city_list)}')
        logger.info(f'{"="*60}')

        self._init_session()

        try:
            for ci, city_name in enumerate(self.city_list):
                logger.info(f'--- [{ci+1}/{len(self.city_list)}] {city_name} ---')
                self.city_totals[city_name] = 0

                for keyword in self.keywords:
                    # 断点续爬
                    if self.resume_enabled and self.progress and self.progress.is_done(city_name, keyword):
                        continue

                    total_count, jobs = self._api_search(city_name, keyword)

                    if jobs:
                        rows = self.parse_jobs(jobs, city_name, keyword)
                        self.save(rows)
                        self.city_totals[city_name] += len(rows)
                        logger.info(f'  [OK] {keyword}: {len(rows)} 条 / {total_count} 可用'
                                   f' | 本城 {self.city_totals[city_name]}')
                        if self.resume_enabled and self.progress:
                            self.progress.mark_done(city_name, keyword)
                    elif total_count == 0:
                        logger.info(f'  [ERR] {keyword}: 该城市无此岗位')
                        if self.resume_enabled and self.progress:
                            self.progress.mark_done(city_name, keyword)
                    else:
                        logger.warning(f'  [WARN] {keyword}: 有 {total_count} 条但爬取失败')
                        self.failed_combos.append((city_name, keyword))

                    # 关键词间延时
                    time.sleep(random.uniform(2.5, 5.0))

                logger.info(f'  {city_name} 本轮: {self.city_totals[city_name]} 条 | 累计: {self.total}')

                # 城市间延时
                if ci < len(self.city_list) - 1:
                    delay = random.uniform(8, 15)
                    logger.info(f'  --- 城市间休息 {delay:.0f}s ---')
                    time.sleep(delay)

        except KeyboardInterrupt:
            logger.info('用户中断（进度已保存）')

        # 汇总
        logger.info(f'{"="*60}')
        logger.info(f'[{self.tier_label.upper()}] 采集完成!')
        logger.info(f'  总记录: {self.total:,} 条')
        logger.info(f'  输出文件: {self.output_file}')
        for city, cnt in sorted(self.city_totals.items(), key=lambda x: -x[1]):
            bar = '█' * min(30, cnt // 100)
            logger.info(f'    {city:6s} {cnt:>6,} 条 {bar}')
        if self.failed_combos:
            logger.warning(f'  失败: {len(self.failed_combos)} 个组合')
        logger.info(f'{"="*60}')
        return self.total


def main():
    parser = argparse.ArgumentParser(
        description='T1+T2 城市定向批量采集（修正数据分布偏差）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python batch_t1_t2.py                           # 全部 T1+T2 城市
  python batch_t1_t2.py --group t1                # 仅 T1 城市
  python batch_t1_t2.py --group t2                # 仅 T2 城市
  python batch_t1_t2.py --city 北京 --city 上海    # 指定城市
  python batch_t1_t2.py --t1-pages 10 --t2-pages 5 # T1每关键词10页, T2每关键词5页
  python batch_t1_t2.py --cookie-file my_cookies.json
        """
    )
    parser.add_argument('--group', type=str, choices=['t1', 't2', 'all'],
                        default='all', help='目标城市组 (默认: all)')
    parser.add_argument('--city', type=str, nargs='*',
                        help='手动指定城市（覆盖 --group）')
    parser.add_argument('--keywords', type=str, nargs='*',
                        help='自定义关键词')
    parser.add_argument('--t1-pages', type=int, default=8,
                        help='T1 每关键词页数 (默认: 8, 每页30条, 理论最大4320/城)')
    parser.add_argument('--t2-pages', type=int, default=4,
                        help='T2 每关键词页数 (默认: 4, 每页30条, 理论最大2160/城)')
    parser.add_argument('--pages', type=int, default=None,
                        help='统一页数（覆盖 --t1-pages 和 --t2-pages）')
    parser.add_argument('--output-dir', type=str, default='.',
                        help='输出目录')
    parser.add_argument('--cookie-file', type=str, default=None,
                        help='BOSS Cookie JSON 文件')
    parser.add_argument('--no-resume', action='store_true',
                        help='禁用断点续爬')
    args = parser.parse_args()

    resume = not args.no_resume
    keywords = args.keywords if args.keywords else HIGH_COVERAGE_KEYWORDS

    # Cookie 文件
    cookie_file = args.cookie_file
    if not cookie_file:
        default = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'boss_cookies.json')
        if os.path.isfile(default):
            cookie_file = default
            logger.info(f'使用默认 Cookie: {default}')

    results = {}

    # ==== T1 城市 ====
    if args.group in ('t1', 'all'):
        t1_pages = args.pages if args.pages else args.t1_pages
        t1_cities = args.city if args.city else T1_CITIES
        if args.city:
            t1_cities = [c for c in args.city if c in T1_CITIES]

        if t1_cities:
            logger.info(f'\n{"#"*60}')
            logger.info(f'# T1 一线城市: {len(t1_cities)} 城 × {len(keywords)} 关键词 × {t1_pages} 页')
            logger.info(f'# 目标: 每城 ~{t1_pages * 30 * len(keywords) // 2} 条')
            logger.info(f'{"#"*60}')

            crawler = TierBatchCrawler(
                cities=t1_cities,
                tier_label='t1',
                keywords=keywords,
                output=os.path.join(args.output_dir, 't1_jobs.csv'),
                max_pages=t1_pages,
                resume=resume,
                cookie_file=cookie_file,
            )
            try:
                total = crawler.run()
                results['t1'] = {'total': total, 'cities': t1_cities}
            except Exception as e:
                logger.error(f'T1 采集异常: {e}', exc_info=True)

    # ==== T2 城市 ====
    if args.group in ('t2', 'all'):
        t2_pages = args.pages if args.pages else args.t2_pages
        t2_cities = args.city if args.city else T2_CITIES
        if args.city:
            t2_cities = [c for c in args.city if c in T2_CITIES]

        if t2_cities:
            logger.info(f'\n{"#"*60}')
            logger.info(f'# T2 新一线城市: {len(t2_cities)} 城 × {len(keywords)} 关键词 × {t2_pages} 页')
            logger.info(f'# 目标: 每城 ~{t2_pages * 30 * len(keywords) // 2} 条')
            logger.info(f'{"#"*60}')

            crawler = TierBatchCrawler(
                cities=t2_cities,
                tier_label='t2',
                keywords=keywords,
                output=os.path.join(args.output_dir, 't2_jobs.csv'),
                max_pages=t2_pages,
                resume=resume,
                cookie_file=cookie_file,
            )
            try:
                total = crawler.run()
                results['t2'] = {'total': total, 'cities': t2_cities}
            except Exception as e:
                logger.error(f'T2 采集异常: {e}', exc_info=True)

    # ==== 最终汇总 ====
    logger.info(f'\n{"="*60}')
    logger.info('  全部采集完成!')
    grand_total = sum(r['total'] for r in results.values())
    logger.info(f'  总计: {grand_total:,} 条')
    for tier, r in results.items():
        logger.info(f'    {tier.upper()}: {r["total"]:,} 条 ({len(r["cities"])} 城)')
    logger.info(f'{"="*60}')


if __name__ == '__main__':
    main()
