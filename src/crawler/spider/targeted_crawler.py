"""
针对性补充采集 — 低样本城市数据补充
=====================================
针对当前 HDFS 中数据量 < 30 条的城市进行重点采集，
确保每个城市至少有 50+ 条真实招聘数据。

目标城市（按样本量分组）：
  [*]紧急（< 5条）：南通、吉林、宁波、张家口、徐州、惠州、泰安、泸州、洛阳、
                   秦皇岛、聊城、西宁、乌鲁木齐、廊坊、株洲、湖州、潍坊、珠海、
                   绍兴、芜湖、常州、绵阳、南阳
  ●中等（5-30条）：南宁、兰州、石家庄、南昌、太原、长春、哈尔滨、贵阳

用法:
  python targeted_crawler.py                      # 默认：所有低样本城市，每城每关键词4页
  python targeted_crawler.py --group urgent       # 仅紧急城市
  python targeted_crawler.py --group medium       # 仅中等城市
  python targeted_crawler.py --pages 6            # 每关键词6页
  python targeted_crawler.py --city 西宁 --city 拉萨  # 指定城市
"""

import csv
import json
import os
import sys
import time
import random
import logging
import argparse
from collections import Counter
from urllib.parse import quote

import requests

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# ============================================================
# 完整城市代码（从 BOSS API 获取）
# ============================================================
BOSS_CITIES = {
    '全国': 100010000,
    '北京': 101010100, '上海': 101020100, '天津': 101030100, '重庆': 101040100,
    '哈尔滨': 101050100, '齐齐哈尔': 101050200, '牡丹江': 101050300,
    '长春': 101060100, '吉林': 101060200, '四平': 101060300,
    '沈阳': 101070100, '大连': 101070200, '鞍山': 101070300, '丹东': 101070600,
    '呼和浩特': 101080100, '包头': 101080200,
    '石家庄': 101090100, '保定': 101090200, '张家口': 101090300, '唐山': 101090500,
    '廊坊': 101090600, '邯郸': 101091000, '秦皇岛': 101091100, '沧州': 101090700,
    '太原': 101100100, '大同': 101100200,
    '西安': 101110100, '咸阳': 101110200,
    '济南': 101120100, '青岛': 101120200, '淄博': 101120300, '烟台': 101120500,
    '潍坊': 101120600, '济宁': 101120700, '泰安': 101120800, '临沂': 101120900,
    '威海': 101121300, '聊城': 101121700, '日照': 101121500,
    '乌鲁木齐': 101130100,
    '西宁': 101150100,
    '兰州': 101160100, '天水': 101160900,
    '银川': 101170100,
    '郑州': 101180100, '洛阳': 101180900, '南阳': 101180700, '新乡': 101180300,
    '开封': 101180800, '许昌': 101180400, '安阳': 101180200,
    '南京': 101190100, '苏州': 101190400, '无锡': 101190200, '常州': 101191100,
    '南通': 101190500, '徐州': 101190800, '扬州': 101190600, '镇江': 101190300,
    '盐城': 101190700, '淮安': 101190900, '泰州': 101191200,
    '武汉': 101200100, '宜昌': 101200900, '襄阳': 101200200,
    '杭州': 101210100, '宁波': 101210400, '温州': 101210700, '嘉兴': 101210300,
    '湖州': 101210200, '绍兴': 101210500, '金华': 101210900, '台州': 101210600,
    '合肥': 101220100, '芜湖': 101220300, '蚌埠': 101220200, '马鞍山': 101220500,
    '福州': 101230100, '厦门': 101230200, '泉州': 101230500, '莆田': 101230400,
    '南昌': 101240100, '九江': 101240200, '赣州': 101240700,
    '长沙': 101250100, '株洲': 101250300, '湘潭': 101250200, '衡阳': 101250400,
    '岳阳': 101251000, '常德': 101250600,
    '贵阳': 101260100, '遵义': 101260200,
    '成都': 101270100, '绵阳': 101270400, '宜宾': 101271100, '南充': 101270500,
    '泸州': 101271000, '德阳': 101271700,
    '广州': 101280100, '深圳': 101280600, '东莞': 101281600, '佛山': 101280800,
    '珠海': 101280700, '惠州': 101280300, '中山': 101281700, '汕头': 101280500,
    '江门': 101281100, '湛江': 101281000,
    '昆明': 101290100, '曲靖': 101290200,
    '南宁': 101300100, '桂林': 101300500, '柳州': 101300300,
    '海口': 101310100, '三亚': 101310200,
    '拉萨': 101140100,
}

