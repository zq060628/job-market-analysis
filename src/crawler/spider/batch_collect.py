"""
批量采集 — 每次浏览器刷Cookie后采N个关键词，循环
==================================================
用法: python batch_collect.py --tier t1
      python batch_collect.py --tier t2
"""
import csv, json, os, time, random, logging, argparse
from urllib.parse import quote
import requests

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
COOKIE_FILE = os.path.join(SCRIPT_DIR, 'cookies', 'boss_cookies.json')

T1_CITIES = [('北京','101010100'),('上海','101020100'),('深圳','101280600'),('广州','101280100')]
T2_CITIES = [
    ('杭州','101210100'),('苏州','101190400'),('成都','101270100'),('武汉','101200100'),
    ('南京','101190100'),('重庆','101040100'),('天津','101030100'),('西安','101110100'),
    ('长沙','101250100'),('青岛','101120200'),('郑州','101180100'),('东莞','101281600'),
    ('宁波','101210400'),('合肥','101220100'),('佛山','101280800'),('无锡','101190200'),
    ('厦门','101230200'),('福州','101230100'),('沈阳','101070100'),('济南','101120100'),
    ('昆明','101290100'),('大连','101070200'),
]

T1_KEYWORDS = [
    'Java开发','前端开发','Python开发','数据分析','产品经理',
    '测试工程师','算法工程师','销售','会计','人力资源',
    '新媒体运营','电商运营','电气工程师','机械工程师','金融分析师',
]
T2_KEYWORDS = [
    'Java开发','前端开发','Python开发','数据分析','测试工程师',
    '销售','会计','新媒体运营','电气工程师','机械工程师',
]

CSV_HEADERS = ['job_name','job_place','job_company','job_scale','job_salary',
    'job_education','job_experience','job_label','job_skill','job_welfare',
    'city','type','industry_category','industry_sub','data_source']

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

PAGES = 5
KEYWORDS_PER_SESSION = 1  # Refresh cookies EVERY keyword (they expire fast)

def refresh_cookies():
    """Use Chrome to get fresh BOSS cookies"""
    try:
        from DrissionPage import ChromiumPage, ChromiumOptions
        co = ChromiumOptions()
        co.set_browser_path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
        co.set_argument('--disable-blink-features=AutomationControlled')
        co.set_argument('--no-sandbox')
        co.auto_port()

        page = ChromiumPage(addr_or_opts=co)
        page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
        time.sleep(8)

        url = page.url
        if 'verify' in url.lower() or '403' in url.lower():
            logger.info('  Security check, waiting 20s...')
            time.sleep(20)
            page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
            time.sleep(6)

        raw = page.cookies
        if callable(raw): raw = raw()
        cookies = {}
        if isinstance(raw, dict):
            cookies = raw
        elif isinstance(raw, list):
            for c in raw:
                name = c.get('name','') if isinstance(c,dict) else getattr(c,'name','')
                value = c.get('value','') if isinstance(c,dict) else getattr(c,'value','')
                if name: cookies[name] = value

        # Try to get enough cookies
        retries = 0
        while len(cookies) < 8 and retries < 3:
            logger.info(f'  Only {len(cookies)} cookies, retry...')
            time.sleep(8)
            page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
            time.sleep(6)
            raw = page.cookies
            if callable(raw): raw = raw()
            cookies = {}
            if isinstance(raw, dict): cookies = raw
            elif isinstance(raw, list):
                for c in raw:
                    name = c.get('name','') if isinstance(c,dict) else getattr(c,'name','')
                    value = c.get('value','') if isinstance(c,dict) else getattr(c,'value','')
                    if name: cookies[name] = value
            retries += 1

        page.quit()

        if len(cookies) >= 8:
            with open(COOKIE_FILE, 'w') as f:
                json.dump(cookies, f, ensure_ascii=False, indent=2)
            logger.info(f'  Got {len(cookies)} cookies')
            return cookies
    except Exception as e:
        logger.error(f'  Browser error: {e}')
    return None

