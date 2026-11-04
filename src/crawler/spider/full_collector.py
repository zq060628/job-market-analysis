"""
全量采集器 — 扩展关键词 + T1+T2 全部城市
==========================================
使用浏览器 API 监听方案，覆盖：
  - T1: 4 城 × 30 关键词（从 120 行业关键词中选取）
  - T2: 22 城 × 15 关键词
  - 每关键词 5 页 × 每页 ~15-30 条

输出: t1_full_jobs.csv, t2_full_jobs.csv
"""
import csv, json, os, time, random, logging, argparse
from urllib.parse import quote

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CHROME_USER_DATA = os.path.expandvars(r'%LOCALAPPDATA%\Google\Chrome\User Data')
CHROME_PATH = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
# CHROME_PATH = r'C:\Program Files\Google\Chrome\Application\chrome.exe'  # fallback

T1_CITIES = [('北京','101010100'),('上海','101020100'),('深圳','101280600'),('广州','101280100')]
T2_CITIES = [
    ('杭州','101210100'),('苏州','101190400'),('成都','101270100'),('武汉','101200100'),
    ('南京','101190100'),('重庆','101040100'),('天津','101030100'),('西安','101110100'),
    ('长沙','101250100'),('青岛','101120200'),('郑州','101180100'),('东莞','101281600'),
    ('宁波','101210400'),('合肥','101220100'),('佛山','101280800'),('无锡','101190200'),
    ('厦门','101230200'),('福州','101230100'),('沈阳','101070100'),('济南','101120100'),
    ('昆明','101290100'),('大连','101070200'),
]

# 40 keywords for T1 (maximum coverage)
T1_KW = [
    'Java开发','前端开发','Python开发','数据分析','产品经理',
    '测试工程师','算法工程师','运维工程师','C++开发','架构师',
    '销售','会计','人力资源','行政专员','市场营销',
    '新媒体运营','电商运营','人工智能','区块链','物联网',
    '电气工程师','机械工程师','土木工程师','建筑设计师','护士',
    '教师','金融分析师','投资经理','采购专员','物流专员',
    '客服专员','质量管理','安全工程师','网络工程师','UI设计',
    '法务','翻译','编辑','研究员','项目经理',
]

# 20 keywords for T2 (better coverage)
T2_KW = [
    'Java开发','前端开发','Python开发','数据分析','产品经理',
    '测试工程师','算法工程师','运维工程师','C++开发',
    '销售','会计','人力资源','行政专员','市场营销',
    '新媒体运营','电商运营','电气工程师','机械工程师',
    '金融分析师','采购专员',
]

CSV_HEADERS = ['job_name','job_place','job_company','job_scale','job_salary',
    'job_education','job_experience','job_label','job_skill','job_welfare',
    'city','type','industry_category','industry_sub','data_source']