# ============================================================
# 低样本目标城市（从 HDFS 分析得出）
# ============================================================
URGENT_CITIES = [
    # < 5 条数据的城市
    '南通', '吉林', '宁波', '张家口', '徐州', '惠州', '泰安', '泸州', '洛阳',
    '秦皇岛', '聊城', '西宁', '乌鲁木齐', '廊坊', '株洲', '湖州', '潍坊', '珠海',
    '绍兴', '芜湖', '常州', '绵阳', '南阳',
]

MEDIUM_CITIES = [
    # 5-30 条数据的城市
    '南宁', '兰州', '石家庄', '南昌', '太原', '长春', '哈尔滨', '贵阳',
    '沈阳', '海口',
]

ALL_TARGET_CITIES = URGENT_CITIES + MEDIUM_CITIES

# ============================================================
# 采集关键词（覆盖主要岗位类型，最大化数据量）
# ============================================================
HIGH_VOLUME_KEYWORDS = [
    # IT/互联网（数据量最大）
    'Java开发', '前端开发', '数据分析', '软件测试',
    # 通用职能（覆盖面广）
    '销售', '会计', '行政专员', '人事',
    # 新兴岗位
    '新媒体运营', '电商运营',
    # 传统行业岗位
    '护士', '教师', '采购专员', '电气工程师',
    # 服务业
    '客服', '物流专员',
    # 制造业
    '机械工程师', '质检员',
]

# ============================================================
# 配置
# ============================================================
BASE_URL = 'https://www.zhipin.com'
API_URL = 'https://www.zhipin.com/wapi/zpgeek/search/joblist.json'
PROGRESS_FILE = 'targeted_crawl_progress.json'

USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15',
]

CSV_HEADERS = [
    'job_name', 'job_place', 'job_company', 'job_scale', 'job_salary',
    'job_education', 'job_experience', 'job_label', 'job_skill', 'job_welfare',
    'city', 'type', 'industry_category', 'industry_sub', 'data_source'
]


class ProgressTracker:
    """断点续爬进度管理"""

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

    def _save(self):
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
        self._save()

    def clear(self):
        self.completed = set()
        if os.path.isfile(self.file_path):
            os.remove(self.file_path)


