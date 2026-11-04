"""
多平台实时采集器 — BOSS直聘 + 51job 浏览器自动化
=================================================
使用 DrissionPage (真实Chrome浏览器) 绕过反爬检测
- BOSS直聘: 监听API响应获取joblist.json
- 51job: 解析渲染后的DOM获取岗位列表
- 猎聘: 解析搜索结果页面

目标: 填补缺失城市数据，优先采集T1/T2城市及数据空白省份
"""
import sys, os, csv, json, time, random, re, logging
from datetime import datetime
from collections import Counter
from urllib.parse import quote
import pymysql

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')
logger = logging.getLogger('multi_platform')

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(SCRIPT_DIR))

DB_CONFIG = {
    'host': '127.0.0.1', 'user': 'root', 'password': '',
    'database': 'db_spark_job_b', 'charset': 'utf8mb4',
}

# Chrome路径
CHROME_PATHS = [
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
]

# 目标城市 — 优先数据稀缺省份的城市
TARGET_CITIES_BOSS = [
    # T1
    ('北京','101010100'),('上海','101020100'),('深圳','101280600'),('广州','101280100'),
    # T2
    ('杭州','101210100'),('成都','101270100'),('武汉','101200100'),('南京','101190100'),
    ('苏州','101190400'),('西安','101110100'),('长沙','101250100'),('重庆','101040100'),
    ('天津','101030100'),('郑州','101180100'),('东莞','101281600'),('宁波','101210400'),
    ('合肥','101220100'),('佛山','101280800'),('青岛','101120400'),
    # 数据稀缺省份重点城市
    ('昆明','101290100'),('贵阳','101260100'),('南宁','101300100'),('南昌','101240100'),
    ('太原','101100100'),('兰州','101160100'),('呼和浩特','101080100'),('乌鲁木齐','101130100'),
    ('银川','101170100'),('西宁','101150100'),('拉萨','101140100'),('海口','101310100'),
    ('石家庄','101090100'),('长春','101060100'),('哈尔滨','101050100'),('福州','101230100'),
    ('济南','101120100'),('沈阳','101070100'),('大连','101070200'),
]

TARGET_CITIES_51JOB = {
    '北京':'010000','上海':'020000','广州':'030200','深圳':'040000',
    '杭州':'080200','苏州':'070300','成都':'090200','武汉':'180200',
    '南京':'070200','西安':'110200','长沙':'190200','青岛':'120300',
    '郑州':'170200','东莞':'030800','宁波':'080300','合肥':'150200',
    '佛山':'030500','无锡':'070400','厦门':'110300','福州':'110100',
    '沈阳':'060200','济南':'120100','昆明':'210200','大连':'060300',
    '天津':'050000','重庆':'060000','贵阳':'230200','南宁':'140200',
    '南昌':'200200','太原':'160200','兰州':'240200','海口':'210200',
    '石家庄':'130200','长春':'050200','哈尔滨':'040200',
}

# 关键词
BOSS_KW = [
    'Java开发','前端开发','Python开发','数据分析','产品经理','测试工程师',
    '算法工程师','运维工程师','C++开发','销售经理','会计','人力资源',
    '新媒体运营','电商运营','电气工程师','机械工程师','护士','教师',
    '金融分析师','采购专员','物流专员','行政专员','客服专员',
]
K51JOB_KW = [
    'Java','前端','Python','数据分析','产品经理','测试','销售','会计',
    '新媒体','电气工程师','机械工程师','护士','教师','金融','采购','物流',
]

EXCLUDE_KW = ['实习','实习生','intern','兼职','临时','短期','小时工','暑假','寒假']


def get_chrome_path():
    for p in CHROME_PATHS:
        if os.path.isfile(p):
            return p
    return None


def is_excluded(name):
    name_lower = name.lower()
    for kw in EXCLUDE_KW:
        if kw.lower() in name_lower:
            return True
    return False


def parse_salary(text):
    if not text: return 0,0,0
    try:
        nums = re.findall(r'[\d.]+', str(text))
        if len(nums) >= 2:
            lo, hi = float(nums[0]), float(nums[1])
        elif len(nums) == 1:
            lo = hi = float(nums[0])
        else:
            return 0,0,0
        if '万/年' in str(text): lo, hi = lo*10000/12, hi*10000/12
        elif '万/月' in str(text): lo, hi = lo*10000, hi*10000
        elif '元/天' in str(text): lo, hi = lo*22, hi*22
        elif lo > 200: pass
        elif lo < 10 and hi < 20: lo, hi = lo*10000, hi*10000
        else: lo, hi = lo*1000, hi*1000
        avg = (lo+hi)/2
        return int(lo), int(hi), int(avg)
    except:
        return 0,0,0