def search(session, city_name, city_code, keyword, max_pages):
    """Search one keyword, return all jobs"""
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
                    if data.get('code') == 0:
                        zp = data.get('zpData', {})
                        jobs = zp.get('jobList', [])
                        if page == 1: total_count = zp.get('resCount', 0)
                        if not jobs: return total_count, all_jobs
                        all_jobs.extend(jobs)
                        if len(jobs) < 30: return total_count, all_jobs
                        break
                    elif data.get('code') in (31,32,35):
                        return -1, all_jobs
                    else: time.sleep(random.uniform(2,4))
                elif resp.status_code == 403:
                    return -1, all_jobs
                else: time.sleep(random.uniform(1,3))
            except: time.sleep(random.uniform(3,5))
        time.sleep(random.uniform(5, 9))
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
    parser = argparse.ArgumentParser()
    parser.add_argument('--tier', choices=['t1','t2'], default='t1')
    parser.add_argument('--pages', type=int, default=5)
    args = parser.parse_args()

    cities = T1_CITIES if args.tier == 't1' else T2_CITIES
    keywords = T1_KEYWORDS if args.tier == 't1' else T2_KEYWORDS
    output = f'{args.tier}_jobs.csv'
    progress_file = f'{args.tier}_batch_progress.json'
    max_pages = args.pages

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

    def save_progress():
        with open(progress_file, 'w') as f:
            json.dump(progress, f, ensure_ascii=False, indent=2)

    logger.info(f'Batch: {len(cities)} cities x {len(keywords)} keywords x {max_pages} pages')
    logger.info(f'Per session: {KEYWORDS_PER_SESSION} keywords')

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
                if progress.get(pk) and progress[pk] > 0: continue

                # ALWAYS refresh cookies before each keyword (they expire after ~5 API calls)
                logger.info('Refreshing cookies...')
                cookies = refresh_cookies()
                if not cookies:
                    logger.error('Cannot get cookies, waiting 60s...')
                    time.sleep(60)
                    cookies = refresh_cookies()
                    if not cookies: break

                session = requests.Session()
                for n, v in cookies.items():
                    if v and isinstance(v, str):
                        session.cookies.set(n, v, domain='.zhipin.com')

                # Short break after cookie refresh
                time.sleep(random.uniform(3, 6))

                # Quick search
                total_count, jobs = search(session, city_name, city_code, keyword, max_pages)

                if total_count == -1:
                    # Blocked - refresh cookies and retry once
                    logger.info(f'  [{keyword}] Blocked, refreshing...')
                    cookies = refresh_cookies()
                    if cookies:
                        session = requests.Session()
                        for n, v in cookies.items():
                            if v and isinstance(v, str):
                                session.cookies.set(n, v, domain='.zhipin.com')
                        time.sleep(random.uniform(3, 6))
                        total_count, jobs = search(session, city_name, city_code, keyword, max_pages)

                if jobs:
                    rows = parse(jobs, city_name, keyword)
                    save_csv(rows)
                    city_jobs += len(jobs)
                    progress[pk] = len(jobs)
                    save_progress()
                    logger.info(f'  [{keyword}] {len(jobs)} jobs (total={total_count}) | city={city_jobs} | all={total}')
                elif total_count == 0:
                    progress[pk] = 0; save_progress()
                    logger.info(f'  [{keyword}] No results')

                # Short keyword delay
                time.sleep(random.uniform(3, 7))

            progress[ck] = city_jobs; save_progress()
            logger.info(f'{city_name} DONE: {city_jobs} | TOTAL: {total}')

            # City delay
            city_names = [c[0] for c in cities]
            if city_name != city_names[-1]:
                delay = random.uniform(15, 30)
                logger.info(f'City delay {delay:.0f}s...')
                time.sleep(delay)

    except KeyboardInterrupt:
        logger.info('Interrupted')

    logger.info(f'\nCOMPLETE: {total} jobs in {output}')

if __name__ == '__main__':
    main()