class TargetedCrawler:
    """低样本城市定向爬虫"""

    def __init__(self, cities, keywords=None, output='targeted_jobs.csv',
                 max_pages=5, resume=True):
        self.city_list = [c for c in cities if c in BOSS_CITIES]
        unknown = [c for c in cities if c not in BOSS_CITIES]
        if unknown:
            logger.warning(f'以下城市无BOSS代码将被跳过: {unknown}')

        self.keywords = keywords or HIGH_VOLUME_KEYWORDS
        self.output_file = output
        self.max_pages = max_pages
        self.resume_enabled = resume
        self.progress = ProgressTracker() if resume else None
        self.session = None
        self.total = 0
        self.total_pages = 0
        self.failed = []
        self.request_count = 0

    def _init_session(self, force=False):
        """初始化 requests session（Cookie 预热）"""
        if self.session and not force:
            return
        if self.session:
            self.session.close()

        self.session = requests.Session()

        # Cookie 预热
        warmup_urls = [
            f'{BASE_URL}/web/geek/job',
            f'{BASE_URL}/web/geek/job?city=101010100',
            f'{BASE_URL}/',
        ]
        for url in warmup_urls:
            try:
                headers = {
                    'User-Agent': random.choice(USER_AGENTS),
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                }
                resp = self.session.get(url, headers=headers, timeout=15)
                time.sleep(random.uniform(0.5, 1.2))
            except Exception:
                pass

        logger.info('[爬虫] Session 初始化完成')
        self.request_count = 0

    def _build_headers(self, referer=None):
        """构建随机化请求头"""
        ua = random.choice(USER_AGENTS)
        headers = {
            'User-Agent': ua,
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': random.choice([
                'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7',
                'zh-CN,zh;q=0.9,en;q=0.7',
                'zh-CN,zh-TW;q=0.9,zh;q=0.8,en;q=0.7',
            ]),
            'Accept-Encoding': 'gzip, deflate, br',
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
            'Origin': BASE_URL,
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'same-origin',
        }
        if referer:
            try:
                referer.encode('latin-1')
            except UnicodeEncodeError:
                referer = quote(referer, safe='/:?=&%')
            headers['Referer'] = referer
        return headers

    def search(self, city_name, keyword):
        """搜索指定城市+关键词"""
        city_code = BOSS_CITIES.get(city_name)
        if not city_code:
            return 0, []

        all_jobs = []
        total_count = 0

        for page in range(1, self.max_pages + 1):
            safe_kw = quote(keyword)
            referer = f'{BASE_URL}/web/geek/job?city={city_code}&query={safe_kw}'
            if page > 1:
                referer += f'&page={page}'

            params = {
                'scene': '1',
                'query': keyword,
                'city': str(city_code),
                'page': str(page),
                'pageSize': '30',
            }

            success = False
            for attempt in range(3):
                try:
                    headers = self._build_headers(referer=referer)
                    resp = self.session.get(API_URL, params=params,
                                           headers=headers, timeout=20)
                    self.request_count += 1

                    if resp.status_code == 200:
                        data = resp.json()
                        if data.get('code') == 0:
                            zp = data.get('zpData', {})
                            jobs = zp.get('jobList', [])

                            if page == 1:
                                total_count = zp.get('resCount', 0)

                            if not jobs:
                                success = True
                                break

                            all_jobs.extend(jobs)
                            self.total_pages += 1
                            success = True

                            if len(jobs) < 30:
                                break
                            break
                        elif data.get('code') == 62:
                            # 限流，等久一点
                            time.sleep(random.uniform(5, 10))
                        else:
                            time.sleep(random.uniform(2, 4))
                    elif resp.status_code == 403:
                        logger.debug(f'  403 (page={page}, attempt={attempt+1})')
                        time.sleep(random.uniform(5, 10))
                    elif resp.status_code == 429:
                        logger.debug(f'  429 限流 (page={page})')
                        time.sleep(random.uniform(8, 15))
                    else:
                        time.sleep(random.uniform(1, 3))
                except requests.Timeout:
                    time.sleep(random.uniform(3, 5))
                except Exception as e:
                    logger.debug(f'  异常: {e}')
                    time.sleep(random.uniform(2, 4))

            if not success:
                break

            # 翻页延时
            time.sleep(random.uniform(2.0, 4.5))

        return total_count, all_jobs

    def parse_jobs(self, jobs, city_name, keyword):
        """解析岗位数据为统一格式"""
        rows = []
        for j in jobs:
            rows.append([
                j.get('jobName', ''),
                j.get('areaDistrict', ''),
                j.get('brandName', ''),
                j.get('brandScaleName', ''),
                j.get('salaryDesc', ''),
                j.get('jobDegree', ''),
                j.get('jobExperience', ''),
                ','.join(j.get('jobLabels', [])),
                ','.join(j.get('skills', [])),
                ','.join(j.get('welfareList', [])),
                j.get('cityName', city_name),
                keyword,
                '',  # industry_category (后续清洗时补)
                '',  # industry_sub
                'BOSS直聘',
            ])
        return rows

    def save(self, rows):
        """追加保存到 CSV"""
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
        """执行定向采集"""
        total_combos = len(self.city_list) * len(self.keywords)
        logger.info(f'{"="*60}')
        logger.info(f'[定向采集] 目标: {len(self.city_list)} 城市 × {len(self.keywords)} 关键词 = {total_combos} 组合')
        logger.info(f'[定向采集] 每关键词最多 {self.max_pages} 页 ({self.max_pages * 30} 条/组合)')
        logger.info(f'[定向采集] 输出: {self.output_file}')
        logger.info(f'[定向采集] 目标城市: {", ".join(self.city_list)}')
        logger.info(f'{"="*60}')

        self._init_session()

        skipped = 0
        for ci, city_name in enumerate(self.city_list):
            # 城市间延时
            if ci > 0:
                delay = random.uniform(6, 12)
                logger.info(f'--- 城市间休息 {delay:.0f}s ---')
                time.sleep(delay)

            logger.info(f'[{ci+1}/{len(self.city_list)}] {city_name}')

            city_jobs = 0
            for keyword in self.keywords:
                # 断点续爬
                if self.resume_enabled and self.progress and self.progress.is_done(city_name, keyword):
                    skipped += 1
                    continue

                total_count, jobs = self.search(city_name, keyword)

                if jobs:
                    rows = self.parse_jobs(jobs, city_name, keyword)
                    self.save(rows)
                    city_jobs += len(rows)
                    logger.info(f'  [OK] {keyword}: {len(rows)} 条 (可用 {total_count} 条) | 本城累计 {city_jobs}')

                    if self.resume_enabled and self.progress:
                        self.progress.mark_done(city_name, keyword)
                elif total_count == 0:
                    logger.info(f'  [ERR] {keyword}: 无数据')
                    if self.resume_enabled and self.progress:
                        self.progress.mark_done(city_name, keyword)
                else:
                    logger.warning(f'  [WARN] {keyword}: {total_count} 条可获取但爬取失败')
                    self.failed.append((city_name, keyword))

                # 关键词间延时
                time.sleep(random.uniform(3.0, 6.0))

            logger.info(f'  {city_name} 本轮: {city_jobs} 条 | 累计总: {self.total} 条')

        # 汇总
        logger.info(f'{"="*60}')
        logger.info(f'[定向采集] 完成!')
        logger.info(f'  总记录: {self.total} 条')
        logger.info(f'  总页数: {self.total_pages} 页')
        logger.info(f'  跳过: {skipped} 个已完成组合')
        if self.failed:
            logger.warning(f'  失败: {len(self.failed)} 个组合')
            for c, kw in self.failed:
                logger.warning(f'    - {c}/{kw}')
        logger.info(f'  输出文件: {self.output_file}')
        logger.info(f'{"="*60}')
        return self.total


