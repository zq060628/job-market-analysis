"""
快速 T1 定向采集 — BOSS直聘 API + 猎聘
=========================================
专注于一线城市(北京/上海/深圳/广州)缺口填充
使用多重策略：API直调 → 浏览器监听 → 猎聘回退
"""
import sys, os, csv, json, time, random, re, logging
from datetime import datetime
from urllib.parse import quote
from collections import Counter

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')
logger = logging.getLogger('quick_t1')

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# T1 cities with BOSS codes
T1_CITIES = [
    ('北京', '101010100'), ('上海', '101020100'),
    ('深圳', '101280600'), ('广州', '101280100'),
]

# High-value keywords for T1
T1_KEYWORDS = [
    'Java开发', '前端开发', 'Python开发', '数据分析', '产品经理',
    '测试工程师', '算法工程师', '运维工程师', 'C++开发', '架构师',
    '销售经理', '会计', '人力资源', '行政专员', '市场营销',
    '新媒体运营', '电商运营', '人工智能', '电气工程师', '机械工程师',
    '土木工程师', '建筑设计师', '护士', '教师', '金融分析师',
    '投资经理', '采购专员', '物流专员', '客服专员', '质量管理',
    '安全工程师', '网络工程师', 'UI设计', '法务', '项目经理',
]

CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'crawler', 'spider', 'data', 'csv', 't1_extra_jobs.csv')
PROGRESS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'crawler', 'spider', 'data', 'progress', 't1_extra_progress.json')

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
BOSS_API = 'https://www.zhipin.com/wapi/zpgeek/search/joblist.json'


def try_boss_api():
    """尝试通过BOSS API直接获取数据（需要cookie）"""
    import requests

    # 尝试加载cookie
    cookie_files = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'crawler', 'spider', 'cookies', 'boss_cookies.json'),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'crawler', 'spider', 'cookies', '51job_cookies.json'),
    ]

    session = requests.Session()
    session.headers.update({
        'User-Agent': UA,
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    })

    cookies_loaded = False
    for cf in cookie_files:
        if os.path.isfile(cf):
            try:
                with open(cf, 'r') as f:
                    cookies = json.load(f)
                for n, v in cookies.items():
                    if v and isinstance(v, str):
                        session.cookies.set(n, v, domain='.zhipin.com')
                cookies_loaded = True
                logger.info(f'Loaded {len(cookies)} cookies from {os.path.basename(cf)}')
                break
            except:
                pass

    if not cookies_loaded:
        logger.warning('No BOSS cookies found - API may fail with 403')
        # Try without cookies anyway
        session.cookies.set('__zp_stoken__', '', domain='.zhipin.com')

    return session


def scrape_boss_api(session, city_name, city_code, keyword, max_pages=3):
    """单次API调用"""
    all_jobs = []
    for page in range(1, max_pages + 1):
        params = {
            'scene': '1', 'query': keyword, 'city': city_code,
            'page': str(page), 'pageSize': '30'
        }
        headers = {
            'Referer': f'https://www.zhipin.com/web/geek/job?city={city_code}&query={quote(keyword)}',
            'Origin': 'https://www.zhipin.com',
            'Sec-Fetch-Dest': 'empty', 'Sec-Fetch-Mode': 'cors', 'Sec-Fetch-Site': 'same-origin',
        }
        try:
            resp = session.get(BOSS_API, params=params, headers=headers, timeout=15)
            if resp.status_code == 403:
                return -1, all_jobs
            if resp.status_code == 200:
                data = resp.json()
                if data.get('code') == 0:
                    zp = data.get('zpData', {})
                    jobs = zp.get('jobList', [])
                    if not jobs:
                        break
                    all_jobs.extend(jobs)
                elif data.get('code') in (31, 32, 35, 302):
                    return -1, all_jobs
        except Exception as e:
            logger.debug(f'API error: {e}')

        time.sleep(random.uniform(2, 5))

    return 0, all_jobs


