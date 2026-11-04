"""
隐形模式 T1 采集 v2 — 每关键词刷新Cookie + 极保守延时
=====================================================
策略: 每个关键词采集完成后，用浏览器刷新Cookie，确保每次都是新鲜会话
运行: python stealth_t1_v2.py
"""
import csv, json, os, time, random, logging
from urllib.parse import quote
import requests

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
COOKIE_FILE = os.path.join(SCRIPT_DIR, 'boss_cookies.json')
OUTPUT = os.path.join(SCRIPT_DIR, 't1_jobs.csv')
PROGRESS_FILE = os.path.join(SCRIPT_DIR, 't1_v2_progress.json')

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
PAGES_BEFORE_REFRESH = 4  # Refresh cookies every N pages within a keyword

# Delays (seconds) - very conservative
DELAY_PAGE = (7.0, 12.0)          # between pages
DELAY_KEYWORD = (25.0, 45.0)      # between keywords (after cookie refresh)
DELAY_CITY = (60.0, 90.0)         # between cities

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

# Load / init
progress = {}
if os.path.isfile(PROGRESS_FILE):
    with open(PROGRESS_FILE, 'r') as f:
        progress = json.load(f)

total = 0
api_calls = 0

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

def refresh_cookies_via_browser():
    """Open Chrome browser, visit BOSS, get fresh cookies"""
    try:
        from DrissionPage import ChromiumPage, ChromiumOptions
        co = ChromiumOptions()
        co.set_browser_path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
        co.set_argument('--disable-blink-features=AutomationControlled')
        co.set_argument('--no-sandbox')
        co.auto_port()

        logger.info('  [Browser] Opening Chrome for cookie refresh...')
        page = ChromiumPage(addr_or_opts=co)

        # Visit BOSS search page
        page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
        time.sleep(10)

        current_url = page.url
        if 'verify' in current_url.lower() or '403' in current_url.lower():
            logger.info('  [Browser] Security check page, waiting...')
            time.sleep(25)
            page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
            time.sleep(8)

        # Extract cookies
        raw = page.cookies
        if callable(raw):
            raw = raw()

        new_cookies = {}
        if isinstance(raw, dict):
            new_cookies = raw
        elif isinstance(raw, list):
            for c in raw:
                name = c.get('name', '') if isinstance(c, dict) else getattr(c, 'name', '')
                value = c.get('value', '') if isinstance(c, dict) else getattr(c, 'value', '')
                if name:
                    new_cookies[name] = value

        page.quit()

        if new_cookies:
            with open(COOKIE_FILE, 'w') as f:
                json.dump(new_cookies, f, ensure_ascii=False, indent=2)
            logger.info(f'  [Browser] Got {len(new_cookies)} fresh cookies')
            return new_cookies
    except Exception as e:
        logger.error(f'  [Browser] Error: {e}')
    return None

def create_session(cookies_dict):
    """Create requests session with given cookies"""
    session = requests.Session()
    for name, value in cookies_dict.items():
        if value and isinstance(value, str):
            session.cookies.set(name, value, domain='.zhipin.com')
    return session

def search_keyword(session, city_name, city_code, keyword, max_pages):
    """Search one keyword in one city, return jobs list"""
    global api_calls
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

        success = False
        for attempt in range(2):
            try:
                resp = session.get(
                    'https://www.zhipin.com/wapi/zpgeek/search/joblist.json',
                    params=params, headers=headers, timeout=20
                )
                api_calls += 1

                if resp.status_code == 200:
                    data = resp.json()
                    code = data.get('code')
                    if code == 0:
                        zp = data.get('zpData', {})
                        jobs = zp.get('jobList', [])
                        if page == 1:
                            total_count = zp.get('resCount', 0)

                        if not jobs:
                            return total_count, all_jobs  # no more data

                        all_jobs.extend(jobs)

                        if len(jobs) < 30:
                            return total_count, all_jobs  # last page

                        success = True
                        break
                    elif code in (31, 32, 35):
                        # Session blocked - signal caller to refresh
                        logger.warning(f'  [API] Blocked code={code} p{page} - need cookie refresh')
                        return -1, all_jobs  # -1 = need refresh
                    else:
                        logger.debug(f'  [API] code={code} p{page}')
                        time.sleep(random.uniform(3, 5))
                elif resp.status_code == 403:
                    logger.warning(f'  [API] 403 p{page} - need refresh')
                    return -1, all_jobs
                else:
                    time.sleep(random.uniform(2, 4))
            except Exception as e:
                logger.debug(f'  [API] Error: {e}')
                time.sleep(random.uniform(5, 8))

        if not success:
            break

        # Page delay
        pg_delay = random.uniform(*DELAY_PAGE)
        time.sleep(pg_delay)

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
# Main
# ============================================================
logger.info('=' * 60)
logger.info(f'T1 Stealth v2: {len(T1_CITIES)} cities x {len(KEYWORDS)} keywords x {MAX_PAGES} pages')
logger.info(f'Strategy: Refresh cookies EVERY keyword')
logger.info(f'Output: {OUTPUT}')
logger.info('=' * 60)

