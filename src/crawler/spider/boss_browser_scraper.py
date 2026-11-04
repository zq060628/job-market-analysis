"""
BOSS直聘 纯浏览器采集器 — 不调用API，直接从页面提取数据
=========================================================
策略：Chrome浏览器 → 搜索页 → 监听API响应 / 解析页面JSON → 提取岗位
优势：安全验证自动通过、无需Cookie管理、稳定可靠
缺点：慢（每页需等待页面加载）

用法:
  python boss_browser_scraper.py --tier t1 --pages 5
"""
import csv, json, os, time, random, logging, argparse, re

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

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


class BossBrowserScraper:
    """纯浏览器抓取 BOSS 岗位数据"""

    def __init__(self, max_pages=5):
        self.page = None
        self.max_pages = max_pages
        self.api_responses = []  # Collected API responses from page loads

    def start(self):
        from DrissionPage import ChromiumPage, ChromiumOptions
        co = ChromiumOptions()
        co.set_browser_path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
        co.set_argument('--disable-blink-features=AutomationControlled')
        co.set_argument('--no-sandbox')
        co.auto_port()
        self.page = ChromiumPage(addr_or_opts=co)
        logger.info('[Browser] Chrome started')

        # Set up API response listener
        try:
            self.page.listen.start('wapi/zpgeek/search/joblist.json')
            logger.info('[Browser] API listener started')
        except Exception as e:
            logger.warning(f'[Browser] Listener setup: {e}')

    def search(self, city_name, city_code, keyword):
        """搜索城市+关键词，返回所有页的岗位"""
        all_jobs = []
        total_count = 0

        for page_num in range(1, self.max_pages + 1):
            from urllib.parse import quote
            safe_kw = quote(keyword)
            url = f'https://www.zhipin.com/web/geek/job?city={city_code}&query={safe_kw}'
            if page_num > 1:
                url += f'&page={page_num}'

            logger.info(f'  Page {page_num}: loading...')
            self.page.get(url)

            # Wait for page to load and API response
            wait_time = random.uniform(4, 7)
            time.sleep(wait_time)

            # Check for security check or error
            current_url = self.page.url
            if 'verify' in current_url or '403' in current_url:
                logger.info(f'  Security page detected, waiting...')
                time.sleep(15)
                self.page.get(url)
                time.sleep(5)

            # Try to get API response from listener
            jobs = self._get_jobs_from_listener()

            if not jobs:
                # Fallback: try to extract from page HTML/embedded data
                jobs = self._get_jobs_from_page_html()

            if jobs:
                all_jobs.extend(jobs)
                if page_num == 1:
                    # Estimate total from API
                    total_count = len(jobs) * 5  # rough estimate
                logger.info(f'  Page {page_num}: {len(jobs)} jobs')

                if len(jobs) < 30:
                    break  # Last page
            else:
                logger.info(f'  Page {page_num}: no jobs found')
                break

            # Page delay
            time.sleep(random.uniform(3, 5))

        return total_count, all_jobs

    def _get_jobs_from_listener(self):
        """从 DrissionPage 监听的 API 响应中提取岗位"""
        try:
            responses = self.page.listen.steps()
            jobs_list = []

            for resp in responses:
                try:
                    body = resp.body
                    if isinstance(body, str):
                        data = json.loads(body)
                    elif isinstance(body, dict):
                        data = body
                    else:
                        continue

                    if data.get('code') == 0:
                        zp = data.get('zpData', {})
                        jobs = zp.get('jobList', [])
                        jobs_list.extend(jobs)
                except:
                    pass

            # Clear processed responses
            self.page.listen.clear()

            return jobs_list
        except Exception as e:
            logger.debug(f'  Listener error: {e}')
            return []

    def _get_jobs_from_page_html(self):
        """从页面 HTML 中提取嵌入的 JSON 数据"""
        try:
            html = self.page.html

            # BOSS embeds job data in __NEXT_DATA__ or similar scripts
            patterns = [
                r'window\.__NEXT_DATA__\s*=\s*({.*?});',
                r'window\.__INITIAL_STATE__\s*=\s*({.*?});',
                r'"jobList"\s*:\s*(\[.*?\])',
                r'"zpData"\s*:\s*(\{.*?\})',
            ]

            for pattern in patterns:
                match = re.search(pattern, html, re.DOTALL)
                if match:
                    try:
                        data_str = match.group(1)
                        data = json.loads(data_str)
                        jobs = self._extract_jobs(data)
                        if jobs:
                            return jobs
                    except:
                        continue

            return []
        except Exception as e:
            logger.debug(f'  HTML parse error: {e}')
            return []

    def _extract_jobs(self, data, depth=0):
        """递归提取岗位列表"""
        if depth > 8:
            return None
        if isinstance(data, list) and len(data) > 0:
            if isinstance(data[0], dict) and ('jobName' in data[0] or 'job_name' in data[0]):
                return data
        elif isinstance(data, dict):
            for key in ['jobList', 'items', 'list', 'result', 'joblist']:
                if key in data:
                    result = self._extract_jobs(data[key], depth + 1)
                    if result:
                        return result
            for key, value in data.items():
                if key in ['total', 'count', 'resCount', 'pageSize']:
                    continue
                result = self._extract_jobs(value, depth + 1)
                if result:
                    return result
        return None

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

    def close(self):
        if self.page:
            try:
                self.page.listen.stop()
            except:
                pass
            try:
                self.page.quit()
            except:
                pass
            self.page = None


def main():
    parser = argparse.ArgumentParser(description='BOSS Browser Scraper')
    parser.add_argument('--tier', choices=['t1','t2'], default='t1')
    parser.add_argument('--pages', type=int, default=5)
    parser.add_argument('--output', type=str, default=None)
    args = parser.parse_args()

    cities = T1_CITIES if args.tier == 't1' else T2_CITIES
    keywords = T1_KEYWORDS if args.tier == 't1' else T2_KEYWORDS
    output = args.output or f'{args.tier}_browser_jobs.csv'
    progress_file = f'{args.tier}_browser_progress.json'

    progress = {}
    if os.path.isfile(progress_file):
        with open(progress_file, 'r') as f:
            progress = json.load(f)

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

    scraper = BossBrowserScraper(max_pages=args.pages)

    try:
        scraper.start()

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

                total_count, jobs = scraper.search(city_name, city_code, keyword)

                if jobs:
                    rows = scraper.parse_jobs(jobs, city_name, keyword)
                    save_csv(rows)
                    city_jobs += len(jobs)
                    progress[pk] = len(jobs)
                    save_progress()
                    logger.info(f'  [{keyword}] {len(jobs)} jobs | city={city_jobs} | total={total}')
                else:
                    progress[pk] = 0
                    save_progress()
                    logger.info(f'  [{keyword}] No results')

                # Keyword delay
                time.sleep(random.uniform(2, 5))

            progress[ck] = city_jobs
            save_progress()
            logger.info(f'{city_name} DONE: {city_jobs} | TOTAL: {total}')

    except KeyboardInterrupt:
        logger.info('Interrupted')
    finally:
        scraper.close()

    logger.info(f'\nCOMPLETE: {total} jobs in {output}')

if __name__ == '__main__':
    main()