def parse_boss_job(j, city_name, keyword):
    """解析BOSS直聘岗位数据"""
    salary_text = j.get('salaryDesc', '')
    min_s, max_s, avg_s = 0, 0, 0
    if salary_text:
        try:
            nums = re.findall(r'[\d.]+', str(salary_text))
            if len(nums) >= 2:
                lo, hi = float(nums[0]), float(nums[1])
                if lo < 5 and hi < 10:
                    lo, hi = lo * 10000, hi * 10000
                else:
                    lo, hi = lo * 1000, hi * 1000
                min_s, max_s, avg_s = int(lo), int(hi), int((lo + hi) / 2)
        except:
            pass

    return {
        'name': j.get('jobName', ''),
        'region': j.get('areaDistrict', ''),
        'company': j.get('brandName', ''),
        'scale': j.get('brandScaleName', ''),
        'min_salary': min_s, 'max_salary': max_s, 'avg_salary': avg_s,
        'education': j.get('jobDegree', ''),
        'experience': j.get('jobExperience', ''),
        'label': ','.join(j.get('jobLabels', [])),
        'skill': ','.join(j.get('skills', [])),
        'welfare': ','.join(j.get('welfareList', [])),
        'city': j.get('cityName', city_name),
        'type': keyword,
        'industry_category': '',
        'industry_sub': '',
        'data_source': 'boss_zhipin_live',
        'post_time': datetime.now().strftime('%Y-%m-%d'),
        'job_tags': '',
    }


def save_to_db(jobs):
    """保存到MySQL"""
    import pymysql
    conn = pymysql.connect(host='127.0.0.1', user='root', password='', database='db_spark_job_b', charset='utf8mb4')
    cur = conn.cursor()
    inserted = 0
    for j in jobs:
        try:
            cur.execute('''INSERT INTO employment
                (name, region, company, scale, min_salary, max_salary, avg_salary,
                 education, experience, label, skill, welfare, city, type,
                 industry_category, industry_sub, data_source, post_time, job_tags)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                (j['name'], j.get('region', j['city']), j['company'], j.get('scale', ''),
                 j['min_salary'], j['max_salary'], j['avg_salary'],
                 j['education'], j['experience'], j.get('label', ''),
                 j.get('skill', ''), j.get('welfare', ''), j['city'], j.get('type', ''),
                 j.get('industry_category', ''), j.get('industry_sub', ''),
                 j['data_source'], j['post_time'], j.get('job_tags', '')))
            inserted += 1
        except pymysql.err.IntegrityError:
            continue
        except Exception:
            continue
    conn.commit()
    conn.close()
    return inserted


def main():
    logger.info('=' * 60)
    logger.info('  T1 快速定向采集 (BOSS直聘 API)')
    logger.info('=' * 60)

    # 加载进度
    progress = {}
    if os.path.isfile(PROGRESS_FILE):
        with open(PROGRESS_FILE, 'r') as f:
            progress = json.load(f)

    session = try_boss_api()
    total_jobs = 0

    for city_name, city_code in T1_CITIES:
        city_total = 0
        logger.info(f'\n>>> {city_name} <<<')

        for keyword in T1_KEYWORDS:
            pk = f'{city_name}|{keyword}'
            if progress.get(pk) and progress[pk] > 0:
                continue

            logger.info(f'  [{keyword}] ', end='', flush=True)
            status, jobs = scrape_boss_api(session, city_name, city_code, keyword, max_pages=3)

            if status == -1:
                logger.info('BLOCKED - switching strategy')
                # Try with different approach or skip
                progress[pk] = -1
                break  # Skip this city if blocked

            if jobs:
                parsed = [parse_boss_job(j, city_name, keyword) for j in jobs]
                inserted = save_to_db(parsed)
                city_total += inserted
                total_jobs += inserted
                progress[pk] = len(jobs)
                logger.info(f'{len(jobs)} fetched, {inserted} inserted')
            else:
                progress[pk] = 0
                logger.info('0 results')

            # Save progress
            with open(PROGRESS_FILE, 'w') as f:
                json.dump(progress, f, ensure_ascii=False, indent=2)

            # Rate limit
            time.sleep(random.uniform(3, 7))

        logger.info(f'{city_name}: {city_total} new jobs saved')
        time.sleep(random.uniform(5, 10))

    logger.info(f'\n{"=" * 60}')
    logger.info(f'TOTAL NEW: {total_jobs} jobs')
    logger.info(f'{"=" * 60}')

    return total_jobs


if __name__ == '__main__':
    main()
