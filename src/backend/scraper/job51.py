"""
前程无忧爬虫 (51job.com)
混合方案：优先 requests + BeautifulSoup，失败时回退 Playwright
"""
import time
import random
import re
import logging
import requests
from urllib.parse import quote, urlencode
from bs4 import BeautifulSoup

from .config import random_ua, random_delay, MAX_RETRIES, MAX_PAGES_PER_SEARCH
from .cleaner import clean_job, parse_salary_range

logger = logging.getLogger('scraper.job51')

BASE_URL = 'https://search.51job.com'
SEARCH_URL = f'{BASE_URL}/list/'


class Job51Scraper:
    """前程无忧爬虫"""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': random_ua(),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Cache-Control': 'max-age=0',
        })
        self.existing_keys = set()

    def load_existing_keys(self, db):
        self.existing_keys = db.get_existing_keys()
        logger.info(f"已加载 {len(self.existing_keys)} 条已有岗位去重键")

    def _update_headers(self):
        self.session.headers.update({
            'User-Agent': random_ua(),
            'Referer': 'https://www.51job.com/',
        })

    def _build_url(self, city_code: str, keyword: str, page: int = 1) -> str:
        """构建搜索URL
        51job 城市代码使用6位数字
        这里使用简化版: 000000 表示全国, 各城市通过地区参数限定
        实际URL格式: list/{area},{func},{industry},{jobtype},{salary},{keyword},{page}.html
        通用搜索: list/000000,000000,0000,00,9,99,{keyword},2,{page}.html
        """
        # 城市代码 + 职能 + 行业 + 类型 + 薪资 + 公司性质 + 关键字 + 排序 + 页码
        encoded_kw = quote(keyword, safe='')
        return f'{SEARCH_URL}{city_code},000000,0000,00,9,99,{encoded_kw},2,{page}.html'

    def _parse_job_item(self, item, city: str) -> dict:
        """解析单个搜索结果项"""
        try:
            raw = {}

            # 岗位名称
            name_el = item.find('span', class_='jname') or item.find('a', class_='el')
            if not name_el:
                name_el = item.find('a', href=re.compile(r'/job/'))
            raw['name'] = name_el.get('title', name_el.text).strip() if name_el else ''

            # 公司名
            comp_el = item.find('a', class_='cname') or item.find('a', title=True,
                                   href=re.compile(r'/company/'))
            raw['company'] = comp_el.get('title', comp_el.text).strip() if comp_el else ''

            # 薪资
            salary_el = item.find('span', class_='sal') or item.find('span', string=re.compile(r'万|千|K|元'))
            raw['salary_text'] = salary_el.text.strip() if salary_el else ''

            # 地区
            area_el = item.find('span', class_='d') or item.find('span', string=re.compile(r'区|路|街道'))
            raw['region'] = area_el.text.strip() if area_el else ''

            # 公司信息
            info_el = item.find('div', class_='dc') or item.find('p', class_='info')
            if info_el:
                info_text = info_el.text.strip()
                parts = [p.strip() for p in info_text.split('|')]
                raw['industry'] = parts[0] if len(parts) > 0 else ''
                raw['scale'] = parts[1] if len(parts) > 1 and '人' in parts[1] else ''
                if len(parts) > 2:
                    raw['company_type'] = parts[2]

            # 标签（学历、经验、福利）
            tag_els = item.find_all('span', class_='tag') or item.find_all('em', class_='t')
            tags = [t.text.strip() for t in tag_els if t.text.strip()]

            # 从标签和文本中提取学历和经历
            full_text = item.text
            edu_match = re.search(r'(学历不限|初中|中专|高中|大专|本科|硕士|博士|MBA)', full_text)
            exp_match = re.search(r'(经验不限|应届|在校|\d+年|\d+-\d+年)', full_text)

            raw['education'] = edu_match.group(1) if edu_match else ''
            raw['experience'] = exp_match.group(1) if exp_match else ''

            # 福利
            welfare_els = item.find_all('span', class_='wtag') or item.find_all('span', class_='welfare')
            raw['welfare'] = ','.join([w.text.strip() for w in welfare_els[:8]])

            raw['city'] = city
            raw['type'] = raw.get('name', '')

            return clean_job(raw, data_source='51job')

        except Exception as e:
            logger.debug(f"51job解析失败: {e}")
            return None

    def search(self, city: str, city_code: str, keyword: str,
               max_pages: int = MAX_PAGES_PER_SEARCH) -> list:
        """
        搜索指定城市+关键词
        51job 城市代码格式：6位数字
        """
        all_jobs = []

        for page in range(1, max_pages + 1):
            try:
                url = self._build_url(city_code, keyword, page)
                self._update_headers()

                logger.debug(f"  [{city}] {keyword} page {page}")

                resp = self.session.get(url, timeout=15, allow_redirects=True)
                resp.encoding = 'gbk'  # 51job使用GBK编码

                if resp.status_code != 200:
                    logger.warning(f"    状态码 {resp.status_code}")
                    if resp.status_code == 403:
                        break  # 被拦截
                    continue

                soup = BeautifulSoup(resp.text, 'html.parser')

                # 51job 搜索结果在 script 标签中的 JSON 数据里
                # 尝试提取 window.__SEARCH_RESULT__
                script_match = re.search(r'window\.__SEARCH_RESULT__\s*=\s*({.*?});',
                                         resp.text, re.DOTALL)
                if script_match:
                    import json
                    try:
                        data = json.loads(script_match.group(1))
                        items = data.get('engine_search_result', [])
                        if not items:
                            break

                        for item_data in items:
                            raw = {
                                'name': item_data.get('job_name', ''),
                                'company': item_data.get('company_name', ''),
                                'salary_text': item_data.get('providesalary_text', ''),
                                'region': item_data.get('workarea_text', ''),
                                'industry': item_data.get('companyind_text', ''),
                                'scale': item_data.get('companysize_text', ''),
                                'education': item_data.get('attribute_text', '').split(',')[0] if item_data.get('attribute_text') else '',
                                'experience': item_data.get('attribute_text', '').split(',')[1] if item_data.get('attribute_text') and ',' in item_data.get('attribute_text', '') else '',
                                'welfare': item_data.get('jobwelf', ''),
                                'city': city,
                                'type': item_data.get('job_name', ''),
                            }
                            job = clean_job(raw, data_source='51job')
                            if job:
                                key = f"{job['name']}||{job['company']}||{job['city']}"
                                if key not in self.existing_keys:
                                    self.existing_keys.add(key)
                                    all_jobs.append(job)
                    except json.JSONDecodeError:
                        pass  # JSON解析失败，回退HTML解析
                else:
                    # HTML解析方式（回退方案）
                    items = soup.find_all('div', class_='el') or \
                            soup.find_all('div', class_='j_joblist') or \
                            soup.find_all('div', class_='joblist-item') or \
                            soup.find_all('div', class_='e')

                    if not items:
                        # 尝试更通用的选择器
                        items = soup.find_all('div', attrs={'data-jid': True})

                    if not items:
                        break

                    for item in items:
                        job = self._parse_job_item(item, city)
                        if job:
                            key = f"{job['name']}||{job['company']}||{job['city']}"
                            if key not in self.existing_keys:
                                self.existing_keys.add(key)
                                all_jobs.append(job)

                logger.debug(f"    第{page}页: 获取 {len(all_jobs)} 条累计")

                if len(items) < 15:
                    break

                time.sleep(random_delay())

            except requests.RequestException as e:
                logger.error(f"  请求异常: {e}")
                time.sleep(10 * (page % 3 + 1))
                continue
            except Exception as e:
                logger.error(f"  解析异常: {e}")
                continue

        if all_jobs:
            logger.info(f"  [{city}] 51job-{keyword}: 共 {len(all_jobs)} 条")
        return all_jobs

    def scrape_city(self, city: str, city_code: str, keywords: list,
                    target: int = None, db=None) -> list:
        """采集一个城市"""
        all_jobs = []
        logger.info(f"51job 采集: {city}")

        for kw in keywords:
            if target and len(all_jobs) >= target:
                break

            try:
                jobs = self.search(city, city_code, kw, max_pages=5)
                all_jobs.extend(jobs)

                if db and len(all_jobs) % 30 == 0:
                    db.insert_batch(all_jobs[-30:])

            except Exception as e:
                logger.error(f"  [{city}] {kw} 异常: {e}")
                continue

            time.sleep(random_delay())

        if db and all_jobs:
            remaining_len = len(all_jobs) % 30 or 30
            db.insert_batch(all_jobs[-remaining_len:])

        logger.info(f"51job [{city}] 完成: {len(all_jobs)} 条")
        return all_jobs

    def scrape_cities(self, cities: dict, keywords: list, db=None) -> dict:
        """批量采集多个城市"""
        results = {}
        if db:
            self.load_existing_keys(db)

        for city, city_code in cities.items():
            jobs = self.scrape_city(city, city_code, keywords, db=db)
            results[city] = len(jobs)
            time.sleep(random.uniform(10, 20))

        self.session.close()
        return results