class FullCollector:
    def __init__(self, max_pages=5):
        self.max_pages = max_pages
        self.page = None

    def start_browser(self):
        from DrissionPage import ChromiumPage, ChromiumOptions
        co = ChromiumOptions()
        co.set_browser_path(CHROME_PATH)
        co.auto_port()
        self.page = ChromiumPage(addr_or_opts=co)

        # Bypass security check first
        self.page.get('https://www.zhipin.com/?_security_check=1')
        time.sleep(8)
        if 'security_check=2' in self.page.url or 'security_check=1' in self.page.url:
            logger.info('[Browser] Security check passed')

        self.page.listen.start('joblist.json')
        logger.info('[Browser] Ready')

    def collect(self, city_name, city_code, keyword):
        # Only page 1 (BOSS caps non-VIP at 15 jobs, no pagination available)
        safe_kw = quote(keyword)
        url = f'https://www.zhipin.com/web/geek/job?city={city_code}&query={safe_kw}'

        try: self.page.listen.clear()
        except: pass

        self.page.get(url)

        total_count, jobs = 0, []
        for _ in range(6):  # Try for up to 12 seconds
            try:
                resp = self.page.listen.wait(timeout=2)
                if resp and resp.response.body:
                    data = json.loads(resp.response.body) if isinstance(resp.response.body, str) else resp.response.body
                    if data.get('code') == 0:
                        zp = data.get('zpData', {})
                        jobs = zp.get('jobList', [])
                        total_count = zp.get('resCount', 0)
                        if jobs: break
                    elif data.get('code') in (31,32,35): break
            except: pass
            time.sleep(1.5)

        if not jobs:
            # Retry once with longer wait
            time.sleep(4)
            try:
                resp = self.page.listen.wait(timeout=8)
                if resp and resp.response.body:
                    data = json.loads(resp.response.body) if isinstance(resp.response.body, str) else resp.response.body
                    if data.get('code') == 0:
                        zp = data.get('zpData', {})
                        jobs = zp.get('jobList', [])
                        total_count = zp.get('resCount', 0)
            except: pass

        if '403' in self.page.url:
            logger.warning('  403 detected')

        return total_count, jobs

    def parse(self, jobs, city_name, keyword):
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

    def close(self):
        if self.page:
            try: self.page.listen.stop()
            except: pass
            try: self.page.quit()
            except: pass


def run_tier(tier_label, cities, keywords, max_pages):
    output = os.path.join(SCRIPT_DIR, f'{tier_label}_full_jobs.csv')
    progress_file = os.path.join(SCRIPT_DIR, f'{tier_label}_full_progress.json')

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

    logger.info(f'{"="*60}')
    logger.info(f'{tier_label.upper()}: {len(cities)}cities x {len(keywords)}kw x {max_pages}pages')
    logger.info(f'{"="*60}')

    collector = FullCollector(max_pages=max_pages)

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
                if progress.get(pk) and progress[pk] > 0: continue

                # Try to collect, restart browser if it crashes
                for browser_attempt in range(3):
                    try:
                        total_count, jobs = collector.collect(city_name, city_code, keyword)
                        if jobs:
                            rows = collector.parse(jobs, city_name, keyword)
                            save_csv(rows)
                            city_jobs += len(jobs)
                            progress[pk] = len(jobs)
                            logger.info(f'  [{keyword}] {len(jobs)} jobs | city={city_jobs} | all={total}')
                        else:
                            progress[pk] = 0
                        break  # Success (even if 0 jobs)
                    except Exception as e:
                        logger.warning(f'  [{keyword}] Browser error: {e}')
                        if browser_attempt < 2:
                            logger.info('  Restarting browser...')
                            time.sleep(5)
                            try: collector.close()
                            except: pass
                            try: collector.start_browser()
                            except: pass
                            time.sleep(3)
                        else:
                            progress[pk] = -1
                            logger.error(f'  [{keyword}] Failed after 3 attempts')

                with open(progress_file, 'w') as f:
                    json.dump(progress, f, ensure_ascii=False, indent=2)
                time.sleep(random.uniform(1, 2.5))

            progress[ck] = city_jobs
            with open(progress_file, 'w') as f:
                json.dump(progress, f, ensure_ascii=False, indent=2)
            logger.info(f'{city_name} DONE: {city_jobs} | TOTAL: {total}')

            city_names = [c[0] for c in cities]
            if city_name != city_names[-1]:
                time.sleep(random.uniform(3, 6))

    except KeyboardInterrupt:
        logger.info('Interrupted')
    finally:
        collector.close()

    logger.info(f'{tier_label.upper()} FINAL: {total} jobs')
    return total


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--tier', choices=['t1','t2','all'], default='all')
    parser.add_argument('--pages', type=int, default=5)
    args = parser.parse_args()

    if args.tier in ('t1', 'all'):
        run_tier('t1', T1_CITIES, T1_KW, args.pages)
    if args.tier in ('t2', 'all'):
        run_tier('t2', T2_CITIES, T2_KW, max(3, args.pages - 1))


if __name__ == '__main__':
    main()
