"""
隐形模式 T1 采集 v3 — 复用浏览器 + 预热机制
=============================================
优化:
  1. 浏览器保持打开，定期刷新 Cookie（不每次重开）
  2. Cookie 刷新后先做一次预热请求吸收 block
  3. 最少 3 次重试
  4. 智能判断 cookie 质量（至少 8 个才使用）
"""
import csv, json, os, time, random, logging
from urllib.parse import quote
import requests

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
COOKIE_FILE = os.path.join(SCRIPT_DIR, 'cookies', 'boss_cookies.json')
OUTPUT = os.path.join(SCRIPT_DIR, 'data', 'csv', 't1_jobs.csv')
PROGRESS_FILE = os.path.join(SCRIPT_DIR, 'data', 'progress', 't1_v3_progress.json')

T1_CITIES = [
    ('北京', '101010100'), ('上海', '101020100'),
    ('深圳', '101280600'), ('广州', '101280100'),
]

KEYWORDS = [
    'Java开发', '前端开发', 'Python开发', '数据分析', '产品经理',
    '测试工程师', '算法工程师',
    '销售', '会计', '人力资源',
    '新媒体运营', '电商运营',
    '电气工程师', '机械工程师',
    '金融分析师',
]

CSV_HEADERS = [
    'job_name','job_place','job_company','job_scale','job_salary',
    'job_education','job_experience','job_label','job_skill','job_welfare',
    'city','type','industry_category','industry_sub','data_source'
]

MAX_PAGES = 8
MAX_RETRIES = 3
MIN_COOKIES = 8

DELAY_PAGE = (5.0, 9.0)
DELAY_KEYWORD = (8.0, 15.0)
DELAY_CITY = (30.0, 60.0)
COOKIE_REFRESH_EVERY = 3  # Refresh cookies every N keywords

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

progress = {}
if os.path.isfile(PROGRESS_FILE):
    with open(PROGRESS_FILE, 'r') as f:
        progress = json.load(f)

total = 0

def save_progress():
    with open(PROGRESS_FILE, 'w') as f:
        json.dump(progress, f, ensure_ascii=False, indent=2)

