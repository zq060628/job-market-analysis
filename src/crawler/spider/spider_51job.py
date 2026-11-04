"""
51job（前程无忧）爬虫 — API 直连版本
====================================
使用 51job 搜索 API 获取招聘数据，支持城市+关键词搜索。

特性：
  - 直接调用 51job PC 搜索 API (JSON 返回)
  - 支持城市代码映射
  - 断点续爬
  - 与 BOSS 数据格式统一输出

用法:
  python spider_51job.py --cities 北京 上海 深圳 --keywords "Java" "Python"
  python spider_51job.py --tier t1 --pages 5
  python spider_51job.py --tier t2 --pages 3
  python spider_51job.py --tier all --pages 5
"""

import csv
import json
import os
import sys
import time
import random
import logging
import argparse
import re
from urllib.parse import quote

import requests

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# ============================================================
# 51job 城市代码映射
# ============================================================
CITY_51JOB = {
    '北京': '010000', '上海': '020000', '广州': '030200', '深圳': '040000',
    '天津': '050000', '重庆': '060000',
    '杭州': '080200', '苏州': '070300', '成都': '090200', '武汉': '180200',
    '南京': '070200', '西安': '110200', '长沙': '190200', '青岛': '120300',
    '郑州': '170200', '东莞': '030800', '宁波': '080300', '合肥': '150200',
    '佛山': '030500', '无锡': '070400', '厦门': '110300', '福州': '110100',
    '沈阳': '060200', '济南': '120100', '昆明': '210200', '大连': '060300',
    '哈尔滨': '050200', '长春': '050300', '石家庄': '130100', '太原': '130200',
    '南昌': '140200', '南宁': '200200', '贵阳': '210300', '海口': '220200',
    '兰州': '230200', '西宁': '240100', '银川': '250200', '乌鲁木齐': '260200',
    '呼和浩特': '130400', '拉萨': '270200',
    # 二级城市
    '珠海': '030600', '惠州': '030700', '中山': '030900', '汕头': '031000',
    '温州': '080400', '嘉兴': '080500', '湖州': '080600', '绍兴': '080700',
    '金华': '080800', '台州': '080900', '泉州': '110400', '烟台': '120500',
    '潍坊': '120600', '威海': '121000', '淄博': '120400', '济宁': '120800',
    '临沂': '121100', '泰安': '120900', '聊城': '121200',
    '洛阳': '170300', '南阳': '170600', '新乡': '170400',
    '宜昌': '180300', '襄阳': '180400',
    '株洲': '190500', '湘潭': '190400', '衡阳': '190600', '岳阳': '190700',
    '绵阳': '090400', '宜宾': '090600', '南充': '090700', '泸州': '091000',
    '唐山': '130500', '保定': '130600', '张家口': '130700', '廊坊': '131100',
    '秦皇岛': '130900', '邯郸': '130800', '沧州': '131200',
    '常州': '070500', '南通': '070600', '徐州': '070700', '扬州': '070800',
    '镇江': '070900', '盐城': '071000', '淮安': '071100', '泰州': '071200',
    '芜湖': '150300', '蚌埠': '150400', '马鞍山': '150500',
    '九江': '140300', '赣州': '140500',
    '桂林': '200300', '柳州': '200400',
    '遵义': '210400', '曲靖': '210500',
    '三亚': '220300',
    '齐齐哈尔': '050400', '吉林': '050600', '丹东': '060700',
    '咸阳': '110300', '天水': '230300',
}

# ============================================================
# T1/T2 城市分组（用于批量采集）
# ============================================================
T1_CITIES = ['北京', '上海', '深圳', '广州']
T2_CITIES = [
    '杭州', '苏州', '成都', '武汉', '南京', '重庆', '天津',
    '西安', '长沙', '青岛', '郑州', '东莞', '宁波', '合肥',
    '佛山', '无锡', '厦门', '福州', '沈阳', '济南', '昆明', '大连',
]

# ============================================================
# 高覆盖关键词
# ============================================================
HIGH_COVERAGE_KEYWORDS = [
    'Java开发', '前端开发', 'Python开发', '数据分析', '产品经理',
    '算法工程师', '测试工程师', '运维工程师',
    '金融分析师', '投资经理',
    '销售', '会计', '人力资源', '行政专员',
    '新媒体运营', '电商运营', '人工智能',
    '电气工程师', '机械工程师',
]