# Initial cookie refresh
logger.info('Initial cookie refresh...')
cookies = refresh_cookies_via_browser()
if not cookies:
    logger.error('Failed to get initial cookies!')
    exit(1)
session = create_session(cookies)

try:
    for city_name, city_code in T1_CITIES:
        ck = f'{city_name}_done'
        if progress.get(ck):
            logger.info(f'[{city_name}] SKIP - already completed')
            continue

        logger.info(f'\n{"="*40}\n  CITY: {city_name}\n{"="*40}')
        city_jobs = 0

        for ki, keyword in enumerate(KEYWORDS):
            pk = f'{city_name}|{keyword}'
            if progress.get(pk) and progress[pk] > 0:
                logger.info(f'  [{keyword}] SKIP - already done ({progress[pk]} jobs)')
                continue

            # FRESH COOKIES for each keyword
            cookies = refresh_cookies_via_browser()
            if not cookies:
                logger.warning('Cookie refresh failed, waiting 60s...')
                time.sleep(60)
                cookies = refresh_cookies_via_browser()
                if not cookies:
                    logger.error('Cannot get cookies, aborting')
                    break
            session = create_session(cookies)

            logger.info(f'  [{keyword}] Searching...')
            total_count, jobs = search_keyword(session, city_name, city_code, keyword, MAX_PAGES)

            if total_count == -1:
                # Need refresh and retry
                logger.info(f'  [{keyword}] Blocked, refreshing and retrying...')
                cookies = refresh_cookies_via_browser()
                session = create_session(cookies) if cookies else session
                time.sleep(random.uniform(10, 20))
                total_count, jobs = search_keyword(session, city_name, city_code, keyword, MAX_PAGES)

            if jobs:
                rows = parse_jobs(jobs, city_name, keyword)
                save_csv(rows)
                city_jobs += len(jobs)
                progress[pk] = len(jobs)
                save_progress()
                logger.info(f'  [{keyword}] DONE: {len(jobs)} jobs (total={total_count}) | acc={total}')
            elif total_count == 0:
                progress[pk] = 0
                save_progress()
                logger.info(f'  [{keyword}] No results in {city_name}')
            else:
                logger.warning(f'  [{keyword}] FAILED after retry')

            # Keyword delay (wait before next browser open)
            if ki < len(KEYWORDS) - 1:
                kw_delay = random.uniform(*DELAY_KEYWORD)
                logger.info(f'  Waiting {kw_delay:.0f}s before next keyword...')
                time.sleep(kw_delay)

        progress[ck] = city_jobs
        save_progress()
        logger.info(f'\n=== {city_name} DONE: {city_jobs} jobs | TOTAL: {total} ===')

        # City delay
        city_list = [c[0] for c in T1_CITIES]
        if city_name != city_list[-1]:
            city_delay = random.uniform(*DELAY_CITY)
            logger.info(f'City delay {city_delay:.0f}s...')
            time.sleep(city_delay)

except KeyboardInterrupt:
    logger.info('Interrupted - progress saved')

logger.info(f'\n{"="*60}')
logger.info(f'T1 COMPLETE: {total} jobs in {OUTPUT}')
logger.info(f'API calls: {api_calls}')
logger.info(f'{"="*60}')