def save_csv(rows):
    global total
    if not rows:
        return
    exists = os.path.isfile(OUTPUT)
    with open(OUTPUT, 'a' if exists else 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        if not exists:
            w.writerow(CSV_HEADERS)
        w.writerows(rows)
    total += len(rows)

class BrowserCookieManager:
    """管理浏览器会话，复用浏览器窗口"""

    def __init__(self):
        self.page = None

    def _start_browser(self):
        from DrissionPage import ChromiumPage, ChromiumOptions
        co = ChromiumOptions()
        co.set_browser_path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
        co.set_argument('--disable-blink-features=AutomationControlled')
        co.set_argument('--no-sandbox')
        co.auto_port()
        self.page = ChromiumPage(addr_or_opts=co)
        logger.info('  [Browser] Started')

    def _extract_cookies(self):
        raw = self.page.cookies
        if callable(raw):
            raw = raw()
        cookies = {}
        if isinstance(raw, dict):
            cookies = raw
        elif isinstance(raw, list):
            for c in raw:
                name = c.get('name', '') if isinstance(c, dict) else getattr(c, 'name', '')
                value = c.get('value', '') if isinstance(c, dict) else getattr(c, 'value', '')
                if name:
                    cookies[name] = value
        return cookies

    def refresh(self):
        """Navigate to BOSS, pass security check, get cookies"""
        if self.page is None:
            self._start_browser()

        # Navigate to search page
        self.page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
        time.sleep(8)

        current_url = self.page.url
        if 'verify' in current_url.lower() or '403' in current_url.lower():
            logger.info('  [Browser] Security check, waiting 20s...')
            time.sleep(20)
            self.page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
            time.sleep(6)

        cookies = self._extract_cookies()

        # Quality check: need at least MIN_COOKIES cookies
        retries = 0
        while len(cookies) < MIN_COOKIES and retries < 3:
            logger.info(f'  [Browser] Only {len(cookies)} cookies (<{MIN_COOKIES}), refreshing...')
            time.sleep(10)
            self.page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
            time.sleep(8)
            cookies = self._extract_cookies()
            retries += 1

        if cookies:
            with open(COOKIE_FILE, 'w') as f:
                json.dump(cookies, f, ensure_ascii=False, indent=2)
            logger.info(f'  [Browser] {len(cookies)} cookies saved')
        return cookies

    def close(self):
        if self.page:
            try:
                self.page.quit()
            except:
                pass
            self.page = None


def create_session(cookies_dict):
    session = requests.Session()
    for name, value in cookies_dict.items():
        if value and isinstance(value, str):
            session.cookies.set(name, value, domain='.zhipin.com')
    return session

def warmup_request(session):
    """Make a warmup API call to absorb any immediate blocks"""
    try:
        headers = {
            'User-Agent': UA,
            'Accept': 'application/json',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Referer': 'https://www.zhipin.com/web/geek/job?city=101010100&query=Java',
            'Origin': 'https://www.zhipin.com',
        }
        resp = session.get(
            'https://www.zhipin.com/wapi/zpgeek/search/joblist.json',
            params={'scene': '1', 'query': 'Java', 'city': '101010100', 'page': '1', 'pageSize': '1'},
            headers=headers, timeout=15
        )
        if resp.status_code == 200:
            data = resp.json()
            if data.get('code') == 0:
                return True
        return False
    except:
        return False

def search_keyword(session, city_name, city_code, keyword, max_pages):
    all_jobs = []
    total_count = 0

    for page in range(1, max_pages + 1):
        safe_kw = quote(keyword)
        referer = f'https://www.zhipin.com/web/geek/job?city={city_code}&query={safe_kw}'
        if page > 1:
            referer += f'&page={page}'

        params = {
            'scene': '1', 'query': keyword, 'city': city_code,
            'page': str(page), 'pageSize': '30'
        }
        headers = {
            'User-Agent': UA,
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Referer': referer,
            'Origin': 'https://www.zhipin.com',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'same-origin',
        }

        for attempt in range(2):
            try:
                resp = session.get(
                    'https://www.zhipin.com/wapi/zpgeek/search/joblist.json',
                    params=params, headers=headers, timeout=20
                )

                if resp.status_code == 200:
                    data = resp.json()
                    code = data.get('code')
                    if code == 0:
                        zp = data.get('zpData', {})
                        jobs = zp.get('jobList', [])
                        if page == 1:
                            total_count = zp.get('resCount', 0)

                        if not jobs:
                            return total_count, all_jobs

                        all_jobs.extend(jobs)

                        if len(jobs) < 30:
                            return total_count, all_jobs

                        break  # success, exit retry loop
                    elif code in (31, 32, 35):
                        return -1, all_jobs  # signal: need refresh
                    else:
                        time.sleep(random.uniform(2, 4))
                elif resp.status_code == 403:
                    return -1, all_jobs
                else:
                    time.sleep(random.uniform(1, 3))
            except Exception as e:
                logger.debug(f'  [API] Error: {e}')
                time.sleep(random.uniform(3, 5))

        # Page delay
        time.sleep(random.uniform(*DELAY_PAGE))

    return total_count, all_jobs

def parse_jobs(jobs, city_name, keyword):
    rows = []
    for j in jobs:
        rows.append([
            j.get('jobName',''), j.get('areaDistrict',''),
            j.get('brandName',''), j.get('brandScaleName',''),
            j.get('salaryDesc',''), j.get('jobDegree',''),
            j.get('jobExperience',''),
            ','.join(j.get('jobLabels',[])),
            ','.join(j.get('skills',[])),
            ','.join(j.get('welfareList',[])),
            j.get('cityName',city_name),
            keyword, '', '', 'BOSS直聘'
        ])
    return rows

# ============================================================
logger.info('=' * 60)
logger.info(f'T1 Stealth v3: {len(T1_CITIES)} cities x {len(KEYWORDS)} keywords x {MAX_PAGES} pages')
logger.info(f'Optimizations: shared browser, warmup requests, {MAX_RETRIES} retries')
logger.info('=' * 60)

browser_mgr = BrowserCookieManager()

try:
    for city_name, city_code in T1_CITIES:
        ck = f'{city_name}_done'
        if progress.get(ck):
            logger.info(f'[{city_name}] SKIP - already done')
            continue

        logger.info(f'\n{"="*40}\n  CITY: {city_name}\n{"="*40}')
        city_jobs = 0
        kw_counter = 0

        for ki, keyword in enumerate(KEYWORDS):
            pk = f'{city_name}|{keyword}'
            if progress.get(pk) and progress[pk] > 0:
                logger.info(f'  [{keyword}] SKIP - done ({progress[pk]} jobs)')
                continue

            # Refresh cookies periodically (not every keyword)
            if kw_counter % COOKIE_REFRESH_EVERY == 0:
                cookies = browser_mgr.refresh()
            else:
                # Reuse existing cookies
                with open(COOKIE_FILE, 'r') as f:
                    cookies = json.load(f)

            if not cookies:
                logger.error('No cookies!')
                break

            session = create_session(cookies)

            # Warmup: make a tiny request first to absorb blocks
            if warmup_request(session):
                logger.debug(f'  [Warmup] OK')
            else:
                logger.debug(f'  [Warmup] Failed, refreshing...')
                cookies = browser_mgr.refresh()
                session = create_session(cookies) if cookies else session
                time.sleep(3)

            logger.info(f'  [{keyword}]...')
            kw_success = False
            for retry in range(MAX_RETRIES):
                total_count, jobs = search_keyword(session, city_name, city_code, keyword, MAX_PAGES)

                if total_count == -1:
                    # Blocked - refresh cookies
                    logger.info(f'  [{keyword}] Blocked (retry {retry+1}/{MAX_RETRIES}), refreshing...')
                    cookies = browser_mgr.refresh()
                    if cookies:
                        session = create_session(cookies)
                        # Warmup again
                        warmup_request(session)
                    time.sleep(random.uniform(5, 10))
                elif jobs:
                    rows = parse_jobs(jobs, city_name, keyword)
                    save_csv(rows)
                    city_jobs += len(jobs)
                    kw_success = True
                    progress[pk] = len(jobs)
                    save_progress()
                    logger.info(f'  [{keyword}] OK: {len(jobs)} jobs (total reported={total_count}) | acc={total}')
                    break
                elif total_count == 0:
                    progress[pk] = 0
                    save_progress()
                    logger.info(f'  [{keyword}] No results')
                    kw_success = True
                    break

            if not kw_success:
                logger.warning(f'  [{keyword}] FAILED after {MAX_RETRIES} retries')
                progress[pk] = -1
                save_progress()

            kw_counter += 1

            # Keyword delay
            if ki < len(KEYWORDS) - 1:
                kw_delay = random.uniform(*DELAY_KEYWORD)
                logger.debug(f'  Delay {kw_delay:.0f}s')
                time.sleep(kw_delay)

        progress[ck] = city_jobs
        save_progress()
        logger.info(f'\n=== {city_name} DONE: {city_jobs} jobs | TOTAL: {total} ===')

        # City delay
        city_names = [c[0] for c in T1_CITIES]
        if city_name != city_names[-1]:
            city_delay = random.uniform(*DELAY_CITY)
            logger.info(f'City delay {city_delay:.0f}s...')
            time.sleep(city_delay)

except KeyboardInterrupt:
    logger.info('Interrupted')

finally:
    browser_mgr.close()

logger.info(f'\n{"="*60}')
logger.info(f'T1 COMPLETE: {total} jobs in {OUTPUT}')
logger.info(f'{"="*60}')
