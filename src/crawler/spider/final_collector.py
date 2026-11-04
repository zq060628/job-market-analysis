"""
最终版 BOSS 采集器 — 使用用户 Chrome 配置文件
===============================================
关键突破：使用用户现有的 Chrome 配置文件，共享已验证的浏览器会话。
不需要反复开关浏览器，不需要手动过安全验证。

用法:
  python final_collector.py --tier t1 --pages 5
  python final_collector.py --tier t2 --pages 4
  python final_collector.py --tier all --pages 5
"""
import csv, json, os, time, random, logging, argparse
from urllib.parse import quote
import requests

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
COOKIE_FILE = os.path.join(SCRIPT_DIR, 'cookies', 'boss_cookies.json')

# Chrome user profile path
CHROME_USER_DATA = os.path.expandvars(r'%LOCALAPPDATA%\Google\Chrome\User Data')

T1_CITIES = [('北京','101010100'),('上海','101020100'),('深圳','101280600'),('广州','101280100')]
T2_CITIES = [
    ('杭州','101210100'),('苏州','101190400'),('成都','101270100'),('武汉','101200100'),
    ('南京','101190100'),('重庆','101040100'),('天津','101030100'),('西安','101110100'),
    ('长沙','101250100'),('青岛','101120200'),('郑州','101180100'),('东莞','101281600'),
    ('宁波','101210400'),('合肥','101220100'),('佛山','101280800'),('无锡','101190200'),
    ('厦门','101230200'),('福州','101230100'),('沈阳','101070100'),('济南','101120100'),
    ('昆明','101290100'),('大连','101070200'),
]

T1_KW = [
    'Java开发','前端开发','Python开发','数据分析','产品经理',
    '测试工程师','算法工程师','销售','会计','人力资源',
    '新媒体运营','电商运营','电气工程师','机械工程师','金融分析师',
]
T2_KW = [
    'Java开发','前端开发','Python开发','数据分析','测试工程师',
    '销售','会计','新媒体运营','电气工程师','机械工程师',
]

CSV_HEADERS = ['job_name','job_place','job_company','job_scale','job_salary',
    'job_education','job_experience','job_label','job_skill','job_welfare',
    'city','type','industry_category','industry_sub','data_source']

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
BASE_URL = 'https://www.zhipin.com'
API_URL = 'https://www.zhipin.com/wapi/zpgeek/search/joblist.json'

# Conservative delays
DELAY_PAGE = (5, 8)
DELAY_KEYWORD = (4, 8)
DELAY_CITY = (10, 20)
COOKIE_REFRESH_EVERY = 3  # Refresh cookies every N keywords


def refresh_cookies_from_profile():
    """Open Chrome with user profile to get fresh cookies. Keeps browser open briefly."""
    try:
        from DrissionPage import ChromiumPage, ChromiumOptions

        co = ChromiumOptions()
        co.set_browser_path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
        co.set_argument(f'--user-data-dir={CHROME_USER_DATA}')
        co.set_argument('--profile-directory=Default')
        co.set_argument('--disable-blink-features=AutomationControlled')
        co.set_argument('--no-sandbox')
        co.auto_port()

        page = ChromiumPage(addr_or_opts=co)

        # Navigate to BOSS search
        page.get(f'{BASE_URL}/web/geek/job?city=101010100&query=Java')
        time.sleep(6)

        url = page.url
        if '403' in url:
            logger.warning('Still 403 even with user profile!')
            page.quit()
            return None

        # Extract cookies
        raw = page.cookies
        if callable(raw): raw = raw()
        cookies = {}
        if isinstance(raw, list):
            for c in raw:
                name = c.get('name','') if isinstance(c,dict) else getattr(c,'name','')
                value = c.get('value','') if isinstance(c,dict) else getattr(c,'value','')
                if name: cookies[name] = value
        elif isinstance(raw, dict):
            cookies = raw

        # Wait for more cookies to load
        if len(cookies) < 6:
            time.sleep(4)
            raw = page.cookies
            if callable(raw): raw = raw()
            cookies = {}
            if isinstance(raw, list):
                for c in raw:
                    name = c.get('name','') if isinstance(c,dict) else getattr(c,'name','')
                    value = c.get('value','') if isinstance(c,dict) else getattr(c,'value','')
                    if name: cookies[name] = value

        page.quit()

        if cookies:
            with open(COOKIE_FILE, 'w') as f:
                json.dump(cookies, f, ensure_ascii=False, indent=2)
            logger.info(f'  [Cookies] {len(cookies)} from user profile')
            return cookies
    except Exception as e:
        logger.error(f'  [Cookies] Error: {e}')
    return None