# ============================================================
# 配置
# ============================================================
API_SEARCH_URL = 'https://we.51job.com/api/job/search-pc'
API_RECOMMEND_URL = 'https://we.51job.com/api/job/recommend-pc'

USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15',
]

CSV_HEADERS = [
    'job_name', 'job_place', 'job_company', 'job_scale', 'job_salary',
    'job_education', 'job_experience', 'job_label', 'job_skill', 'job_welfare',
    'city', 'type', 'industry_category', 'industry_sub', 'data_source'
]

PROGRESS_FILE = '51job_progress.json'


class ProgressTracker:
    """断点续爬进度"""

    def __init__(self, file_path=PROGRESS_FILE):
        self.file_path = file_path
        self.completed = self._load()

    def _load(self):
        if os.path.isfile(self.file_path):
            try:
                with open(self.file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    return set((item['city'], item['keyword']) for item in data.get('completed', []))
            except Exception:
                pass
        return set()

    def save(self):
        data = {
            'completed': [{'city': c, 'keyword': k} for c, k in sorted(self.completed)],
            'count': len(self.completed),
        }
        with open(self.file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def is_done(self, city, keyword):
        return (city, keyword) in self.completed

    def mark_done(self, city, keyword):
        self.completed.add((city, keyword))
        self.save()


class Job51Spider:
    """51job API 爬虫"""

    def __init__(self, cities, keywords=None, output='51job_jobs.csv',
                 max_pages=5, resume=True):
        self.city_list = [c for c in cities if c in CITY_51JOB]
        unknown = [c for c in cities if c not in CITY_51JOB]
        if unknown:
            logger.warning(f'无51job代码的城市: {unknown}')

        self.keywords = keywords or HIGH_COVERAGE_KEYWORDS
        self.output_file = output
        self.max_pages = max_pages
        self.resume_enabled = resume
        self.progress = ProgressTracker() if resume else None
        self.session = None
        self.total = 0
        self.failed_combos = []
        self.city_totals = {}

    def _init_session(self):
        """初始化 requests session"""
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': random.choice(USER_AGENTS),
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
        })

        # 访问首页获取基础 Cookie
        try:
            resp = self.session.get(
                'https://www.51job.com/',
                headers={'User-Agent': random.choice(USER_AGENTS)},
                timeout=15
            )
            logger.debug(f'51job 首页预热: HTTP {resp.status_code}')
        except Exception as e:
            logger.debug(f'51job 首页预热异常: {e}')

        logger.info('[51job] Session 初始化完成')

    def _build_headers(self):
        return {
            'User-Agent': random.choice(USER_AGENTS),
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Content-Type': 'application/json;charset=UTF-8',
            'Origin': 'https://we.51job.com',
            'Referer': 'https://we.51job.com/',
            'Connection': 'keep-alive',
        }

    def search(self, city_name, keyword):
        """搜索城市+关键词"""
        city_code = CITY_51JOB.get(city_name)
        if not city_code:
            return 0, []

        all_jobs = []
        total_count = 0

        for page in range(1, self.max_pages + 1):
            # 51job API 请求体
            payload = {
                'keyword': keyword,
                'keywordType': '0',  # 0=按关键字
                'location': city_code,
                'locationName': city_name,
                'pageNum': str(page),
                'pageSize': '30',
                'workYear': '',
                'degree': '',
                'companyType': '',
                'industry': '',
                'jobArea': '',
                'salary': '',
                'postChannel': '',
                'sortType': '0',  # 0=默认排序
                'order': '0',
            }

            success = False
            for attempt in range(3):
                try:
                    headers = self._build_headers()
                    # 添加随机延迟避免反爬
                    resp = self.session.post(
                        API_SEARCH_URL,
                        json=payload,
                        headers=headers,
                        timeout=20
                    )

                    if resp.status_code == 200:
                        data = resp.json()

                        # 51job API 返回格式: {code: '0', data: {total: N, items: [...]}}
                        if data.get('code') == '0' or data.get('success'):
                            result = data.get('data', data.get('result', {}))
                            items = result.get('items', result.get('list', []))

                            if page == 1:
                                total_count = result.get('total', result.get('totalCount', 0))
                                logger.debug(f'  [{city_name}] {keyword}: 共 {total_count} 条')

                            if not items:
                                success = True
                                break

                            all_jobs.extend(items)
                            success = True

                            if len(items) < 30:
                                break
                            break
                        else:
                            msg = data.get('message', data.get('msg', ''))
                            logger.debug(f'  51job API: {msg} (page={page})')
                            time.sleep(random.uniform(2, 4))
                    elif resp.status_code == 403:
                        logger.debug(f'  403 page={page}')
                        time.sleep(random.uniform(5, 10))
                    elif resp.status_code == 429:
                        logger.debug(f'  429 限流 page={page}')
                        time.sleep(random.uniform(8, 15))
                    else:
                        logger.debug(f'  HTTP {resp.status_code}')
                        time.sleep(random.uniform(2, 4))

                except requests.Timeout:
                    logger.debug(f'  超时 page={page}')
                    time.sleep(random.uniform(3, 5))
                except Exception as e:
                    logger.debug(f'  异常 page={page}: {e}')
                    time.sleep(random.uniform(2, 4))

            if not success:
                break

            # 页间延时
            time.sleep(random.uniform(2.0, 4.0))

        return total_count, all_jobs

    def parse_jobs(self, jobs, city_name, keyword):
        """解析51job数据为统一格式"""
        rows = []
        for j in jobs:
            # 51job 字段名可能有多种变化
            name = (
                j.get('jobName') or j.get('jobTitle') or
                j.get('positionName') or j.get('title') or ''
            )
            company = (
                j.get('companyName') or j.get('company') or
                j.get('coName') or j.get('corpName') or ''
            )
            place = (
                j.get('areaName') or j.get('workArea') or
                j.get('address') or j.get('location') or ''
            )
            salary = (
                j.get('salary') or j.get('providesalaryText') or
                j.get('salaryDesc') or j.get('salary60') or ''
            )
            education = (
                j.get('degreeName') or j.get('education') or
                j.get('degree') or j.get('eduLevel') or ''
            )
            experience = (
                j.get('workYearName') or j.get('workingExp') or
                j.get('workYear') or j.get('experience') or ''
            )
            scale = (
                j.get('companySize') or j.get('coSize') or
                j.get('scale') or j.get('peopleNumber') or ''
            )
            welfare = (
                j.get('welfare') or j.get('welfares') or
                j.get('tags') or ''
            )
            if isinstance(welfare, list):
                welfare = ','.join(welfare)
            # 技能/标签
            labels = j.get('jobTags') or j.get('labels') or ''
            if isinstance(labels, list):
                labels = ','.join(labels)
            skills = j.get('skills') or j.get('skillList') or ''
            if isinstance(skills, list):
                skills = ','.join(skills)

            # 行业
            industry = (
                j.get('industryName') or j.get('industry') or
                j.get('coIndustry') or ''
            )

            rows.append([
                name, place, company, scale, salary,
                education, experience, labels, skills, welfare,
                city_name, keyword, industry, '',
                '前程无忧(51job)',
            ])
        return rows

    def save(self, rows):
        if not rows:
            return
        exists = os.path.isfile(self.output_file)
        with open(self.output_file, 'a' if exists else 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f)
            if not exists:
                writer.writerow(CSV_HEADERS)
            writer.writerows(rows)
        self.total += len(rows)

    def run(self):
        """执行采集"""
        total_combos = len(self.city_list) * len(self.keywords)
        logger.info(f'{"="*60}')
        logger.info(f'[51job] 爬虫启动: {len(self.city_list)} 城市 × {len(self.keywords)} 关键词')
        logger.info(f'[51job] 每关键词最多 {self.max_pages} 页 (max {self.max_pages * 30} 条)')
        logger.info(f'[51job] 输出: {self.output_file}')
        logger.info(f'[51job] 目标城市: {", ".join(self.city_list)}')
        logger.info(f'{"="*60}')

        self._init_session()

        try:
            for ci, city_name in enumerate(self.city_list):
                logger.info(f'--- [{ci+1}/{len(self.city_list)}] {city_name} ---')
                self.city_totals[city_name] = 0

                for keyword in self.keywords:
                    # 断点续爬
                    if self.resume_enabled and self.progress and self.progress.is_done(city_name, keyword):
                        continue

                    total_count, jobs = self.search(city_name, keyword)

                    if jobs:
                        rows = self.parse_jobs(jobs, city_name, keyword)
                        self.save(rows)
                        self.city_totals[city_name] += len(rows)
                        logger.info(f'  [OK] {keyword}: {len(rows)} 条 / {total_count} 可用'
                                   f' | 本城 {self.city_totals[city_name]}')
                        if self.resume_enabled and self.progress:
                            self.progress.mark_done(city_name, keyword)
                    elif total_count == 0:
                        logger.info(f'  [ERR] {keyword}: 无数据')
                        if self.resume_enabled and self.progress:
                            self.progress.mark_done(city_name, keyword)
                    else:
                        logger.warning(f'  [WARN] {keyword}: 有 {total_count} 条但获取失败')
                        self.failed_combos.append((city_name, keyword))

                    # 关键词间延时
                    time.sleep(random.uniform(2.0, 4.0))

                logger.info(f'  {city_name} 本轮: {self.city_totals[city_name]} 条 | 总 {self.total}')

                # 城市间延时
                if ci < len(self.city_list) - 1:
                    delay = random.uniform(5, 10)
                    logger.info(f'  --- 城市间休息 {delay:.0f}s ---')
                    time.sleep(delay)

        except KeyboardInterrupt:
            logger.info('[51job] 用户中断（进度已保存）')

        # 汇总
        logger.info(f'{"="*60}')
        logger.info(f'[51job] 采集完成!')
        logger.info(f'  总记录: {self.total:,} 条')
        logger.info(f'  输出: {self.output_file}')
        for city, cnt in sorted(self.city_totals.items(), key=lambda x: -x[1]):
            bar = '█' * min(30, cnt // 50)
            logger.info(f'    {city:6s} {cnt:>6,} 条 {bar}')
        if self.failed_combos:
            logger.warning(f'  失败: {len(self.failed_combos)} 个组合')
        logger.info(f'{"="*60}')
        return self.total


def main():
    parser = argparse.ArgumentParser(
        description='51job（前程无忧）API 爬虫',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python spider_51job.py --tier t1 --pages 5           # T1城市，每关键词5页
  python spider_51job.py --tier t2 --pages 3           # T2城市，每关键词3页
  python spider_51job.py --tier all --pages 5           # 全部T1+T2
  python spider_51job.py --cities 北京 上海 --keywords "Java" "Python"
  python spider_51job.py --cities 北京 上海 深圳 广州 --pages 8
        """
    )
    parser.add_argument('--tier', type=str, choices=['t1', 't2', 'all'],
                        default=None, help='城市层级 (与 --cities 二选一)')
    parser.add_argument('--cities', type=str, nargs='*',
                        help='手动指定城市')
    parser.add_argument('--keywords', type=str, nargs='*',
                        help='自定义关键词')
    parser.add_argument('--pages', type=int, default=5,
                        help='每关键词最大页数 (默认: 5)')
    parser.add_argument('--output', type=str, default='51job_jobs.csv',
                        help='输出文件')
    parser.add_argument('--no-resume', action='store_true',
                        help='禁用断点续爬')
    args = parser.parse_args()

    # 确定城市
    if args.cities:
        cities = args.cities
    elif args.tier == 't1':
        cities = T1_CITIES
    elif args.tier == 't2':
        cities = T2_CITIES
    elif args.tier == 'all':
        cities = T1_CITIES + T2_CITIES
    else:
        cities = T1_CITIES + T2_CITIES  # 默认全部

    keywords = args.keywords if args.keywords else HIGH_COVERAGE_KEYWORDS

    logger.info(f'配置: {len(cities)} 城市 × {len(keywords)} 关键词 × {args.pages} 页')
    logger.info(f'预计最大: {len(cities) * len(keywords) * args.pages * 30:,} 条')

    spider = Job51Spider(
        cities=cities,
        keywords=keywords,
        output=args.output,
        max_pages=args.pages,
        resume=not args.no_resume,
    )

    try:
        total = spider.run()
        if total > 0:
            logger.info(f'[OK] 51job 采集成功! 共 {total:,} 条')
        else:
            logger.warning('[WARN] 51job 未采集到数据，可能需要检查 API 是否可用')
    except KeyboardInterrupt:
        logger.info('用户中断（进度已保存）')
    except Exception as e:
        logger.error(f'采集异常: {e}', exc_info=True)


if __name__ == '__main__':
    main()
