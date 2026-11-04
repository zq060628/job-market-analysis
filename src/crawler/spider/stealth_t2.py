"""
隐形模式 T2 城市采集 — 复用浏览器 + 轻量配置
=============================================
T2 新一线城市（22城）：每城 10 关键词 × 4 页 = 目标每城 ~400 去重
总目标: ~8,000-11,000 条

策略:
  - 复用浏览器会话（与 T1 v3 相同机制）
  - 更少关键词、更少页数（速度快）
  - 专注覆盖面
"""
import csv, json, os, time, random, logging
from urllib.parse import quote
import requests

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
COOKIE_FILE = os.path.join(SCRIPT_DIR, 'boss_cookies.json')
OUTPUT = os.path.join(SCRIPT_DIR, 't2_jobs.csv')
PROGRESS_FILE = os.path.join(SCRIPT_DIR, 't2_progress.json')

T2_CITIES = [
    ('杭州', '101210100'), ('苏州', '101190400'), ('成都', '101270100'),
    ('武汉', '101200100'), ('南京', '101190100'), ('重庆', '101040100'),
    ('天津', '101030100'), ('西安', '101110100'), ('长沙', '101250100'),
    ('青岛', '101120200'), ('郑州', '101180100'), ('东莞', '101281600'),
    ('宁波', '101210400'), ('合肥', '101220100'), ('佛山', '101280800'),
    ('无锡', '101190200'), ('厦门', '101230200'), ('福州', '101230100'),
    ('沈阳', '101070100'), ('济南', '101120100'), ('昆明', '101290100'),
    ('大连', '101070200'),
]

# 10 keywords for faster coverage
KEYWORDS = [
    'Java开发', '前端开发', 'Python开发', '数据分析',
    '测试工程师', '销售', '会计', '新媒体运营',
    '电气工程师', '机械工程师',
]

CSV_HEADERS = [
    'job_name','job_place','job_company','job_scale','job_salary',
    'job_education','job_experience','job_label','job_skill','job_welfare',
    'city','type','industry_category','industry_sub','data_source'
]

MAX_PAGES = 4  # Fewer pages for T2 (target ~120 per keyword)
MAX_RETRIES = 3
MIN_COOKIES = 8
COOKIE_REFRESH_EVERY = 4  # Refresh every 4 keywords

