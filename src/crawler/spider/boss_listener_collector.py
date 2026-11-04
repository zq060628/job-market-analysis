"""
BOSS 直聘 浏览器监听采集器 — 最终可用版
==========================================
原理：
  1. 打开 Chrome（使用用户配置文件，自动通过安全验证）
  2. DrissionPage 监听浏览器内 API 请求 (joblist.json)
  3. 导航搜索页 → 自动捕获 API 响应 → 提取岗位数据
  4. 翻页 → 继续捕获 → 直到无数据

优势：
  - 无需 Cookie 管理（浏览器自带）
  - 安全验证自动通过（用户 Chrome 配置文件）
  - 稳定可靠（浏览器 TLS 会话保持一致）

用法:
  python boss_listener_collector.py --tier t1 --pages 5
  python boss_listener_collector.py --tier t2 --pages 4
  python boss_listener_collector.py --tier all
"""
import csv, json, os, time, random, logging, argparse
from urllib.parse import quote

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CHROME_USER_DATA = os.path.expandvars(r'%LOCALAPPDATA%\Google\Chrome\User Data')
CHROME_PATH = r'C:\Program Files\Google\Chrome\Application\chrome.exe'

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


class BossListenerCollector:
    """浏览器 API 监听采集器"""

    def __init__(self, max_pages=5, output='jobs.csv', progress_file='progress.json'):
        self.max_pages = max_pages
        self.output = output
        self.progress_file = progress_file
        self.page = None
        self.total = 0

    def start_browser(self):
        from DrissionPage import ChromiumPage, ChromiumOptions
        co = ChromiumOptions()
        co.set_browser_path(CHROME_PATH)
        co.set_argument(f'--user-data-dir={CHROME_USER_DATA}')
        co.set_argument('--profile-directory=Default')
        co.set_argument('--disable-blink-features=AutomationControlled')
        co.set_argument('--no-sandbox')
        co.auto_port()

        self.page = ChromiumPage(addr_or_opts=co)
        logger.info('[Browser] Started with user profile')

        # Start API listener
        self.page.listen.start('joblist.json')

    def collect_keyword(self, city_name, city_code, keyword):
        """采集一个城市+关键词的所有页面"""
        all_jobs = []
        total_count = 0
        safe_kw = quote(keyword)

        for pg in range(1, self.max_pages + 1):
            url = f'https://www.zhipin.com/web/geek/job?city={city_code}&query={safe_kw}'
            if pg > 1:
                url += f'&page={pg}'

            self.page.get(url)

            # Wait for API response
            try:
                resp = self.page.listen.wait(timeout=15 if pg == 1 else 10)
                if resp:
                    body = resp.response.body
                    data = json.loads(body) if isinstance(body, str) else body

                    if data.get('code') == 0:
                        zp = data.get('zpData', {})
                        jobs = zp.get('jobList', [])

                        if pg == 1:
                            total_count = zp.get('resCount', 0)

                        if not jobs:
                            break

                        all_jobs.extend(jobs)
                        logger.debug(f'  p{pg}: +{len(jobs)} jobs')
                    else:
                        logger.debug(f'  p{pg}: API code={data.get("code")}')
                        break
                else:
                    # No response captured - might be first page loading
                    if pg == 1:
                        logger.debug('  p1: no API response captured, waiting...')
                        time.sleep(5)
                        # Retry capture
                        try:
                            resp = self.page.listen.wait(timeout=5)
                            if resp:
                                body = resp.response.body
                                data = json.loads(body) if isinstance(body, str) else body
                                if data.get('code') == 0:
                                    zp = data.get('zpData', {})
                                    jobs = zp.get('jobList', [])
                                    total_count = zp.get('resCount', 0)
                                    if jobs:
                                        all_jobs.extend(jobs)
                                        logger.debug(f'  p1 (retry): +{len(jobs)} jobs')
                        except:
                            pass
                    else:
                        break
            except Exception as e:
                logger.debug(f'  p{pg}: {e}')
                break

            # Check for security page
            if '403' in self.page.url or 'verify' in self.page.url:
                logger.warning(f'  Security page detected at page {pg}')
                time.sleep(15)
                # Retry the page
                self.page.get(url)
                try:
                    resp = self.page.listen.wait(timeout=10)
                    if resp:
                        body = resp.response.body
                        data = json.loads(body) if isinstance(body, str) else body
                        if data.get('code') == 0:
                            zp = data.get('zpData', {})
                            jobs = zp.get('jobList', [])
                            if jobs:
                                all_jobs.extend(jobs)
                except:
                    pass

            # Page delay
            time.sleep(random.uniform(2, 4))

        return total_count, all_jobs

    def parse_jobs(self, jobs, city_name, keyword):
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

    def save_csv(self, rows):
        if not rows: return
        exists = os.path.isfile(self.output)
        with open(self.output, 'a' if exists else 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f)
            if not exists: w.writerow(CSV_HEADERS)
            w.writerows(rows)
        self.total += len(rows)

    def close(self):
        if self.page:
            try: self.page.listen.stop()
            except: pass
            try: self.page.quit()
            except: pass
            self.page = None