def main():
    parser = argparse.ArgumentParser(
        description='低样本城市定向补充采集',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python targeted_crawler.py                           # 全部低样本城市
  python targeted_crawler.py --group urgent             # 仅紧急城市 (<5条)
  python targeted_crawler.py --group medium             # 仅中等城市 (5-30条)
  python targeted_crawler.py --city 西宁 --city 拉萨    # 指定城市
  python targeted_crawler.py --pages 6 --output my.csv  # 自定义参数
  python targeted_crawler.py --keywords "Java" "销售"    # 自定义关键词
  python targeted_crawler.py --no-resume                # 强制重新爬取
        """
    )
    parser.add_argument('--group', type=str, choices=['urgent', 'medium', 'all'],
                        default='all', help='目标城市分组 (默认: all)')
    parser.add_argument('--city', type=str, nargs='*',
                        help='手动指定城市（覆盖 --group）')
    parser.add_argument('--keywords', type=str, nargs='*',
                        help='自定义关键词（覆盖默认高产量关键词）')
    parser.add_argument('--pages', type=int, default=5,
                        help='每关键词最大页数 (默认: 5, 每页30条)')
    parser.add_argument('--output', type=str, default='targeted_jobs.csv',
                        help='输出文件名')
    parser.add_argument('--no-resume', action='store_true',
                        help='禁用断点续爬')
    args = parser.parse_args()

    # 确定目标城市
    if args.city:
        target_cities = args.city
    elif args.group == 'urgent':
        target_cities = URGENT_CITIES
    elif args.group == 'medium':
        target_cities = MEDIUM_CITIES
    else:
        target_cities = ALL_TARGET_CITIES

    # 确定关键词
    keywords = args.keywords if args.keywords else HIGH_VOLUME_KEYWORDS

    logger.info(f'目标: {len(target_cities)} 城市 × {len(keywords)} 关键词')
    logger.info(f'城市: {", ".join(target_cities)}')

    crawler = TargetedCrawler(
        cities=target_cities,
        keywords=keywords,
        output=args.output,
        max_pages=args.pages,
        resume=not args.no_resume,
    )

    try:
        total = crawler.run()
        if total == 0:
            logger.warning('未采集到任何数据，可能被反爬拦截，请稍后重试')
        else:
            logger.info(f'[OK] 采集成功! 共 {total} 条真实数据')
    except KeyboardInterrupt:
        logger.info('用户中断（进度已保存，下次运行可续爬）')
    except Exception as e:
        logger.error(f'采集异常: {e}', exc_info=True)


if __name__ == '__main__':
    main()