DELAY_PAGE = (5.0, 9.0)
DELAY_KEYWORD = (5.0, 12.0)
DELAY_CITY = (15.0, 30.0)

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
    if not rows: return
    exists = os.path.isfile(OUTPUT)
    with open(OUTPUT, 'a' if exists else 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        if not exists: w.writerow(CSV_HEADERS)
        w.writerows(rows)
    total += len(rows)

class BrowserCookieManager:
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
        if callable(raw): raw = raw()
        cookies = {}
        if isinstance(raw, dict):
            cookies = raw
        elif isinstance(raw, list):
            for c in raw:
                name = c.get('name','') if isinstance(c,dict) else getattr(c,'name','')
                value = c.get('value','') if isinstance(c,dict) else getattr(c,'value','')
                if name: cookies[name] = value
        return cookies

    def refresh(self):
        if self.page is None: self._start_browser()
        self.page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
        time.sleep(8)
        current_url = self.page.url
        if 'verify' in current_url.lower() or '403' in current_url.lower():
            logger.info('  [Browser] Security check, waiting 20s...')
            time.sleep(20)
            self.page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
            time.sleep(6)
        cookies = self._extract_cookies()
        retries = 0
        while len(cookies) < MIN_COOKIES and retries < 3:
            logger.info(f'  [Browser] Only {len(cookies)} cookies, retrying...')
            time.sleep(10)
            self.page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
            time.sleep(8)
            cookies = self._extract_cookies()
            retries += 1
        if cookies:
            with open(COOKIE_FILE, 'w') as f:
                json.dump(cookies, f, ensure_ascii=False, indent=2)
            logger.info(f'  [Browser] {len(cookies)} cookies')
        return cookies

    def close(self):
        if self.page:
            try: self.page.quit()
            except: pass
            self.page = None

def create_session(cookies_dict):
    session = requests.Session()
    for name, value in cookies_dict.items():
        if value and isinstance(value, str):
            session.cookies.set(name, value, domain='.zhipin.com')
    return session

def warmup_request(session):
    try:
        resp = session.get(
            'https://www.zhipin.com/wapi/zpgeek/search/joblist.json',
            params={'scene':'1','query':'Java','city':'101010100','page':'1','pageSize':'1'},
            headers={'User-Agent':UA,'Accept':'application/json',
                     'Referer':'https://www.zhipin.com/web/geek/job?city=101010100&query=Java',
                     'Origin':'https://www.zhipin.com'},
            timeout=15
        )
        return resp.status_code == 200 and resp.json().get('code') == 0
    except: return False

def search_keyword(session, city_name, city_code, keyword, max_pages):
    all_jobs, total_count = [], 0
    for page in range(1, max_pages + 1):
        safe_kw = quote(keyword)
        referer = f'https://www.zhipin.com/web/geek/job?city={city_code}&query={safe_kw}'
        if page > 1: referer += f'&page={page}'
        params = {'scene':'1','query':keyword,'city':city_code,'page':str(page),'pageSize':'30'}
        headers = {
            'User-Agent':UA,'Accept':'application/json, text/plain, */*',
            'Accept-Language':'zh-CN,zh;q=0.9,en;q=0.8','Accept-Encoding':'gzip, deflate, br',
            'Referer':referer,'Origin':'https://www.zhipin.com',
            'Sec-Fetch-Dest':'empty','Sec-Fetch-Mode':'cors','Sec-Fetch-Site':'same-origin',
        }
        for _ in range(2):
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
                        if page == 1: total_count = zp.get('resCount', 0)
                        if not jobs: return total_count, all_jobs
                        all_jobs.extend(jobs)
                        if len(jobs) < 30: return total_count, all_jobs
                        break
                    elif code in (31,32,35): return -1, all_jobs
                    else: time.sleep(random.uniform(2,4))
                elif resp.status_code == 403: return -1, all_jobs
                else: time.sleep(random.uniform(1,3))
            except Exception as e:
                time.sleep(random.uniform(3,5))
        time.sleep(random.uniform(*DELAY_PAGE))
    return total_count, all_jobs

def parse_jobs(jobs, city_name, keyword):
    rows = []
    for j in jobs:
        rows.append([
            j.get('jobName',''), j.get('areaDistrict',''), j.get('brandName',''),
            j.get('brandScaleName',''), j.get('salaryDesc',''),
            j.get('jobDegree',''), j.get('jobExperience',''),
            ','.join(j.get('jobLabels',[])), ','.join(j.get('skills',[])),
            ','.join(j.get('welfareList',[])), j.get('cityName',city_name),
            keyword, '', '', 'BOSS直聘'
        ])
    return rows

logger.info('='*60)
logger.info(f'T2 Stealth: {len(T2_CITIES)} cities x {len(KEYWORDS)} keywords x {MAX_PAGES} pages')
logger.info(f'Target: ~400 unique per city, ~8,800 total')
logger.info('='*60)

browser_mgr = BrowserCookieManager()

try:
    for city_name, city_code in T2_CITIES:
        ck = f'{city_name}_done'
        if progress.get(ck):
            logger.info(f'[{city_name}] SKIP')
            continue

        logger.info(f'\n{"="*40}\n  CITY: {city_name}\n{"="*40}')
        city_jobs, kw_counter = 0, 0

        for ki, keyword in enumerate(KEYWORDS):
            pk = f'{city_name}|{keyword}'
            if progress.get(pk) and progress[pk] > 0: continue

            if kw_counter % COOKIE_REFRESH_EVERY == 0:
                cookies = browser_mgr.refresh()
            else:
                with open(COOKIE_FILE, 'r') as f: cookies = json.load(f)

            if not cookies: break
            session = create_session(cookies)

            if warmup_request(session):
                pass
            else:
                cookies = browser_mgr.refresh()
                if cookies:
                    session = create_session(cookies)
                    warmup_request(session)
                time.sleep(3)

            kw_success = False
            for retry in range(MAX_RETRIES):
                total_count, jobs = search_keyword(session, city_name, city_code, keyword, MAX_PAGES)
                if total_count == -1:
                    logger.info(f'  [{keyword}] Blocked (retry {retry+1}/{MAX_RETRIES})')
                    cookies = browser_mgr.refresh()
                    if cookies:
                        session = create_session(cookies)
                        warmup_request(session)
                    time.sleep(random.uniform(5,10))
                elif jobs:
                    rows = parse_jobs(jobs, city_name, keyword)
                    save_csv(rows)
                    city_jobs += len(jobs)
                    kw_success = True
                    progress[pk] = len(jobs)
                    save_progress()
                    logger.info(f'  [{keyword}] OK: {len(jobs)} jobs | city={city_jobs} | total={total}')
                    break
                elif total_count == 0:
                    progress[pk] = 0; save_progress()
                    logger.info(f'  [{keyword}] No results')
                    kw_success = True; break

            if not kw_success:
                progress[pk] = -1; save_progress()

            kw_counter += 1
            if ki < len(KEYWORDS) - 1:
                time.sleep(random.uniform(*DELAY_KEYWORD))

        progress[ck] = city_jobs; save_progress()
        logger.info(f'=== {city_name} DONE: {city_jobs} jobs | TOTAL: {total} ===')

        city_names = [c[0] for c in T2_CITIES]
        if city_name != city_names[-1]:
            time.sleep(random.uniform(*DELAY_CITY))

except KeyboardInterrupt:
    logger.info('Interrupted')
finally:
    browser_mgr.close()

logger.info(f'\nT2 COMPLETE: {total} jobs in {OUTPUT}')