def main():
    parser = argparse.ArgumentParser(description='BOSS Listener Collector')
    parser.add_argument('--tier', choices=['t1','t2','all'], default='t1')
    parser.add_argument('--pages', type=int, default=5)
    args = parser.parse_args()

    if args.tier == 't1':
        groups = [('t1', T1_CITIES, T1_KW, args.pages)]
    elif args.tier == 't2':
        groups = [('t2', T2_CITIES, T2_KW, args.pages)]
    else:
        groups = [('t1', T1_CITIES, T1_KW, args.pages),
                  ('t2', T2_CITIES, T2_KW, max(3, args.pages - 1))]

    for tier_label, cities, keywords, max_pages in groups:
        output = os.path.join(SCRIPT_DIR, f'{tier_label}_listener_jobs.csv')
        progress_file = os.path.join(SCRIPT_DIR, f'{tier_label}_listener_progress.json')

        progress = {}
        if os.path.isfile(progress_file):
            with open(progress_file, 'r') as f: progress = json.load(f)

        logger.info(f'{"="*60}')
        logger.info(f'{tier_label.upper()}: {len(cities)} cities x {len(keywords)} keywords x {max_pages} pages')
        logger.info(f'Output: {output}')
        logger.info(f'{"="*60}')

        collector = BossListenerCollector(
            max_pages=max_pages, output=output, progress_file=progress_file
        )

        try:
            collector.start_browser()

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

                    total_count, jobs = collector.collect_keyword(city_name, city_code, keyword)

                    if jobs:
                        rows = collector.parse_jobs(jobs, city_name, keyword)
                        collector.save_csv(rows)
                        city_jobs += len(jobs)
                        progress[pk] = len(jobs)
                        logger.info(f'  [{keyword}] {len(jobs)} jobs (total={total_count}) | city={city_jobs} | all={collector.total}')
                    else:
                        progress[pk] = 0
                        logger.info(f'  [{keyword}] No data')

                    with open(progress_file, 'w') as f:
                        json.dump(progress, f, ensure_ascii=False, indent=2)

                    # Keyword delay
                    time.sleep(random.uniform(2, 4))

                progress[ck] = city_jobs
                with open(progress_file, 'w') as f:
                    json.dump(progress, f, ensure_ascii=False, indent=2)
                logger.info(f'{city_name} DONE: {city_jobs} | TOTAL: {collector.total}')

                # City delay
                city_names = [c[0] for c in cities]
                if city_name != city_names[-1]:
                    time.sleep(random.uniform(5, 10))

        except KeyboardInterrupt:
            logger.info('Interrupted')
        finally:
            collector.close()

        logger.info(f'{tier_label.upper()} COMPLETE: {collector.total} jobs')

    logger.info('ALL DONE')


if __name__ == '__main__':
    main()
