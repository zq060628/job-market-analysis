"""
51job 浏览器爬虫 — DrissionPage 直接抓取搜索结果页
===================================================
绕过 WAF：用真实 Chrome 浏览器访问 51job 搜索页，
从渲染后的 HTML 中提取岗位数据。

用法:
  python spider_51job_browser.py --cities 北京 上海 --keywords "Java" "Python"
  python spider_51job_browser.py --tier t1 --pages 3
"""
import csv, json, os, time, random, logging, argparse, re

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

CITY_CODE_51JOB = {
    '北京': '010000', '上海': '020000', '广州': '030200', '深圳': '040000',
    '杭州': '080200', '苏州': '070300', '成都': '090200', '武汉': '180200',
    '南京': '070200', '西安': '110200', '长沙': '190200', '青岛': '120300',
    '郑州': '170200', '东莞': '030800', '宁波': '080300', '合肥': '150200',
    '佛山': '030500', '无锡': '070400', '厦门': '110300', '福州': '110100',
    '沈阳': '060200', '济南': '120100', '昆明': '210200', '大连': '060300',
    '天津': '050000', '重庆': '060000',
}

T1_CITIES = ['北京', '上海', '深圳', '广州']
T2_CITIES = ['杭州', '苏州', '成都', '武汉', '南京', '重庆', '天津',
             '西安', '长沙', '青岛', '郑州', '东莞', '宁波', '合肥',
             '佛山', '无锡', '厦门', '福州', '沈阳', '济南', '昆明', '大连']

KEYWORDS = ['Java开发', '前端开发', 'Python开发', '数据分析', '产品经理',
            '测试工程师', '销售', '会计', '新媒体运营', '机械工程师']

CSV_HEADERS = ['job_name','job_place','job_company','job_scale','job_salary',
    'job_education','job_experience','job_label','job_skill','job_welfare',
    'city','type','industry_category','industry_sub','data_source']

OUTPUT = os.path.join(SCRIPT_DIR, '51job_jobs.csv')
PROGRESS_FILE = os.path.join(SCRIPT_DIR, '51job_browser_progress.json')