def create_session(cookies_dict):
    session = requests.Session()
    for n, v in cookies_dict.items():
        if v and isinstance(v, str):
            session.cookies.set(n, v, domain='.zhipin.com')
    return session


def search(session, city_name, city_code, keyword, max_pages):
    all_jobs, total_count = [], 0
    for page in range(1, max_pages + 1):
        safe_kw = quote(keyword)
        referer = f'{BASE_URL}/web/geek/job?city={city_code}&query={safe_kw}'
        if page > 1: referer += f'&page={page}'

        params = {'scene':'1','query':keyword,'city':city_code,'page':str(page),'pageSize':'30'}
        headers = {
            'User-Agent':UA,'Accept':'application/json, text/plain, */*',
            'Accept-Language':'zh-CN,zh;q=0.9,en;q=0.8','Accept-Encoding':'gzip, deflate, br',
            'Referer':referer,'Origin':BASE_URL,
            'Sec-Fetch-Dest':'empty','Sec-Fetch-Mode':'cors','Sec-Fetch-Site':'same-origin',
        }

        for _ in range(2):
            try:
                resp = session.get(API_URL, params=params, headers=headers, timeout=20)
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get('code') == 0:
                        zp = data.get('zpData', {})
                        jobs = zp.get('jobList', [])
                        if page == 1: total_count = zp.get('resCount', 0)
                        if not jobs: return total_count, all_jobs
                        all_jobs.extend(jobs)
                        # Only stop if truly empty, not if partial page
                        break
                    elif data.get('code') in (31,32,35):
                        return -1, all_jobs
                    else: time.sleep(random.uniform(2,4))
                elif resp.status_code == 403:
                    return -1, all_jobs
                else: time.sleep(random.uniform(1,3))
            except: time.sleep(random.uniform(3,5))

        time.sleep(random.uniform(*DELAY_PAGE))
    return total_count, all_jobs


def parse(jobs, city_name, keyword):
    rows = []
    for j in jobs:
        rows.append([
            j.get('jobName',''),j.get('areaDistrict',''),j.get('brandName',''),
            j.get('brandScaleName',''),j.get('salaryDesc',''),j.get('jobDegree',''),
            j.get('jobExperience',''),','.join(j.get('jobLabels',[])),
            ','.join(j.get('skills',[])),','.join(j.get('welfareList',[])),
            j.get('cityName',city_name),keyword,'','','BOSS直聘'
        ])
    return rows


