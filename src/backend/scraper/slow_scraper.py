"""
低速BOSS直聘采集器 — 极慢速、低频率，模仿人类浏览
"""
import asyncio
import random
import json
import logging
import os
from pathlib import Path
from datetime import datetime
from urllib.parse import quote

from playwright.async_api import async_playwright, TimeoutError as PWTimeout

sys.path = [os.path.dirname(os.path.dirname(os.path.abspath(__file__)))] + sys.path
from scraper.cleaner import clean_job, parse_salary_range

logger = logging.getLogger('slow_scraper')
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')

PROGRESS_FILE = Path(__file__).parent / 'slow_progress.json'

# 要采集的城市和关键词
CITIES = {
    '北京': '101010100', '上海': '101020100', '广州': '101280100', '深圳': '101280600',
    '杭州': '101210100', '成都': '101270100', '武汉': '101200100', '南京': '101190100',
    '苏州': '101190400', '西安': '101110100', '长沙': '101250100', '重庆': '101040100',
}

KEYWORDS = [
    'java开发', '前端开发', 'python', '数据分析', '产品经理', '软件测试', '运维',
    '销售', '会计', '行政', '人事', '客服', '教师', '护士', '采购', '物流',
    '新媒体', '平面设计', '机械工程师', '电气工程师', '项目经理', '财务',
    '法务', '电商运营', '外贸', '酒店', '厨师', '司机',
]


async def scrape_job_cards(page, city, keyword, max_pages=3):
    """采集一个关键词的多页结果"""
    jobs = []
    city_code = CITIES.get(city, '101010100')

    for pn in range(1, max_pages + 1):
        url = f'https://www.zhipin.com/web/geek/job?query={quote(keyword)}&city={city_code}&page={pn}'

        try:
            await page.goto(url, wait_until='domcontentloaded', timeout=25000)
            # 模拟人类：随机等待
            await asyncio.sleep(random.uniform(3, 7))

            # 滚动
            for _ in range(random.randint(1, 3)):
                await page.evaluate(f'window.scrollBy(0, {random.randint(200, 600)})')
                await asyncio.sleep(random.uniform(0.3, 1.0))

            # 提取岗位卡片
            cards = await page.query_selector_all('.job-card-wrapper, .job-list-box > li')

            if not cards:
                break

            new_on_page = 0
            for card in cards:
                try:
                    # 岗位名
                    name_el = await card.query_selector('.job-name, [class*="job-name"]')
                    name = (await name_el.inner_text()).strip() if name_el else ''
                    if not name:
                        continue

                    # 薪资
                    salary_el = await card.query_selector('.salary, .red, [class*="salary"]')
                    salary_text = (await salary_el.inner_text()).strip() if salary_el else ''

                    # 公司
                    comp_el = await card.query_selector('.company-name a, [class*="company-name"] a')
                    company = (await comp_el.inner_text()).strip() if comp_el else ''

                    # 标签（经验、学历等）
                    tag_els = await card.query_selector_all('.tag-list li, [class*="tag"] span')
                    tags = [(await t.inner_text()).strip() for t in tag_els if (await t.inner_text()).strip()]

                    experience = ''
                    education = ''
                    region = ''
                    skills = []
                    for t in tags:
                        if any(kw in t for kw in ['年', '经验', '应届']):
                            experience = t
                        elif any(kw in t for kw in ['本科', '大专', '硕士', '博士', '学历', '高中', '中专']):
                            education = t
                        elif any(kw in t for kw in ['区', '路', '新区', '浦东', '朝阳', '海淀']):
                            region = t
                        else:
                            skills.append(t)

                    # 公司行业/规模
                    info_el = await card.query_selector('.company-info, .company-text')
                    industry = ''
                    scale = ''
                    if info_el:
                        info_text = (await info_el.inner_text()).strip()
                        parts = info_text.replace('·', '/').split('/')
                        for p in parts:
                            p = p.strip()
                            if '人' in p and any(c.isdigit() for c in p):
                                scale = p
                            elif p and p not in ['不需要融资', '未融资', '已上市', '天使轮', 'A轮', 'B轮', 'C轮', 'D轮', '不需要融资', '融资', '上市公司']:
                                if not industry:
                                    industry = p

                    # 福利
                    welfare_els = await card.query_selector_all('.info-desc .tag-item, [class*="welfare"] span, [class*="tag"]')
                    welfare = ','.join([(await w.inner_text()).strip() for w in welfare_els[:6] if (await w.inner_text()).strip()])

                    raw = {
                        'name': name, 'salary_text': salary_text, 'company': company,
                        'education': education, 'experience': experience,
                        'region': region or city, 'industry': industry,
                        'scale': scale, 'skill': ','.join(skills),
                        'welfare': welfare, 'city': city, 'type': name,
                    }

                    job = clean_job(raw, data_source='boss_zhipin')
                    if job:
                        jobs.append(job)
                        new_on_page += 1

                except Exception as e:
                    continue

            logger.info(f'  [{city}] {keyword} p{pn}: {new_on_page} new (total: {len(jobs)})')

            if len(cards) < 10:
                break

        except PWTimeout:
            logger.warning(f'  [{city}] {keyword} p{pn}: timeout')
            break
        except Exception as e:
            logger.error(f'  [{city}] {keyword} p{pn}: {e}')
            break

    return jobs


