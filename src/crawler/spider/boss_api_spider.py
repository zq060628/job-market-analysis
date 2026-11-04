"""
BOSS直聘 API 直连爬虫 — 纯 requests 版本（主力方案）
====================================================
无需浏览器，直接调用 BOSS 搜索 API。
特性：
  - 反反爬增强：Cookie 预热、请求头多样化、Referer 链条
  - 指数退避重试 + 自适应延时（BackoffController）
  - 断点续爬（crawl_progress.json）
  - Session 健康检查（自动重新初始化）
  - 行业分类集成

用法:
  python boss_api_spider.py --cities 10 --keywords "Java开发" "Python开发"
  python boss_api_spider.py --all-industries --cities 20 --pages 5
  python boss_api_spider.py --industry 金融业 --resume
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

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# 添加后端路径
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'backend'))
try:
    from apps.industry.classifier import classify_industry
    HAS_CLASSIFIER = True
except ImportError:
    HAS_CLASSIFIER = False
    logger.info("[INFO] 行业分类器不可用，将跳过行业分类")

try:
    from industry_keywords import INDUSTRY_KEYWORDS, ALL_KEYWORDS
except ImportError:
    INDUSTRY_KEYWORDS = {}
    ALL_KEYWORDS = ['Java开发', 'Python开发', '前端开发', '数据分析', '产品经理']

# Cookie 加载器
try:
    from cookie_loader import load_boss_cookies, inject_cookies, create_authenticated_session
    HAS_COOKIE_LOADER = True
except ImportError:
    HAS_COOKIE_LOADER = False
    logger.info("[INFO] Cookie 加载器不可用，将使用无认证模式")

# ============================================================
# 配置常量
# ============================================================

# BOSS直聘 完整城市代码
BOSS_CITIES = {
    # -- 直辖市 --
    '全国': 100010000,
    '北京': 101010100, '上海': 101020100, '天津': 101030100, '重庆': 101040100,
    # -- 黑龙江 --
    '哈尔滨': 101050100, '齐齐哈尔': 101050200, '牡丹江': 101050300, '佳木斯': 101050400,
    '绥化': 101050500, '黑河': 101050600, '伊春': 101050700, '大庆': 101050800,
    # -- 吉林 --
    '长春': 101060100, '吉林': 101060200, '四平': 101060300, '通化': 101060400,
    # -- 辽宁 --
    '沈阳': 101070100, '大连': 101070200, '鞍山': 101070300, '丹东': 101070600,
    # -- 内蒙古 --
    '呼和浩特': 101080100, '包头': 101080200, '赤峰': 101080500,
    # -- 河北 --
    '石家庄': 101090100, '保定': 101090200, '张家口': 101090300, '唐山': 101090500,
    '廊坊': 101090600, '沧州': 101090700, '邯郸': 101091000, '秦皇岛': 101091100,
    # -- 山西 --
    '太原': 101100100, '大同': 101100200,
    # -- 陕西 --
    '西安': 101110100, '咸阳': 101110200, '延安': 101110300,
    # -- 山东 --
    '济南': 101120100, '青岛': 101120200, '淄博': 101120300, '烟台': 101120500,
    '潍坊': 101120600, '济宁': 101120700, '泰安': 101120800, '临沂': 101120900,
    '威海': 101121300, '聊城': 101121700, '日照': 101121500, '德州': 101120400,
    # -- 新疆 --
    '乌鲁木齐': 101130100,
    # -- 青海 --
    '西宁': 101150100,
    # -- 甘肃 --
    '兰州': 101160100, '天水': 101160900,
    # -- 宁夏 --
    '银川': 101170100,
    # -- 河南 --
    '郑州': 101180100, '洛阳': 101180900, '南阳': 101180700, '新乡': 101180300,
    '开封': 101180800, '许昌': 101180400, '安阳': 101180200, '商丘': 101181000,
    '周口': 101181400, '驻马店': 101181600, '信阳': 101180600,
    # -- 江苏 --
    '南京': 101190100, '苏州': 101190400, '无锡': 101190200, '常州': 101191100,
    '南通': 101190500, '徐州': 101190800, '扬州': 101190600, '镇江': 101190300,
    '盐城': 101190700, '淮安': 101190900, '连云港': 101191000, '泰州': 101191200,
    # -- 湖北 --
    '武汉': 101200100, '宜昌': 101200900, '襄阳': 101200200, '荆州': 101200800,
    # -- 浙江 --
    '杭州': 101210100, '宁波': 101210400, '温州': 101210700, '嘉兴': 101210300,
    '湖州': 101210200, '绍兴': 101210500, '金华': 101210900, '台州': 101210600,
    # -- 安徽 --
    '合肥': 101220100, '芜湖': 101220300, '蚌埠': 101220200, '马鞍山': 101220500,
    # -- 福建 --
    '福州': 101230100, '厦门': 101230200, '泉州': 101230500, '莆田': 101230400,
    '漳州': 101230600,
    # -- 江西 --
    '南昌': 101240100, '九江': 101240200, '赣州': 101240700,
    # -- 湖南 --
    '长沙': 101250100, '株洲': 101250300, '湘潭': 101250200, '衡阳': 101250400,
    '岳阳': 101251000, '常德': 101250600,
    # -- 贵州 --
    '贵阳': 101260100, '遵义': 101260200,
    # -- 四川 --
    '成都': 101270100, '绵阳': 101270400, '宜宾': 101271100, '南充': 101270500,
    '泸州': 101271000, '德阳': 101271700, '乐山': 101271400,
    # -- 广东 --
    '广州': 101280100, '深圳': 101280600, '东莞': 101281600, '佛山': 101280800,
    '珠海': 101280700, '惠州': 101280300, '中山': 101281700, '汕头': 101280500,
    '江门': 101281100, '湛江': 101281000, '肇庆': 101280900,
    # -- 云南 --
    '昆明': 101290100, '曲靖': 101290200,
    # -- 广西 --
    '南宁': 101300100, '桂林': 101300500, '柳州': 101300300,
    # -- 海南 --
    '海口': 101310100, '三亚': 101310200,
    # -- 西藏 --
    '拉萨': 101140100,
}

# User-Agent 池（最新 Chrome/Firefox/Safari）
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

# Accept-Language 变体
ACCEPT_LANGUAGES = [
    'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
    'zh-CN,zh;q=0.9,en;q=0.7',
    'zh-CN,zh-TW;q=0.9,zh;q=0.8,en;q=0.7',
    'zh-CN,zh-HK;q=0.9,zh;q=0.8,en-US;q=0.7,en;q=0.6',
]

# Accept-Encoding 变体
ACCEPT_ENCODINGS = [
    'gzip, deflate, br, zstd',
    'gzip, deflate, br',
]

# Sec-Fetch-* 头部组合
SEC_FETCH_PROFILES = [
    {'Sec-Fetch-Dest': 'empty', 'Sec-Fetch-Mode': 'cors', 'Sec-Fetch-Site': 'same-origin'},
    {'Sec-Fetch-Dest': 'empty', 'Sec-Fetch-Mode': 'cors', 'Sec-Fetch-Site': 'same-origin'},
    {'Sec-Fetch-Dest': 'empty', 'Sec-Fetch-Mode': 'cors', 'Sec-Fetch-Site': 'same-site'},
]

CSV_HEADERS = [
    'job_name', 'job_place', 'job_company', 'job_scale', 'job_salary',
    'job_education', 'job_experience', 'job_label', 'job_skill', 'job_welfare',
    'city', 'type', 'industry_category', 'industry_sub', 'data_source'
]

API_URL = 'https://www.zhipin.com/wapi/zpgeek/search/joblist.json'
BASE_URL = 'https://www.zhipin.com'
PROGRESS_FILE = 'crawl_progress.json'

# 延时参数
DELAY_PAGE_MIN = 2.0        # 页面间最小延时
DELAY_PAGE_MAX = 5.0        # 页面间最大延时
DELAY_KEYWORD_MIN = 3.0     # 关键词间最小延时
DELAY_KEYWORD_MAX = 7.0     # 关键词间最大延时
DELAY_CITY_MIN = 5.0        # 城市间最小延时
DELAY_CITY_MAX = 10.0       # 城市间最大延时
HEALTH_CHECK_INTERVAL = 5   # 每 N 个请求做一次健康检查


# ============================================================
# 辅助类
# ============================================================

class BackoffController:
    """指数退避 + 自适应延时控制器"""

    def __init__(self, base_delay=3.0, max_delay=60.0, jitter=0.5):
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.jitter = jitter
        self.consecutive_failures = 0
        self.consecutive_successes = 0
        self.current_delay = base_delay

    def success(self):
        """记录一次成功"""
        self.consecutive_failures = 0
        self.consecutive_successes += 1
        # 连续成功后逐渐降低基础延时
        if self.consecutive_successes > 10:
            self.current_delay = max(self.base_delay, self.current_delay * 0.9)
            self.consecutive_successes = 0

    def failure(self, is_403=False):
        """记录一次失败，返回退避延时"""
        self.consecutive_failures += 1
        self.consecutive_successes = 0
        # 403 反爬惩罚更大
        factor = 3 if is_403 else 2
        backoff = min(self.base_delay * (factor ** self.consecutive_failures), self.max_delay)
        self.current_delay = min(self.current_delay * 1.5, self.max_delay)
        jittered = backoff + random.uniform(0, self.jitter * backoff)
        return jittered

    def page_delay(self):
        """获取正常翻页延时"""
        base = max(DELAY_PAGE_MIN, self.current_delay * 0.6)
        return base + random.uniform(0, min(3.0, self.current_delay))

    def keyword_delay(self):
        """获取关键词间延时"""
        return self.current_delay + random.uniform(0, 3.0)

    def city_delay(self):
        """获取城市间延时"""
        return self.current_delay * 2 + random.uniform(0, 4.0)

    def reset(self):
        """重置状态（新城市/新 session）"""
        self.consecutive_failures = 0
        self.consecutive_successes = 0
        self.current_delay = self.base_delay


class ProgressTracker:
    """断点续爬进度追踪"""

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
                logger.warning(f"进度文件损坏，将重新开始")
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

    def clear(self):
        self.completed = set()
        if os.path.isfile(self.file_path):
            os.remove(self.file_path)


# ============================================================
# BOSS API 爬虫
# ============================================================

class BossAPISpider:
    """BOSS直聘 API 直连爬虫（主力方案）"""

    def __init__(self, keywords, cities=None, city_count=20,
                 output='job_data.csv', max_pages=5, resume=True,
                 cookie_file=None):
        self.keywords = keywords
        self.city_list = list(cities) if cities else list(BOSS_CITIES.keys())[:city_count]
        self.output_file = output
        self.max_pages = max_pages
        self.resume_enabled = resume
        self.cookie_file = cookie_file  # 外部 Cookie 文件路径
        self.session = None
        self.backoff = BackoffController()
        self.progress = ProgressTracker(PROGRESS_FILE) if resume else None
        self.total = 0
        self.total_pages_fetched = 0
        self.request_count = 0
        self.failed_combos = []  # 记录失败的城市+关键词组合

    # ---- 请求头构建 ----

    @staticmethod
    def _safe_url(url):
        """确保 URL 仅含 ASCII 字符（HTTP 头要求），对非 ASCII 部分做百分号编码"""
        try:
            url.encode('latin-1')
            return url
        except UnicodeEncodeError:
            # 分离路径和查询字符串，对中文部分编码
            from urllib.parse import urlparse, urlunparse, quote
            # 简单策略：对整个 URL 中非 ASCII 字符编码
            return quote(url, safe='/:?=&%')
        return url

    def _randomize_headers(self, referer=None):
        """构建随机化的请求头组合"""
        ua = random.choice(USER_AGENTS)
        sec = random.choice(SEC_FETCH_PROFILES)
        headers = {
            'User-Agent': ua,
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': random.choice(ACCEPT_LANGUAGES),
            'Accept-Encoding': random.choice(ACCEPT_ENCODINGS),
            'Cache-Control': random.choice(['no-cache', 'max-age=0']),
            'Connection': 'keep-alive',
            'Origin': BASE_URL,
            **{k: v for k, v in sec.items()},
        }
        if referer:
            headers['Referer'] = self._safe_url(referer)
        return headers

    # ---- Session 管理 ----

    def _init_session(self, force=False):
        """初始化/重新初始化 session，优先使用外部 Cookie 文件"""
        if self.session and not force:
            return

        if self.session:
            self.session.close()

        self.session = requests.Session()

        # 优先加载外部 Cookie（用户登录后的 Cookie）
        cookie_loaded = False
        if self.cookie_file and os.path.isfile(self.cookie_file):
            logger.info(f'[BOSS API] 从 {self.cookie_file} 加载 Cookie...')
            cookies = load_boss_cookies(self.cookie_file)
            if cookies:
                for name, value in cookies.items():
                    if value and isinstance(value, str):
                        self.session.cookies.set(name, value, domain='.zhipin.com')
                cookie_loaded = True
                logger.info(f'[BOSS API] 已加载 {len(cookies)} 个 Cookie')
        elif HAS_COOKIE_LOADER:
            # 尝试从默认位置加载
            default_cookie = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'boss_cookies.json')
            if os.path.isfile(default_cookie):
                logger.info(f'[BOSS API] 从默认位置加载 Cookie: {default_cookie}')
                cookies = load_boss_cookies(default_cookie)
                if cookies:
                    for name, value in cookies.items():
                        if value and isinstance(value, str):
                            self.session.cookies.set(name, value, domain='.zhipin.com')
                    cookie_loaded = True
                    logger.info(f'[BOSS API] 已加载 {len(cookies)} 个默认 Cookie')

        # Cookie 预热（即使有外部 Cookie 也做一次，确保 session 完整）
        warmup_pages = [
            (f'{BASE_URL}/web/geek/job', '搜索首页', None),
            (f'{BASE_URL}/web/geek/job?city=101010100', '北京搜索页', f'{BASE_URL}/web/geek/job'),
            (f'{BASE_URL}/', 'BOSS首页', None),
        ]

        warmup_success = 0
        for url, desc, ref in warmup_pages:
            try:
                headers = self._randomize_headers(referer=ref)
                resp = self.session.get(url, headers=headers, timeout=15)
                if resp.status_code == 200:
                    warmup_success += 1
                    logger.debug(f'  Session预热 [{desc}]: OK ({len(resp.cookies)} new cookies)')
                elif resp.status_code == 302 or resp.status_code == 301:
                    logger.debug(f'  Session预热 [{desc}]: 重定向 (可能需刷新Cookie)')
                else:
                    logger.debug(f'  Session预热 [{desc}]: HTTP {resp.status_code}')
            except Exception as e:
                logger.debug(f'  Session预热 [{desc}]: {e}')
            time.sleep(random.uniform(0.8, 1.5))

        if cookie_loaded:
            logger.info(f'[BOSS API] Session 就绪 (外部Cookie + 预热 {warmup_success}/{len(warmup_pages)})')
        elif warmup_success >= 1:
            logger.info(f'[BOSS API] Session 初始化成功 (无Cookie预热 {warmup_success}/{len(warmup_pages)} 页)')
        else:
            logger.warning('[BOSS API] Session 初始化可能不完整，继续尝试...')

        self.request_count = 0
        self.backoff.reset()

    def _health_check(self):
        """Session 健康检查：探测是否被拦截"""
        try:
            headers = self._randomize_headers(
                referer=f'{BASE_URL}/web/geek/job?city=101010100'
            )
            params = {
                'scene': '1',
                'query': 'Java',
                'city': '101010100',
                'page': '1',
                'pageSize': '1',  # 只需 1 条做探测
            }
            resp = self.session.get(API_URL, params=params,
                                   headers=headers, timeout=15)
            if resp.status_code == 403:
                logger.warning('[BOSS API] 健康检查 403 — Session 可能被拦截，重新初始化...')
                self._init_session(force=True)
                return False
            elif resp.status_code == 200:
                return True
            else:
                logger.debug(f'[BOSS API] 健康检查 HTTP {resp.status_code}')
                return True  # 非 403 不算拦截
        except Exception as e:
            logger.debug(f'[BOSS API] 健康检查异常: {e}')
            return True  # 网络问题不算拦截

    # ---- 核心搜索 ----

    def search_city(self, city_name, keyword):
        """搜索指定城市+关键词，返回岗位列表"""
        city_code = BOSS_CITIES.get(city_name)
        if not city_code:
            logger.warning(f'未知城市: {city_name}')
            return 0, []

        all_jobs = []
        total_count = 0
        blocked = False

        for page in range(1, self.max_pages + 1):
            # 翻页 Referer（关键词需 URL 编码，HTTP 头仅支持 ASCII）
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
            for attempt in range(3):  # 最多 3 次重试
                try:
                    headers = self._randomize_headers(referer=referer)
                    resp = self.session.get(API_URL, params=params,
                                           headers=headers, timeout=20)
                    self.request_count += 1

                    if resp.status_code == 200:
                        data = resp.json()
                        if data.get('code') == 0:
                            zp = data.get('zpData', {})
                            jobs = zp.get('jobList', [])

                            if page == 1:
                                total_count = zp.get('resCount', 0)
                                logger.info(f'  [{city_name}] {keyword}: 共 {total_count} 条')

                            if not jobs:
                                logger.debug(f'  [{city_name}] {keyword} page={page}: 无更多数据')
                                self.backoff.success()
                                success = True
                                break

                            all_jobs.extend(jobs)
                            self.total_pages_fetched += 1
                            self.backoff.success()
                            success = True

                            if len(jobs) < 30:
                                # 最后一页不足 30 条，自然结束
                                pass
                            break
                        else:
                            code = data.get('code')
                            msg = data.get('message', '')
                            logger.warning(f'  API 异常 code={code} msg={msg} (page={page}, attempt={attempt+1})')
                            if code == 62:  # 常见的限流码
                                self.backoff.failure(is_403=True)
                            else:
                                self.backoff.failure(is_403=False)
                    elif resp.status_code == 403:
                        logger.warning(f'  403 被拦截 ({city_name}/{keyword} page={page}, attempt={attempt+1})')
                        self.backoff.failure(is_403=True)
                        blocked = True
                    elif resp.status_code == 429:
                        logger.warning(f'  429 限流 ({city_name}/{keyword} page={page}, attempt={attempt+1})')
                        self.backoff.failure(is_403=True)
                    else:
                        logger.warning(f'  HTTP {resp.status_code} (page={page}, attempt={attempt+1})')
                        self.backoff.failure(is_403=False)

                except requests.Timeout:
                    logger.warning(f'  请求超时 (page={page}, attempt={attempt+1})')
                    self.backoff.failure(is_403=False)
                except Exception as e:
                    logger.warning(f'  请求失败 ({city_name}/{keyword} p{page}, attempt={attempt+1}): {e}')
                    self.backoff.failure(is_403=False)

                if attempt < 2 and not success:
                    backoff_delay = self.backoff.failure(is_403=blocked)
                    logger.debug(f'  退避 {backoff_delay:.1f}s 后重试...')
                    time.sleep(backoff_delay)

            if not success:
                logger.warning(f'  [{city_name}] {keyword}: 翻页终止于 page={page}')
                break

            if blocked and page == 1:
                # 首页就被拦截，不应继续
                break

            # 正常翻页延时
            pg_delay = self.backoff.page_delay()
            time.sleep(pg_delay)

        return total_count, all_jobs

    # ---- 数据解析 ----

    def parse_jobs(self, jobs, city_name, keyword):
        """解析岗位数据"""
        rows = []
        for j in jobs:
            name = j.get('jobName', '')
            company = j.get('brandName', '')
            label = ','.join(j.get('jobLabels', []))
            skill = ','.join(j.get('skills', []))
            welfare = ','.join(j.get('welfareList', []))

            # 行业分类
            industry_cat, industry_sub = '', ''
            if HAS_CLASSIFIER:
                try:
                    industry_cat, industry_sub = classify_industry(
                        name=name, company=company, label=label,
                        job_type=keyword, skill=skill
                    )
                except Exception:
                    pass

            rows.append([
                name,
                j.get('areaDistrict', ''),
                company,
                j.get('brandScaleName', ''),
                j.get('salaryDesc', ''),
                j.get('jobDegree', ''),
                j.get('jobExperience', ''),
                label,
                skill,
                welfare,
                j.get('cityName', city_name),
                keyword,
                industry_cat,
                industry_sub,
                'BOSS直聘',
            ])
        return rows

    # ---- 文件保存 ----

    def save(self, rows):
        """追加保存到 CSV"""
        if not rows:
            return
        exists = os.path.isfile(self.output_file)
        with open(self.output_file, 'a' if exists else 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f)
            if not exists:
                writer.writerow(CSV_HEADERS)
            writer.writerows(rows)
        self.total += len(rows)

    # ---- 主流程 ----

    def run(self):
        """执行爬取（断点续爬感知）"""
        logger.info(f'{"="*60}')
        logger.info(f'[BOSS API] 爬虫启动: {len(self.city_list)} 城市 × {len(self.keywords)} 关键词')
        logger.info(f'[BOSS API] 输出文件: {self.output_file}, 每关键词最多 {self.max_pages} 页')
        if self.resume_enabled:
            already = len(self.progress.completed) if self.progress else 0
            if already:
                logger.info(f'[BOSS API] 断点续爬: 已有 {already} 个组合已完成，将跳过')
        logger.info(f'{"="*60}')

        self._init_session()

        city_idx = 0
        for city_name in self.city_list:
            city_idx += 1

            # 城市间延时（第一个城市不延时）
            if city_idx > 1:
                city_delay = self.backoff.city_delay()
                logger.debug(f'  城市间延时 {city_delay:.1f}s')
                time.sleep(city_delay)

            logger.info(f'--- [{city_idx}/{len(self.city_list)}] 城市: {city_name} ---')

            for keyword in self.keywords:
                # 断点续爬：跳过已完成
                if self.resume_enabled and self.progress and self.progress.is_done(city_name, keyword):
                    logger.info(f'  [跳过] {city_name}/{keyword} (已完成)')
                    continue

                # 健康检查
                if self.request_count > 0 and self.request_count % HEALTH_CHECK_INTERVAL == 0:
                    self._health_check()

                total_count, jobs = self.search_city(city_name, keyword)

                if jobs:
                    rows = self.parse_jobs(jobs, city_name, keyword)
                    self.save(rows)
                    logger.info(f'  [+] {keyword}: {len(rows)} 条 / {total_count} 总计 (累计 {self.total})')

                    # 标记完成
                    if self.resume_enabled and self.progress:
                        self.progress.mark_done(city_name, keyword)
                elif total_count == 0:
                    logger.info(f'  [-] {keyword}: 无数据')
                    # 无结果也算完成，标记避免重复
                    if self.resume_enabled and self.progress:
                        self.progress.mark_done(city_name, keyword)
                else:
                    logger.warning(f'  [!] {keyword}: 有 {total_count} 条但爬取失败')
                    self.failed_combos.append((city_name, keyword))

                # 关键词间延时
                kw_delay = self.backoff.keyword_delay()
                time.sleep(kw_delay)

        # ---- 汇总 ----
        logger.info(f'{"="*60}')
        logger.info(f'[BOSS API] 爬取完成! 总计 {self.total} 条记录 → {self.output_file}')
        logger.info(f'[BOSS API] 共获取 {self.total_pages_fetched} 页数据')

        if self.failed_combos:
            logger.warning(f'[BOSS API] 以下 {len(self.failed_combos)} 个组合爬取失败，可重试:')
            for c, kw in self.failed_combos:
                logger.warning(f'  - {c}/{kw}')

        # 行业分布统计
        if self.total > 0:
            self._print_industry_stats()

        return self.total

    def _print_industry_stats(self):
        """打印行业分布"""
        try:
            import pandas as pd
            df = pd.read_csv(self.output_file)
            if 'industry_category' in df.columns:
                dist = df['industry_category'].value_counts()
                logger.info(f'{"="*60}')
                logger.info('[BOSS API] 行业分布:')
                for cat, cnt in dist.items():
                    pct = cnt / len(df) * 100
                    bar = '█' * int(pct / 2)
                    logger.info(f'  {cat:20s} {cnt:6d} ({pct:5.1f}%) {bar}')
        except Exception:
            pass


# ============================================================
# 命令行入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(description='BOSS直聘API直连爬虫（主力方案）')
    parser.add_argument('--cities', type=int, default=10, help='城市数量 (默认: 10)')
    parser.add_argument('--city-list', type=str, nargs='*', help='指定城市名')
    parser.add_argument('--keywords', type=str, nargs='*', help='搜索关键词')
    parser.add_argument('--industry', type=str, help='指定行业')
    parser.add_argument('--all-industries', action='store_true', help='全行业模式')
    parser.add_argument('--full', action='store_true', help='全量关键词')
    parser.add_argument('--pages', type=int, default=5, help='每关键词最大页数 (默认: 5)')
    parser.add_argument('--output', type=str, default='job_data.csv', help='输出文件')
    parser.add_argument('--resume', action='store_true', default=None,
                        help='启用断点续爬（默认自动检测）')
    parser.add_argument('--no-resume', action='store_true',
                        help='禁用断点续爬，强制重新爬取')
    parser.add_argument('--cookie-file', type=str, default=None,
                        help='BOSS Cookie JSON 文件路径（用于认证）')
    args = parser.parse_args()

    # 确定关键词
    if args.keywords:
        keywords = args.keywords
    elif args.industry and args.industry in INDUSTRY_KEYWORDS:
        keywords = INDUSTRY_KEYWORDS[args.industry]
    elif args.all_industries:
        keywords = []
        for ind, kws in INDUSTRY_KEYWORDS.items():
            keywords.extend(kws[:3])
        keywords = sorted(set(keywords))
    elif args.full:
        keywords = ALL_KEYWORDS
    else:
        # 默认: 每个行业取2个关键词
        keywords = []
        for ind, kws in INDUSTRY_KEYWORDS.items():
            keywords.extend(kws[:2])
        keywords = sorted(set(keywords))

    cities = args.city_list if args.city_list else None
    resume = args.resume if args.resume is not None else not args.no_resume

    spider = BossAPISpider(keywords=keywords, cities=cities,
                           city_count=args.cities, output=args.output,
                           max_pages=args.pages, resume=resume,
                           cookie_file=args.cookie_file)
    try:
        total = spider.run()
        logger.info(f'[BOSS API] 成功! 共 {total} 条')
    except KeyboardInterrupt:
        logger.info('[BOSS API] 用户中断（进度已保存，重跑可续爬）')


if __name__ == '__main__':
    main()