def main():
    parser = argparse.ArgumentParser(description='Final BOSS Collector (User Profile)')
    parser.add_argument('--tier', choices=['t1','t2','all'], default='t1')
    parser.add_argument('--pages', type=int, default=5)
    args = parser.parse_args()

    if args.tier == 'all':
        city_groups = [('t1', T1_CITIES, T1_KW, 5), ('t2', T2_CITIES, T2_KW, 4)]
    elif args.tier == 't1':
        city_groups = [('t1', T1_CITIES, T1_KW, args.pages)]
    else:
        city_groups = [('t2', T2_CITIES, T2_KW, args.pages)]

    for tier_label, cities, keywords, max_pages in city_groups:
        output = os.path.join(SCRIPT_DIR, f'{tier_label}_jobs.csv')
        progress_file = os.path.join(SCRIPT_DIR, f'{tier_label}_final_progress.json')

        progress = {}
        if os.path.isfile(progress_file):
            with open(progress_file, 'r') as f: progress = json.load(f)

        total = 0
        def save_csv(rows):
            nonlocal total
            if not rows: return
            exists = os.path.isfile(output)
            with open(output, 'a' if exists else 'w', encoding='utf-8-sig', newline='') as f:
                w = csv.writer(f)
                if not exists: w.writerow(CSV_HEADERS)
                w.writerows(rows)
            total += len(rows)

        def save_prog():
            with open(progress_file, 'w') as f:
                json.dump(progress, f, ensure_ascii=False, indent=2)

        logger.info(f'{"="*60}')
        logger.info(f'{tier_label.upper()}: {len(cities)} cities x {len(keywords)} keywords x {max_pages} pages')
        logger.info(f'Output: {output}')
        logger.info(f'{"="*60}')

        # Initial cookie refresh from user profile
        cookies = refresh_cookies_from_profile()
        if not cookies:
            logger.error('Cannot get cookies! Make sure Chrome is not already running.')
            return

        session = create_session(cookies)
        kw_count = 0

        try:
            for city_name, city_code in cities:
                ck = f'city_{city_name}'
                if progress.get(ck):
                    logger.info(f'[{city_name}] SKIP')
                    continue

                logger.info(f'\n=== {city_name} ===')
                city_jobs = 0

                for keyword in keywords:
                    pk = f'{city_name}|{keyword}'
                    if progress.get(pk) and progress[pk] > 0:
                        continue

                    # Periodic cookie refresh
                    if kw_count > 0 and kw_count % COOKIE_REFRESH_EVERY == 0:
                        logger.info(f'Refreshing cookies ({kw_count} keywords done)...')
                        cookies = refresh_cookies_from_profile()
                        if cookies:
                            session = create_session(cookies)
                            time.sleep(random.uniform(2, 4))

                    total_count, jobs = search(session, city_name, city_code, keyword, max_pages)

                    if total_count == -1:
                        # Blocked - refresh and retry
                        logger.info(f'  [{keyword}] Blocked, refreshing cookies...')
                        cookies = refresh_cookies_from_profile()
                        if cookies:
                            session = create_session(cookies)
                            time.sleep(random.uniform(3, 5))
                            total_count, jobs = search(session, city_name, city_code, keyword, max_pages)

                    if jobs:
                        rows = parse(jobs, city_name, keyword)
                        save_csv(rows)
                        city_jobs += len(jobs)
                        progress[pk] = len(jobs)
                        save_prog()
                        kw_count += 1
                        logger.info(f'  [{keyword}] {len(jobs)} jobs (total={total_count}) | city={city_jobs} | all={total}')
                    elif total_count == 0:
                        progress[pk] = 0; save_prog()
                        logger.info(f'  [{keyword}] No results')
                    else:
                        logger.warning(f'  [{keyword}] Failed')

                    time.sleep(random.uniform(*DELAY_KEYWORD))

                progress[ck] = city_jobs; save_prog()
                logger.info(f'{city_name} DONE: {city_jobs} | TOTAL: {total}')

                city_names = [c[0] for c in cities]
                if city_name != city_names[-1]:
                    time.sleep(random.uniform(*DELAY_CITY))

        except KeyboardInterrupt:
            logger.info('Interrupted')

        logger.info(f'\n{tier_label.upper()} COMPLETE: {total} jobs')

    # Final summary
    grand = 0
    for tier_label, _, _, _ in city_groups:
        out = os.path.join(SCRIPT_DIR, f'{tier_label}_jobs.csv')
        if os.path.isfile(out):
            with open(out, 'r', encoding='utf-8-sig') as f:
                cnt = sum(1 for _ in f) - 1
            logger.info(f'{tier_label}: {cnt} jobs')
            grand += cnt
    logger.info(f'GRAND TOTAL: {grand} jobs')


if __name__ == '__main__':
    main()