def save_to_mysql(jobs):
    conn = pymysql.connect(**DB_CONFIG)
    cur = conn.cursor()
    inserted = 0
    for j in jobs:
        try:
            cur.execute("""INSERT INTO employment
                (name, region, company, scale, min_salary, max_salary, avg_salary,
                 education, experience, label, skill, welfare, city, type,
                 industry_category, industry_sub, data_source, post_time, job_tags)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (j['name'], j.get('region',j.get('city','')), j['company'], j.get('scale',''),
                 j.get('min_salary',0), j.get('max_salary',0), j.get('avg_salary',0),
                 j.get('education',''), j.get('experience',''), j.get('label',''),
                 j.get('skill',''), j.get('welfare',''), j.get('city',''), j.get('type',''),
                 j.get('industry_category',''), j.get('industry_sub',''),
                 j.get('data_source','multi_platform'), j.get('post_time', datetime.now().strftime('%Y-%m-%d')),
                 j.get('job_tags','')))
            inserted += 1
        except pymysql.err.IntegrityError:
            continue
        except:
            continue
    conn.commit()
    conn.close()
    return inserted


def scrape_boss_browser(page, city_name, city_code, keywords):
    """BOSS直聘 — 监听API响应"""
    all_jobs = []
    page.listen.start('joblist.json')

    for kw in keywords:
        url = f'https://www.zhipin.com/web/geek/job?city={city_code}&query={quote(kw)}'
        try:
            page.listen.clear()
            page.get(url)

            jobs_received = 0
            for _ in range(8):
                try:
                    resp = page.listen.wait(timeout=2)
                    if resp and resp.response.body:
                        data = json.loads(resp.response.body) if isinstance(resp.response.body, str) else resp.response.body
                        if data.get('code') == 0:
                            zp = data.get('zpData', {})
                            job_list = zp.get('jobList', [])
                            for j in job_list:
                                name = j.get('jobName','').strip()
                                company = j.get('brandName','').strip()
                                if not name or not company: continue
                                if is_excluded(name): continue

                                min_s, max_s, avg_s = parse_salary(j.get('salaryDesc',''))
                                all_jobs.append({
                                    'name': name,
                                    'region': j.get('areaDistrict',''),
                                    'company': company,
                                    'scale': j.get('brandScaleName',''),
                                    'min_salary': min_s, 'max_salary': max_s, 'avg_salary': avg_s,
                                    'education': j.get('jobDegree',''),
                                    'experience': j.get('jobExperience',''),
                                    'label': ','.join(j.get('jobLabels',[])),
                                    'skill': ','.join(j.get('skills',[])),
                                    'welfare': ','.join(j.get('welfareList',[])),
                                    'city': j.get('cityName', city_name),
                                    'type': kw,
                                    'industry_category': '',
                                    'industry_sub': '',
                                    'data_source': 'boss_live',
                                    'post_time': datetime.now().strftime('%Y-%m-%d'),
                                    'job_tags': '',
                                })
                            jobs_received = len(job_list)
                            break
                        elif data.get('code') in (31,32,35,302):
                            break
                except:
                    pass
                time.sleep(1.5)

            logger.info(f'  [{kw}] +{jobs_received} jobs')
        except Exception as e:
            logger.warning(f'  [{kw}] Error: {e}')

        time.sleep(random.uniform(3, 7))

    page.listen.stop()
    return all_jobs


def scrape_51job_browser(page, city_name, city_code, keywords):
    """51job — 解析渲染后的DOM"""
    all_rows = []

    for kw in keywords:
        for pn in range(1, 4):
            url = f'https://we.51job.com/pc/search?keyword={quote(kw)}&location={city_code}&page={pn}'
            try:
                page.get(url)
                time.sleep(random.uniform(5, 8))

                html = page.html
                if 'aliyun_waf' in html.lower():
                    logger.warning(f'  51job WAF detected')
                    break

                # 尝试从__SEARCH_RESULT__提取
                match = re.search(r'window\.__SEARCH_RESULT__\s*=\s*({.*?});', html, re.DOTALL)
                if match:
                    data = json.loads(match.group(1))
                    jobs = data.get('engine_search_result', [])
                    for j in jobs:
                        name = j.get('job_name','').strip()
                        company = j.get('company_name','').strip()
                        if not name or not company: continue
                        if is_excluded(name): continue

                        min_s, max_s, avg_s = parse_salary(j.get('providesalary_text',''))
                        all_rows.append({
                            'name': name,
                            'region': j.get('workarea_text', city_name),
                            'company': company,
                            'scale': j.get('company_size_text','') or j.get('companysize_text',''),
                            'min_salary': min_s, 'max_salary': max_s, 'avg_salary': avg_s,
                            'education': j.get('attribute_text','').split(',')[-1].strip() if j.get('attribute_text') else '',
                            'experience': j.get('attribute_text','').split(',')[0].strip() if j.get('attribute_text') else '',
                            'label': '',
                            'skill': '',
                            'welfare': j.get('jobwelf',''),
                            'city': city_name,
                            'type': kw,
                            'industry_category': j.get('companytype_text',''),
                            'industry_sub': '',
                            'data_source': '51job_live',
                            'post_time': j.get('issuedate',''),
                            'job_tags': '',
                        })
                    if len(jobs) < 10:
                        break
                else:
                    break
            except Exception as e:
                logger.warning(f'  51job [{kw}] p{pn}: {e}')
                break

            time.sleep(random.uniform(4, 8))

        time.sleep(random.uniform(5, 10))
    return all_rows


def main():
    chrome_path = get_chrome_path()
    if not chrome_path:
        logger.error('No Chrome/Edge found!')
        return

    logger.info(f'Using browser: {chrome_path}')
    logger.info('=' * 60)
    logger.info('  Multi-Platform Live Collector')
    logger.info('=' * 60)

    from DrissionPage import ChromiumPage, ChromiumOptions

    co = ChromiumOptions()
    co.set_browser_path(chrome_path)
    co.set_argument('--disable-blink-features=AutomationControlled')
    co.set_argument('--no-sandbox')
    co.auto_port()

    page = ChromiumPage(addr_or_opts=co)
    logger.info('Browser started')

    # 初始化session
    page.get('https://www.zhipin.com/?_security_check=1')
    time.sleep(8)
    logger.info('BOSS security check warming...')

    total_boss = 0
    total_51job = 0

    # === BOSS直聘 ===
    logger.info('\n' + '=' * 40)
    logger.info('PHASE 1: BOSS直聘 Browser Collection')
    logger.info('=' * 40)

    boss_cities = TARGET_CITIES_BOSS[:30]  # Limit to avoid session timeout
    bosses_kw = BOSS_KW[:15]  # Top keywords

    for idx, (city_name, city_code) in enumerate(boss_cities):
        logger.info(f'\n[{idx+1}/{len(boss_cities)}] {city_name}')
        jobs = scrape_boss_browser(page, city_name, city_code, bosses_kw)
        if jobs:
            inserted = save_to_mysql(jobs)
            total_boss += inserted
            logger.info(f'  {city_name}: {len(jobs)} fetched, {inserted} new')

        # City delay
        time.sleep(random.uniform(5, 12))

    # === 51job ===
    logger.info('\n' + '=' * 40)
    logger.info('PHASE 2: 51job Browser Collection')
    logger.info('=' * 40)

    k51_cities = dict(list(TARGET_CITIES_51JOB.items())[:20])
    k51_kw = K51JOB_KW[:10]

    for city_name, city_code in k51_cities.items():
        logger.info(f'\n51job: {city_name}')
        jobs = scrape_51job_browser(page, city_name, city_code, k51_kw)
        if jobs:
            inserted = save_to_mysql(jobs)
            total_51job += inserted
            logger.info(f'  51job {city_name}: {len(jobs)} fetched, {inserted} new')

        time.sleep(random.uniform(6, 12))

    try:
        page.quit()
    except:
        pass

    logger.info(f'\n{"=" * 60}')
    logger.info(f'COLLECTION COMPLETE')
    logger.info(f'  BOSS: {total_boss} new jobs')
    logger.info(f'  51job: {total_51job} new jobs')
    logger.info(f'  TOTAL: {total_boss + total_51job} new jobs')
    logger.info(f'{"=" * 60}')


if __name__ == '__main__':
    main()
