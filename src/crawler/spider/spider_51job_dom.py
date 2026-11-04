"""
51job DOM 抓取器 — 从渲染后的页面元素提取岗位数据
===================================================
策略：Chrome 打开 51job → 等待列表渲染 → 提取 DOM 元素文本

用法:
  python spider_51job_dom.py --tier t1
  python spider_51job_dom.py --tier t2
"""
import csv, json, os, time, random, logging, argparse, re
from collections import Counter

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT = os.path.join(SCRIPT_DIR, '51job_dom_jobs.csv')
PROGRESS_FILE = os.path.join(SCRIPT_DIR, '51job_dom_progress.json')

T1_CITIES = {'北京':'010000','上海':'020000','深圳':'040000','广州':'030200'}
T2_CITIES = {
    '杭州':'080200','苏州':'070300','成都':'090200','武汉':'180200',
    '南京':'070200','重庆':'060000','天津':'050000','西安':'110200',
    '长沙':'190200','青岛':'120300','郑州':'170200','东莞':'030800',
    '宁波':'080300','合肥':'150200','佛山':'030500','无锡':'070400',
    '厦门':'110300','福州':'110100','沈阳':'060200','济南':'120100',
    '昆明':'210200','大连':'060300',
}

KEYWORDS = [
    'Java开发','前端开发','Python开发','数据分析','产品经理',
    '测试工程师','算法工程师','销售经理','会计','人力资源',
    '新媒体运营','电商运营','机械工程师','电气工程师',
]

CSV_HEADERS = ['job_name','job_place','job_company','job_scale','job_salary',
    'job_education','job_experience','job_label','job_skill','job_welfare',
    'city','type','industry_category','industry_sub','data_source']


def extract_jobs_from_dom(page):
    """从渲染后的 DOM 中提取岗位信息"""
    jobs = []
    try:
        # 51job search result cards - try multiple selectors
        selectors = [
            '.joblist-item', '.j_joblist .e', '.job_card',
            'div[class*=\"job\"]', '.result div[class*=\"item\"]',
            '.el-card', '.job-item',
        ]
        items = []
        for sel in selectors:
            try:
                items = page.eles(sel)
                if items and len(items) >= 3:
                    break
            except: pass

        if not items:
            # Try to parse from page text
            logger.debug('  No card elements found, trying text extraction...')
            return []

        for item in items[:50]:  # Max 50 per page
            try:
                text = item.text
                if not text or len(text) < 10:
                    continue

                lines = [l.strip() for l in text.split('\n') if l.strip()]
                if len(lines) < 3:
                    continue

                # Heuristic: first line is usually job title
                name = lines[0] if lines else ''
                company = ''
                salary = ''
                place = ''
                edu = ''
                exp = ''

                for line in lines[1:]:
                    if any(k in line for k in ['K', '万', '千', '薪资', '元']):
                        salary = line
                    elif any(c in line for c in ['区', '市', '省', '路']):
                        place = line
                    elif any(k in line for k in ['公司', '集团', '科技', '有限']):
                        company = line
                    elif any(k in line for k in ['本科', '大专', '硕士', '博士']):
                        edu = line
                    elif any(k in line for k in ['经验', '年']):
                        exp = line

                if name and (company or salary):
                    jobs.append({
                        'name': name, 'company': company, 'salary': salary,
                        'place': place, 'edu': edu, 'exp': exp
                    })
            except: pass

    except Exception as e:
        logger.debug(f'  DOM extraction error: {e}')

    return jobs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--tier', choices=['t1','t2','all'], default='t1')
    args = parser.parse_args()

    if args.tier == 't1':
        cities = T1_CITIES
    elif args.tier == 't2':
        cities = T2_CITIES
    else:
        cities = {**T1_CITIES, **T2_CITIES}

    progress = {}
    if os.path.isfile(PROGRESS_FILE):
        with open(PROGRESS_FILE, 'r') as f: progress = json.load(f)

    total = 0
    def save_csv(rows):
        nonlocal total
        if not rows: return
        exists = os.path.isfile(OUTPUT)
        with open(OUTPUT, 'a' if exists else 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f)
            if not exists: w.writerow(CSV_HEADERS)
            w.writerows(rows)
        total += len(rows)

    from DrissionPage import ChromiumPage, ChromiumOptions
    co = ChromiumOptions()
    co.set_browser_path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
    co.set_argument(r'--user-data-dir=C:\Users\28055\AppData\Local\Google\Chrome\User Data')
    co.set_argument('--profile-directory=Default')
    co.auto_port()

    page = ChromiumPage(addr_or_opts=co)

    logger.info(f'51job DOM: {len(cities)} cities x {len(KEYWORDS)} keywords')
    logger.info(f'Output: {OUTPUT}')

    try:
        for city_name, city_code in cities.items():
            ck = f'city_{city_name}'
            if progress.get(ck): continue

            logger.info(f'\n=== {city_name} ===')
            city_jobs = 0

            for keyword in KEYWORDS:
                pk = f'{city_name}|{keyword}'
                if progress.get(pk): continue

                url = f'https://we.51job.com/pc/search?keyword={keyword}&location={city_code}&page=1'
                logger.info(f'  [{keyword}] Loading...')
                page.get(url)
                time.sleep(random.uniform(6, 10))

                # Check for WAF
                if 'aliyun_waf' in page.html[:500].lower() or 'security' in page.html[:500].lower():
                    logger.warning('  WAF detected, waiting...')
                    time.sleep(15)
                    page.get(url)
                    time.sleep(8)

                jobs = extract_jobs_from_dom(page)

                if jobs:
                    rows = []
                    for j in jobs:
                        rows.append([
                            j.get('name',''), j.get('place',''), j.get('company',''),
                            '', j.get('salary',''), j.get('edu',''), j.get('exp',''),
                            '', '', '', city_name, keyword, '', '', '前程无忧(51job)'
                        ])
                    save_csv(rows)
                    city_jobs += len(rows)
                    progress[pk] = len(rows)
                    logger.info(f'  [{keyword}] {len(jobs)} jobs | city={city_jobs} | all={total}')
                else:
                    progress[pk] = 0
                    logger.info(f'  [{keyword}] No data')

                with open(PROGRESS_FILE, 'w') as f:
                    json.dump(progress, f, ensure_ascii=False, indent=2)
                time.sleep(random.uniform(2, 4))

            progress[ck] = city_jobs
            with open(PROGRESS_FILE, 'w') as f:
                json.dump(progress, f, ensure_ascii=False, indent=2)
            logger.info(f'{city_name} DONE: {city_jobs} | TOTAL: {total}')

            time.sleep(random.uniform(3, 6))

    except KeyboardInterrupt:
        logger.info('Interrupted')
    finally:
        page.quit()

    logger.info(f'51job DONE: {total} jobs in {OUTPUT}')

if __name__ == '__main__':
    main()
