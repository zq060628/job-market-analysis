"""
隐形模式 T1 城市采集 — 极保守延时，避免触发反爬
运行: python stealth_t1.py
"""
import csv, json, os, time, random, logging
from urllib.parse import quote
import requests

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
COOKIE_FILE = os.path.join(SCRIPT_DIR, 'boss_cookies.json')

with open(COOKIE_FILE, 'r') as f:
    cookies = json.load(f)

session = requests.Session()
for name, value in cookies.items():
    if value and isinstance(value, str):
        session.cookies.set(name, value, domain='.zhipin.com')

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

OUTPUT = os.path.join(SCRIPT_DIR, 't1_jobs.csv')
PROGRESS_FILE = os.path.join(SCRIPT_DIR, 't1_stealth_progress.json')
MAX_PAGES = 8

# Stealth delays (seconds)
DELAY_PAGE = (6.0, 10.0)
DELAY_KEYWORD = (10.0, 18.0)
DELAY_CITY = (30.0, 50.0)

progress = {}
if os.path.isfile(PROGRESS_FILE):
    with open(PROGRESS_FILE, 'r') as f:
        progress = json.load(f)

total = 0
api_calls = 0
blocks = 0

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

def refresh_cookies():
    """使用浏览器刷新 Cookie"""
    try:
        from DrissionPage import ChromiumPage, ChromiumOptions
        co = ChromiumOptions()
        co.set_browser_path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
        co.set_argument('--disable-blink-features=AutomationControlled')
        co.set_argument('--no-sandbox')
        co.auto_port()

        logger.info('Refreshing cookies via browser...')
        page = ChromiumPage(addr_or_opts=co)
        page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
        time.sleep(12)

        current_url = page.url
        if 'verify' in current_url.lower() or '403' in current_url.lower():
            logger.info('Security check needed, waiting...')
            time.sleep(30)
            page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
            time.sleep(8)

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
            logger.info(f'Updated {len(new_cookies)} cookies')

            # Update session cookies
            global session
            for name, value in new_cookies.items():
                if value and isinstance(value, str):
                    session.cookies.set(name, value, domain='.zhipin.com')
            return True
    except Exception as e:
        logger.error(f'Cookie refresh failed: {e}')
    return False

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

logger.info('=' * 60)
logger.info(f'T1 Stealth Collection: {len(T1_CITIES)} cities x {len(KEYWORDS)} keywords x {MAX_PAGES} pages')
logger.info(f'Delays: page={DELAY_PAGE}s, keyword={DELAY_KEYWORD}s, city={DELAY_CITY}s')
logger.info(f'Output: {OUTPUT}')
logger.info('=' * 60)

try:
    for city_name, city_code in T1_CITIES:
        ck = f'{city_name}_done'
        if progress.get(ck):
            logger.info(f'[{city_name}] Already completed, skipping')
            continue

        logger.info(f'=== [{city_name}] ===')
        city_jobs = 0

        for ki, keyword in enumerate(KEYWORDS):
            pk = f'{city_name}|{keyword}'
            if progress.get(pk):
                continue

            keyword_jobs = 0

            for page in range(1, MAX_PAGES + 1):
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
                                total_count = zp.get('resCount', 0) if page == 1 else 0

                                if jobs:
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
                                    save_csv(rows)
                                    keyword_jobs += len(jobs)
                                    success = True

                                    if page == 1:
                                        logger.info(f'  {keyword}: total={total_count}, p1={len(jobs)} | acc={total}')
                                    else:
                                        logger.info(f'  p{page}: +{len(jobs)} | kw={keyword_jobs} | acc={total}')
                                    break
                                else:
                                    success = True
                                    break
                            elif code in (31, 32, 35, 62):
                                blocks += 1
                                logger.warning(f'  BLOCK code={code} p{page} (total blocks={blocks})')
                                if blocks >= 5:
                                    logger.info('  Refreshing cookies due to blocks...')
                                    refresh_cookies()
                                    blocks = 0
                                time.sleep(random.uniform(20, 40))
                            else:
                                logger.debug(f'  API code={code} p{page}')
                                time.sleep(random.uniform(3, 6))
                        elif resp.status_code == 403:
                            blocks += 1
                            logger.warning(f'  403 p{page}')
                            time.sleep(random.uniform(20, 40))
                        else:
                            time.sleep(random.uniform(3, 5))
                    except Exception as e:
                        logger.debug(f'  Error p{page}: {e}')
                        time.sleep(random.uniform(5, 8))

                if not success:
                    break

                # Stealth page delay
                pg_delay = random.uniform(*DELAY_PAGE)
                time.sleep(pg_delay)

            # Mark keyword done
            progress[pk] = keyword_jobs
            city_jobs += keyword_jobs
            save_progress()

            # Stealth keyword delay
            if ki < len(KEYWORDS) - 1:
                kw_delay = random.uniform(*DELAY_KEYWORD)
                logger.debug(f'  Keyword delay {kw_delay:.0f}s')
                time.sleep(kw_delay)

        # Mark city done
        progress[ck] = city_jobs
        save_progress()
        logger.info(f'{city_name} DONE: {city_jobs} jobs | TOTAL: {total}')

        # Stealth city delay (between cities)
        city_list = list(T1_CITIES)
        if city_name != city_list[-1][0]:
            city_delay = random.uniform(*DELAY_CITY)
            logger.info(f'City delay {city_delay:.0f}s...')
            time.sleep(city_delay)

except KeyboardInterrupt:
    logger.info('Interrupted - progress saved')

logger.info(f'{"="*60}')
logger.info(f'COMPLETE: {total} jobs in {OUTPUT}')
logger.info(f'API calls: {api_calls}, Blocks: {blocks}')
logger.info(f'{"="*60}')