class Browser51Job:
    """用 Chrome 浏览器直接抓取 51job 搜索结果"""

    def __init__(self):
        self.page = None

    def start(self):
        from DrissionPage import ChromiumPage, ChromiumOptions
        co = ChromiumOptions()
        co.set_browser_path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
        co.set_argument('--disable-blink-features=AutomationControlled')
        co.set_argument('--no-sandbox')
        co.auto_port()
        self.page = ChromiumPage(addr_or_opts=co)
        logger.info('[51job Browser] Started')

    def search(self, city_name, keyword, max_pages=3):
        """搜索并提取岗位数据"""
        city_code = CITY_CODE_51JOB.get(city_name, '010000')
        all_rows = []

        for page in range(1, max_pages + 1):
            url = f'https://we.51job.com/pc/search?keyword={keyword}&location={city_code}&page={page}'
            logger.info(f'  [51job] Page {page}: {url[:100]}')

            try:
                self.page.get(url)
                time.sleep(random.uniform(5, 8))  # Wait for page render

                # Check for WAF/block
                html = self.page.html
                if 'aliyun_waf' in html.lower() or 'security' in html.lower():
                    logger.warning(f'  [51job] WAF detected, waiting...')
                    time.sleep(15)
                    self.page.get(url)
                    time.sleep(8)
                    html = self.page.html

                # Try to extract job data from the page
                # 51job renders job cards with class names containing 'joblist' or 'job-card'
                jobs = self._extract_jobs_from_html(html, city_name, keyword, page)

                if not jobs:
                    # Try alternative: wait for dynamic content
                    logger.info(f'  [51job] Waiting for dynamic content...')
                    time.sleep(5)
                    html = self.page.html
                    jobs = self._extract_jobs_from_html(html, city_name, keyword, page)

                if jobs:
                    all_rows.extend(jobs)
                    logger.info(f'  [51job] Page {page}: {len(jobs)} jobs')
                else:
                    logger.info(f'  [51job] Page {page}: no jobs found')
                    break

            except Exception as e:
                logger.error(f'  [51job] Page {page} error: {e}')
                break

            if page < max_pages:
                time.sleep(random.uniform(3, 6))

        return all_rows

    def _extract_jobs_from_html(self, html, city_name, keyword, page):
        """从 HTML 中提取岗位信息"""
        rows = []

        # Pattern 1: Look for JSON data in script tags (51job often embeds data)
        import re as regex
        # Try to find __INITIAL_STATE__ or similar JSON blobs
        json_patterns = [
            r'window\.__INITIAL_STATE__\s*=\s*({.*?});\s*</script>',
            r'window\.__NUXT__\s*=\s*({.*?});\s*</script>',
            r'<script[^>]*id="__NEXT_DATA__"[^>]*>\s*({.*?})\s*</script>',
        ]

        for pattern in json_patterns:
            match = regex.search(pattern, html, regex.DOTALL)
            if match:
                try:
                    data = json.loads(match.group(1))
                    # Try to navigate the data structure
                    jobs_data = self._find_jobs_in_json(data)
                    if jobs_data:
                        for j in jobs_data:
                            rows.append(self._parse_job_json(j, city_name, keyword))
                        return rows
                except:
                    pass

        # Pattern 2: Parse HTML job cards directly
        # Look for job items using regex on common patterns
        job_card_pattern = r'class="[^"]*job[^"]*"[^>]*>.*?class="[^"]*title[^"]*"[^>]*>\s*<a[^>]*>\s*(.*?)\s*</a>'
        title_matches = regex.findall(job_card_pattern, html, regex.DOTALL | regex.IGNORECASE)
        if title_matches:
            logger.info(f'  [51job] Found {len(title_matches)} title matches in HTML')

        # Pattern 3: Try to find embedded job data in other formats
        data_pattern = r'"engine_jds"\s*:\s*(\[.*?\])'
        jd_match = regex.search(data_pattern, html, regex.DOTALL)
        if jd_match:
            try:
                jds = json.loads(jd_match.group(1))
                for jd in jds:
                    rows.append([
                        jd.get('job_name', jd.get('title', '')),
                        jd.get('workarea', jd.get('district', '')),
                        jd.get('company_name', jd.get('co_name', '')),
                        jd.get('company_size', jd.get('scale', '')),
                        jd.get('providesalary_text', jd.get('salary', '')),
                        jd.get('degree', jd.get('education', '')),
                        jd.get('workyear', jd.get('experience', '')),
                        jd.get('job_tags', ''),
                        jd.get('skills', ''),
                        jd.get('welfare', ''),
                        jd.get('city', city_name),
                        keyword, '', '', '前程无忧(51job)'
                    ])
                return rows
            except:
                pass

        return rows

    def _find_jobs_in_json(self, data, depth=0):
        """Recursively search for job list in JSON data"""
        if depth > 10:
            return None
        if isinstance(data, list) and len(data) > 0:
            if isinstance(data[0], dict) and ('jobName' in data[0] or 'job_name' in data[0] or 'title' in data[0]):
                return data
            # Try first few items
            for item in data[:3]:
                result = self._find_jobs_in_json(item, depth + 1)
                if result:
                    return result
        elif isinstance(data, dict):
            # Look for common job list keys
            for key in ['jobList', 'items', 'list', 'result', 'data', 'jobs', 'engine_jds']:
                if key in data:
                    result = self._find_jobs_in_json(data[key], depth + 1)
                    if result:
                        return result
            # Search all values
            for key, value in data.items():
                if key in ['total', 'count', 'pageSize']:
                    continue
                result = self._find_jobs_in_json(value, depth + 1)
                if result:
                    return result
        return None

    def _parse_job_json(self, j, city_name, keyword):
        return [
            j.get('jobName', j.get('job_name', j.get('title', ''))),
            j.get('areaDistrict', j.get('workArea', j.get('district', ''))),
            j.get('brandName', j.get('companyName', j.get('company_name', j.get('coName', '')))),
            j.get('brandScaleName', j.get('companySize', j.get('scale', ''))),
            j.get('salaryDesc', j.get('providesalaryText', j.get('salary', ''))),
            j.get('jobDegree', j.get('degree', j.get('education', ''))),
            j.get('jobExperience', j.get('workYear', j.get('experience', ''))),
            ','.join(j.get('jobLabels', j.get('tags', []))) if isinstance(j.get('jobLabels', j.get('tags', [])), list) else j.get('jobLabels', ''),
            ','.join(j.get('skills', [])) if isinstance(j.get('skills', []), list) else '',
            ','.join(j.get('welfareList', j.get('welfare', []))) if isinstance(j.get('welfareList', j.get('welfare', [])), list) else '',
            j.get('cityName', city_name), keyword, '', '', '前程无忧(51job)'
        ]

    def close(self):
        if self.page:
            try: self.page.quit()
            except: pass


def main():
    parser = argparse.ArgumentParser(description='51job Browser Scraper')
    parser.add_argument('--tier', choices=['t1', 't2', 'all'], default='t1')
    parser.add_argument('--cities', nargs='*')
    parser.add_argument('--keywords', nargs='*')
    parser.add_argument('--pages', type=int, default=3)
    args = parser.parse_args()

    cities = args.cities or (T1_CITIES if args.tier == 't1' else T2_CITIES if args.tier == 't2' else T1_CITIES + T2_CITIES)
    keywords = args.keywords or KEYWORDS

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

    browser = Browser51Job()

    try:
        browser.start()

        for city_name in cities:
            for keyword in keywords:
                pk = f'{city_name}|{keyword}'
                if progress.get(pk): continue

                logger.info(f'[{city_name}] {keyword}')
                rows = browser.search(city_name, keyword, args.pages)
                if rows:
                    save_csv(rows)
                    progress[pk] = len(rows)
                    logger.info(f'  OK: {len(rows)} jobs | total={total}')
                else:
                    progress[pk] = 0
                    logger.info(f'  No data')

                with open(PROGRESS_FILE, 'w') as f:
                    json.dump(progress, f, ensure_ascii=False, indent=2)

                time.sleep(random.uniform(5, 10))

    except KeyboardInterrupt:
        logger.info('Interrupted')
    finally:
        browser.close()

    logger.info(f'51job DONE: {total} jobs')

if __name__ == '__main__':
    main()