async def scrape_all():
    """主采集循环"""
    # 加载进度
    if PROGRESS_FILE.exists():
        progress = json.loads(PROGRESS_FILE.read_text())
    else:
        progress = {'done': [], 'total_jobs': 0, 'jobs': []}

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=['--no-sandbox', '--disable-dev-shm-usage']
        )
        context = await browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            locale='zh-CN',
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
        )
        page = await context.new_page()

        for city, code in CITIES.items():
            for kw in KEYWORDS:
                task_key = f'{city}|{kw}'
                if task_key in progress['done']:
                    continue

                logger.info(f'\n>>> {city} / {kw} <<<')
                try:
                    jobs = await scrape_job_cards(page, city, kw)
                    progress['jobs'].extend(jobs)
                    progress['total_jobs'] += len(jobs)
                    progress['done'].append(task_key)

                    # 保存进度
                    PROGRESS_FILE.write_text(json.dumps({
                        'done': progress['done'],
                        'total_jobs': progress['total_jobs'],
                        'last': datetime.now().isoformat(),
                    }, ensure_ascii=False))

                    # 同时写数据库
                    try:
                        import pymysql
                        conn = pymysql.connect(host='127.0.0.1', user='root', password='', database='db_spark_job_b', charset='utf8mb4')
                        cur = conn.cursor()
                        for job in jobs:
                            try:
                                cur.execute('''INSERT INTO employment
                                    (name, region, company, scale, min_salary, max_salary, avg_salary,
                                     education, experience, label, skill, welfare, city, type,
                                     industry_category, industry_sub, data_source, post_time, job_tags)
                                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                                    (job['name'], job.get('region', city), job['company'], job.get('scale', ''),
                                     job['min_salary'], job['max_salary'], job['avg_salary'],
                                     job['education'], job['experience'], job.get('label', ''),
                                     job.get('skill', ''), job.get('welfare', ''), job['city'], job.get('type', ''),
                                     job.get('industry_category', ''), job.get('industry_sub', ''),
                                     'boss_zhipin_live', datetime.now().date().isoformat(), job.get('job_tags', '')))
                            except:
                                continue
                        conn.commit()
                        conn.close()
                    except Exception as e:
                        logger.warning(f'DB write error: {e}')

                except Exception as e:
                    logger.error(f'{city}/{kw}: {e}')

                # 关键：关键词间长延迟
                delay = random.uniform(8, 15)
                logger.info(f'  sleeping {delay:.1f}s...')
                await asyncio.sleep(delay)

        await browser.close()

    logger.info(f'\n=== DONE: {progress["total_jobs"]} jobs ===')
    return progress['jobs']


if __name__ == '__main__':
    import sys
    asyncio.run(scrape_all())
