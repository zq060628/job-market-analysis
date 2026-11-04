"""
定向混合爬虫 — 浏览器Cookie + requests，针对低样本城市
======================================================
策略：
  1. 使用 Chrome 浏览器获取安全 Cookie/Token
  2. 使用这些 Cookie 调用 BOSS API 翻页
  3. Cookie 过期时自动刷新浏览器
  4. 断点续爬，按城市保存独立进度

目标：
  紧急城市（<5条）→ 每个至少采集 80+ 条
  中等城市（5-30条）→ 每个至少采集 50+ 条

用法:
  python targeted_hybrid_crawler.py --group urgent --pages 4
  python targeted_hybrid_crawler.py --group medium --pages 3
  python targeted_hybrid_crawler.py --city 西宁 --city 拉萨
  python targeted_hybrid_crawler.py --group all --pages 5 --keywords "Java" "销售"
  python targeted_hybrid_crawler.py --resume    # 续爬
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
from DrissionPage import ChromiumPage

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# ============================================================
# 完整城市代码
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
# 目标城市分组
# ============================================================
URGENT_CITIES = [
    '南通', '吉林', '宁波', '张家口', '徐州', '惠州', '泰安', '泸州', '洛阳',
    '秦皇岛', '聊城', '西宁', '乌鲁木齐', '廊坊', '株洲', '湖州', '潍坊', '珠海',
    '绍兴', '芜湖', '常州', '绵阳', '南阳',
]

MEDIUM_CITIES = [
    '南宁', '兰州', '石家庄', '南昌', '太原', '长春', '哈尔滨', '贵阳',
    '沈阳', '海口',
]

# ============================================================
# 高产量关键词
# ============================================================
HIGH_VOLUME_KEYWORDS = [
    'Java开发', '前端开发', '数据分析', '软件测试',
    '销售', '会计', '行政专员', '人事',
    '新媒体运营', '电商运营',
    '护士', '教师', '采购专员',
    '客服', '物流专员',
    '机械工程师', '质检员',
]

CSV_HEADERS = [
    'job_name', 'job_place', 'job_company', 'job_scale', 'job_salary',
    'job_education', 'job_experience', 'job_label', 'job_skill', 'job_welfare',
    'city', 'type', 'industry_category', 'industry_sub', 'data_source'
]

BASE_URL = 'https://www.zhipin.com'
API_URL = 'https://www.zhipin.com/wapi/zpgeek/search/joblist.json'
PROGRESS_FILE = 'targeted_hybrid_progress.json'
COOKIE_REFRESH_INTERVAL = 6   # 每 N 个关键词后刷新 Cookie
MAX_RETRIES_PER_COMBO = 2     # 每个城市+关键词最大重试次数


class ProgressTracker:
    def __init__(self, file_path=PROGRESS_FILE):
        self.file_path = file_path
        self.completed = self._load()
        self.city_stats = {}  # 每个城市的采集量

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


class TargetedHybridCrawler:
    """定向混合爬虫：浏览器Cookie + requests"""

    def __init__(self, cities, keywords=None, output='targeted_hybrid_jobs.csv',
                 max_pages=5, resume=True):
        self.city_list = [c for c in cities if c in BOSS_CITIES]
        unknown = [c for c in cities if c not in BOSS_CITIES]
        if unknown:
            logger.warning(f'无BOSS代码的城市: {unknown}')

        self.keywords = keywords or HIGH_VOLUME_KEYWORDS
        self.output_file = output
        self.max_pages = max_pages
        self.resume_enabled = resume
        self.progress = ProgressTracker() if resume else None
        self.browser = None
        self.session = None
        self.total = 0
        self.request_count = 0
        self.combo_count = 0
        self.failed_combos = []
        self.city_totals = {}

    # ---- 浏览器 Cookie 管理 ----

    def _get_browser(self):
        if self.browser is None:
            logger.info('[Hybrid] 启动 Chrome 浏览器...')
            self.browser = ChromiumPage()
        return self.browser

    def _refresh_cookies(self):
        """刷新浏览器获取新 Cookie"""
        if self.browser:
            try:
                self.browser.quit()
            except Exception:
                pass
        self.browser = None
        self.session = requests.Session()

        dp = self._get_browser()
        try:
            dp.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
            time.sleep(random.uniform(3, 5))
        except Exception as e:
            logger.warning(f'浏览器预热失败: {e}')

        # 提取 Cookie
        cookies = {}
        try:
            if hasattr(dp, 'cookies'):
                raw = dp.cookies()
            elif hasattr(dp, 'get_cookies'):
                raw = dp.get_cookies()
            else:
                raw = []

            if isinstance(raw, dict):
                cookies = raw
            else:
                for c in raw:
                    try:
                        name = c.get('name', '') if isinstance(c, dict) else getattr(c, 'name', '')
                        value = c.get('value', '') if isinstance(c, dict) else getattr(c, 'value', '')
                        if name:
                            cookies[name] = value
                    except Exception:
                        pass
        except Exception as e:
            logger.warning(f'Cookie 提取失败: {e}')

        for name, value in cookies.items():
            self.session.cookies.set(name, value, domain='.zhipin.com')

        self.request_count = 0
        logger.info(f'[Hybrid] Cookie 已刷新 ({len(cookies)} 个)')

    # ---- 请求头构建 ----

    def _build_headers(self, city_name, keyword, page):
        city_code = BOSS_CITIES.get(city_name, 100010000)
        safe_kw = quote(keyword)
        return {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Referer': f'{BASE_URL}/web/geek/job?city={city_code}&query={safe_kw}&page={page}',
            'Origin': BASE_URL,
            'Connection': 'keep-alive',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'same-origin',
        }

    # ---- API 搜索 ----

    def _api_search(self, city_name, keyword):
        """requests 搜索城市+关键词"""
        city_code = BOSS_CITIES.get(city_name, 100010000)
        all_jobs = []
        total_count = 0

        for page in range(1, self.max_pages + 1):
            headers = self._build_headers(city_name, keyword, page)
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
                    resp = self.session.get(API_URL, params=params,
                                          headers=headers, timeout=20)
                    self.request_count += 1

                    if resp.status_code == 200:
                        data = resp.json()
                        code = data.get('code', -1)

                        if code == 0:
                            zp = data.get('zpData', {})
                            jobs = zp.get('jobList', [])

                            if page == 1:
                                total_count = zp.get('resCount', 0)

                            if not jobs:
                                success = True
                                break

                            all_jobs.extend(jobs)
                            success = True

                            if len(jobs) < 30:
                                break
                            break
                        elif code == 35:
                            logger.debug(f'  code=35 被拦截 (page={page}, attempt={attempt+1})')
                            time.sleep(random.uniform(3, 5))
                        else:
                            logger.debug(f'  API code={code} page={page}')
                            time.sleep(random.uniform(1, 2))
                    elif resp.status_code == 403:
                        logger.debug(f'  403 page={page}')
                        time.sleep(random.uniform(3, 5))
                    else:
                        logger.debug(f'  HTTP {resp.status_code}')
                        time.sleep(random.uniform(1, 2))

                except requests.Timeout:
                    time.sleep(random.uniform(2, 3))
                except Exception as e:
                    logger.debug(f'  异常 page={page}: {e}')
                    time.sleep(random.uniform(1, 2))

            if not success:
                if page == 1 and not all_jobs:
                    return None, []  # Cookie 过期信号
                break

            time.sleep(random.uniform(2.0, 4.0))

        return total_count, all_jobs

    # ---- 数据解析 ----

    def parse_jobs(self, jobs, city_name, keyword):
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
                '',  # industry_category
                '',  # industry_sub
                'BOSS直聘',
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

    # ---- 主流程 ----

    def run(self):
        total_combos = len(self.city_list) * len(self.keywords)
        logger.info(f'{"="*60}')
        logger.info(f'[定向Hybrid] 目标: {len(self.city_list)} 城市 × {len(self.keywords)} 关键词 = {total_combos} 组合')
        logger.info(f'[定向Hybrid] 每关键词最多 {self.max_pages} 页 (max {self.max_pages * 30} 条/组合)')
        logger.info(f'[定向Hybrid] 输出: {self.output_file}')
        logger.info(f'[定向Hybrid] 目标城市: {", ".join(self.city_list)}')
        logger.info(f'{"="*60}')

        self._refresh_cookies()

        try:
            for ci, city_name in enumerate(self.city_list):
                logger.info(f'--- [{ci+1}/{len(self.city_list)}] {city_name} ---')
                self.city_totals[city_name] = 0

                for keyword in self.keywords:
                    # 断点续爬
                    if self.resume_enabled and self.progress and self.progress.is_done(city_name, keyword):
                        continue

                    # 定期刷新 Cookie
                    if self.combo_count > 0 and self.combo_count % COOKIE_REFRESH_INTERVAL == 0:
                        logger.info(f'  定期刷新 Cookie (已完成 {self.combo_count} 个组合)')
                        self._refresh_cookies()
                        time.sleep(random.uniform(3, 5))

                    # 尝试采集（支持 Cookie 过期重试）
                    collected = False
                    for retry in range(MAX_RETRIES_PER_COMBO):
                        total_count, jobs = self._api_search(city_name, keyword)

                        if jobs:
                            rows = self.parse_jobs(jobs, city_name, keyword)
                            self.save(rows)
                            self.combo_count += 1
                            self.city_totals[city_name] += len(rows)
                            logger.info(f'  [OK] {keyword}: {len(rows)} 条 (可用 {total_count} 条)'
                                       f' | 本城 {self.city_totals[city_name]} | 总 {self.total}')
                            if self.resume_enabled and self.progress:
                                self.progress.mark_done(city_name, keyword)
                            collected = True
                            break
                        elif total_count is None:
                            # Cookie 过期
                            logger.warning(f'  [!] Cookie 过期，刷新后重试 {keyword} (第{retry+1}次)...')
                            self._refresh_cookies()
                            time.sleep(random.uniform(5, 8))
                        elif total_count == 0:
                            logger.info(f'  [ERR] {keyword}: 该城市无此岗位')
                            if self.resume_enabled and self.progress:
                                self.progress.mark_done(city_name, keyword)
                            collected = True
                            break
                        else:
                            logger.warning(f'  [WARN] {keyword}: 有 {total_count} 条但获取失败')
                            time.sleep(random.uniform(3, 5))

                    if not collected:
                        logger.warning(f'  [FAIL] {keyword}: {MAX_RETRIES_PER_COMBO} 次重试均失败')
                        self.failed_combos.append((city_name, keyword))

                    # 关键词间延时
                    time.sleep(random.uniform(2.0, 4.0))

                logger.info(f'  {city_name} 本轮: {self.city_totals[city_name]} 条')

                # 城市间较长休息
                if ci < len(self.city_list) - 1:
                    delay = random.uniform(8, 15)
                    logger.info(f'  --- 城市间休息 {delay:.0f}s ---')
                    time.sleep(delay)

        except KeyboardInterrupt:
            logger.info('[定向Hybrid] 用户中断（进度已保存）')
        finally:
            if self.browser:
                try:
                    self.browser.quit()
                except Exception:
                    pass

        # ---- 汇总 ----
        logger.info(f'{"="*60}')
        logger.info(f'[定向Hybrid] 采集完成!')
        logger.info(f'  总记录: {self.total} 条')
        for city, cnt in self.city_totals.items():
            logger.info(f'    {city}: {cnt} 条')
        if self.failed_combos:
            logger.warning(f'  失败组合 ({len(self.failed_combos)}):')
            for c, kw in self.failed_combos:
                logger.warning(f'    - {c}/{kw}')
        logger.info(f'  输出: {self.output_file}')
        logger.info(f'{"="*60}')
        return self.total


def main():
    parser = argparse.ArgumentParser(
        description='定向混合爬虫 - 低样本城市补充采集（浏览器Cookie + API）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 采集紧急城市（<5条数据），每个关键词4页
  python targeted_hybrid_crawler.py --group urgent --pages 4

  # 采集中等城市（5-30条数据）
  python targeted_hybrid_crawler.py --group medium --pages 3

  # 全部低样本城市
  python targeted_hybrid_crawler.py --group all --pages 5

  # 指定城市
  python targeted_hybrid_crawler.py --city 西宁 --city 拉萨 --city 南阳

  # 断点续爬
  python targeted_hybrid_crawler.py --group urgent --resume

  # 自定义关键词和输出
  python targeted_hybrid_crawler.py --group urgent --keywords "Java" "销售" --output urgent_jobs.csv
        """
    )
    parser.add_argument('--group', type=str, choices=['urgent', 'medium', 'all'],
                        default='urgent', help='目标分组 (默认: urgent)')
    parser.add_argument('--city', type=str, nargs='*',
                        help='手动指定城市（覆盖 --group）')
    parser.add_argument('--keywords', type=str, nargs='*',
                        help='自定义关键词')
    parser.add_argument('--pages', type=int, default=4,
                        help='每关键词最大页数 (默认: 4)')
    parser.add_argument('--output', type=str, default='targeted_hybrid_jobs.csv',
                        help='输出文件')
    parser.add_argument('--resume', action='store_true', default=True,
                        help='启用断点续爬 (默认)')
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
        target_cities = URGENT_CITIES + MEDIUM_CITIES

    keywords = args.keywords if args.keywords else HIGH_VOLUME_KEYWORDS

    logger.info(f'配置: {len(target_cities)} 城市 × {len(keywords)} 关键词 × {args.pages} 页')
    logger.info(f'目标: {", ".join(target_cities)}')

    crawler = TargetedHybridCrawler(
        cities=target_cities,
        keywords=keywords,
        output=args.output,
        max_pages=args.pages,
        resume=not args.no_resume,
    )

    try:
        total = crawler.run()
        if total > 0:
            logger.info(f'\n[OK] 采集成功! 共 {total} 条真实招聘数据')
        else:
            logger.warning('未采集到数据，请检查网络或稍后重试')
    except KeyboardInterrupt:
        logger.info('用户中断（进度已保存，下次运行 --resume 可续爬）')
    except Exception as e:
        logger.error(f'采集异常: {e}', exc_info=True)


if __name__ == '__main__':
    main()
