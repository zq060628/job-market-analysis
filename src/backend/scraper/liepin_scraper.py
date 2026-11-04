"""
猎聘网采集器 (liepin.com) — 支持无需登录的headless采集
"""
import asyncio
import logging
import re
import time
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright, TimeoutError as PWTimeout
from urllib.parse import quote

from .config import (
    SEARCH_KEYWORDS, ALL_CITIES, TIER1_CITIES, NEW_TIER1_CITIES,
    TIER2_CITIES, TIER34_CITIES, TIER_TARGETS, PROGRESS_DIR,
)
from .cleaner import clean_job, parse_salary_range

logger = logging.getLogger('scraper.liepin')

# 猎聘城市编码
LIEPIN_CITY_CODES = {
    '北京': '010', '上海': '020', '广州': '0502', '深圳': '0501',
    '成都': '2802', '杭州': '0702', '重庆': '040', '武汉': '1702',
    '西安': '2002', '苏州': '0603', '南京': '0602', '天津': '030',
    '长沙': '1902', '东莞': '0508', '宁波': '0704', '佛山': '0506',
    '合肥': '1502', '青岛': '1203', '郑州': '1703',
    '无锡': '0604', '昆明': '2502', '大连': '1103', '厦门': '1102',
    '济南': '1202', '福州': '1102', '温州': '0703', '嘉兴': '0704',
    '珠海': '0507', '泉州': '1103', '烟台': '1204', '常州': '0605',
    '南通': '0607', '徐州': '0609', '绍兴': '0704', '贵阳': '2302',
    '南宁': '1402', '海口': '2102', '乌鲁木齐': '3102', '兰州': '2402',
    '呼和浩特': '1002', '银川': '2503', '西宁': '2602', '拉萨': '2702',
    '石家庄': '1302', '太原': '1602', '沈阳': '1102', '长春': '1903',
    '哈尔滨': '1802', '南昌': '1803', '唐山': '1303', '保定': '1306',
    '廊坊': '1310', '邯郸': '1310', '沧州': '1307', '秦皇岛': '1304',
    '大同': '1603', '临汾': '1607', '运城': '1608', '鞍山': '1103',
    '锦州': '1103', '营口': '1103', '吉林': '1904', '四平': '1904',
    '齐齐哈尔': '1803', '牡丹江': '1803', '大庆': '1803',
    '扬州': '0608', '镇江': '0610', '泰州': '0613', '盐城': '0614',
    '淮安': '0615', '连云港': '0616', '湖州': '0704', '金华': '0703',
    '台州': '0703', '衢州': '0704', '丽水': '0704', '芜湖': '1503',
    '马鞍山': '1503', '安庆': '1503', '阜阳': '1503', '滁州': '1503',
    '漳州': '1103', '莆田': '1103', '龙岩': '1103', '九江': '1803',
    '赣州': '1803', '宜春': '1803', '潍坊': '1204', '济宁': '1204',
    '临沂': '1204', '威海': '1204', '淄博': '1203', '日照': '1204',
    '泰安': '1204', '聊城': '1204', '菏泽': '1204', '洛阳': '1703',
    '南阳': '1703', '开封': '1703', '新乡': '1703', '许昌': '1703',
    '宜昌': '1702', '襄阳': '1702', '荆州': '1702', '十堰': '1702',
    '黄冈': '1702', '株洲': '1902', '岳阳': '1902', '常德': '1902',
    '衡阳': '1902', '湘潭': '1902', '惠州': '0503', '中山': '0507',
    '汕头': '0504', '江门': '0507', '湛江': '0507', '肇庆': '0507',
    '茂名': '0507', '清远': '0507', '桂林': '1403', '柳州': '1403',
    '北海': '1403', '三亚': '2103', '绵阳': '2803', '德阳': '2803',
    '宜宾': '2803', '南充': '2803', '泸州': '2803', '遵义': '2302',
    '毕节': '2302', '曲靖': '2502', '大理': '2502', '丽江': '2502',
    '日喀则': '2702', '林芝': '2702', '咸阳': '2002', '宝鸡': '2002',
    '榆林': '2002', '天水': '2402', '酒泉': '2402', '海东': '2602',
    '石嘴山': '2503', '吴忠': '2503', '克拉玛依': '3102', '昌吉': '3102',
    '伊犁': '3102', '包头': '1003', '赤峰': '1003', '鄂尔多斯': '1003',
    '延边': '1904', '南阳': '1703',
}


class LiepinScraper:
    """猎聘网采集器"""

    def __init__(self):
        self.browser = None
        self.context = None
        self.page = None
        self.existing_keys = set()
        self.stats = {'pages': 0, 'cards': 0, 'saved': 0, 'skipped': 0, 'errors': 0}
        self.progress = {}

    async def start(self, headless: bool = True):
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=headless,
            args=['--no-sandbox', '--disable-dev-shm-usage']
        )
        self.context = await self.browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            locale='zh-CN',
            timezone_id='Asia/Shanghai',
        )
        self.page = await self.context.new_page()
        logger.info(f"猎聘采集器已启动 (headless={headless})")

    async def close(self):
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def random_sleep(self, min_s=1, max_s=3):
        await asyncio.sleep(min_s + (max_s - min_s) * (hash(str(time.time())) % 100) / 100)

    def load_existing_keys(self, db):
        if db:
            self.existing_keys = db.get_existing_keys()
            logger.info(f"去重键加载: {len(self.existing_keys)} 条")

    # ==================== 解析猎聘岗位卡片 ====================

    async def _parse_card(self, card, city: str) -> dict:
        """解析单个猎聘岗位卡片"""
        raw = {}
        try:
            # 主链接区域: a[data-nick="job-detail-job-info"]
            job_link = await card.query_selector('a[data-nick="job-detail-job-info"]')
            if job_link:
                # 岗位名称: .ellipsis-1 with title attribute
                name_el = await job_link.query_selector('.ellipsis-1[title]')
                if name_el:
                    raw['name'] = (await name_el.get_attribute('title') or '').strip()
                    # 去掉开头的"招聘"前缀
                    if raw['name'].startswith('招聘'):
                        raw['name'] = raw['name'][2:]

                # 获取所有span文本
                all_spans = await job_link.query_selector_all('span')
                span_texts = []
                for s in all_spans:
                    t = (await s.inner_text()).strip()
                    if t:
                        span_texts.append(t)

                # 薪资: 包含k/K/万 且有数字
                for t in span_texts:
                    if any(c.isdigit() for c in t) and ('k' in t.lower() or 'K' in t or '万' in t):
                        raw['salary_text'] = t
                        break

                # 经验 & 学历
                for t in span_texts:
                    if any(kw in t for kw in ['年', '经验', '应届']):
                        raw['experience'] = t
                    elif any(kw in t for kw in ['大专', '本科', '硕士', '博士', '学历', '中专', '高中', '统招']):
                        raw['education'] = t

                # 地区
                for t in span_texts:
                    if any(kw in t for kw in ['区', '路', '街道', '新区', '浦东', '朝阳', '海淀']):
                        raw['region'] = t
                        break
                if not raw.get('region'):
                    raw['region'] = city
            else:
                raw['name'] = ''
                raw['salary_text'] = ''
                raw['experience'] = ''
                raw['education'] = ''
                raw['region'] = city

            # 公司信息区: div[data-nick="job-detail-company-info"]
            comp_box = await card.query_selector('[data-nick="job-detail-company-info"]')
            if comp_box:
                comp_text = (await comp_box.inner_text()).strip()
                comp_lines = [l.strip() for l in comp_text.split('\n') if l.strip()]

                raw['company'] = comp_lines[0] if comp_lines else ''

                # 行业和规模可能在合并行中，如"交通/运输/仓储10000人以上"
                raw['industry'] = ''
                raw['scale'] = ''
                for line in comp_lines[1:]:
                    # 分离行业和规模: "交通/运输/仓储10000人以上"
                    scale_match = re.search(r'(.+?)(\d+人.*|\d+-\d+人.*|少于\d+人.*|规模.*)$', line)
                    if scale_match:
                        raw['industry'] = scale_match.group(1).strip()
                        raw['scale'] = scale_match.group(2).strip()
                    elif any(kw in line for kw in ['人', '规模']):
                        raw['scale'] = line
                    elif len(line) > 1:
                        raw['industry'] = line
            else:
                raw['company'] = ''

            # 福利标签
            welfare_els = await card.query_selector_all('[class*="tag"], [class*="welfare"]')
            welfares = []
            for w in welfare_els[:6]:
                t = (await w.inner_text()).strip()
                if t and len(t) < 15:
                    welfares.append(t)
            raw['welfare'] = ','.join(welfares)

            raw['city'] = city
            raw['type'] = raw.get('name', '')
            raw['skill'] = ''

            self.stats['cards'] += 1
            return clean_job(raw, data_source='liepin')

        except Exception as e:
            logger.debug(f"猎聘卡片解析失败: {e}")
            return None

    # ==================== 搜索 ====================

    async def search(self, city: str, city_code: str, keyword: str,
                     max_pages: int = 10) -> list:
        """搜索指定城市+关键词"""
        all_jobs = []
        liepin_city = LIEPIN_CITY_CODES.get(city, '010')

        for page_idx in range(0, max_pages):
            url = (f'https://www.liepin.com/zhaopin/'
                   f'?city={liepin_city}&key={quote(keyword)}'
                   f'&page={page_idx}&dq={liepin_city}')

            try:
                await self.page.goto(url, wait_until='domcontentloaded', timeout=20000)
                await self.random_sleep(2, 4)
                self.stats['pages'] += 1

                # 解析岗位卡片
                cards = await self.page.query_selector_all(
                    '.job-list-item, [class*="job-list"] > li, '
                    '[class*="job-card"], .job-info-box, '
                    'div[data-job-id], a[href*="/job/"]'
                )

                if not cards:
                    cards = await self.page.query_selector_all(
                        'li[class*="job"], div[class*="job-item"], '
                        '[class*="result"] li, .search-result-item'
                    )

                if not cards:
                    # 没有更多结果
                    break

                new_on_page = 0
                for card in cards:
                    job = await self._parse_card(card, city)
                    if job:
                        key = f"{job['name']}||{job['company']}||{job['city']}"
                        if key not in self.existing_keys:
                            self.existing_keys.add(key)
                            all_jobs.append(job)
                            new_on_page += 1
                            self.stats['saved'] += 1
                        else:
                            self.stats['skipped'] += 1

                logger.debug(f"  p{page_idx}: {len(cards)} cards, {new_on_page} new")

                if len(cards) < 15 or new_on_page == 0:
                    break

                await self.random_sleep(3, 8)

            except PWTimeout:
                logger.warning(f"  p{page_idx} timeout")
                break
            except Exception as e:
                logger.error(f"  p{page_idx} error: {e}")
                self.stats['errors'] += 1
                continue

        return all_jobs

    # ==================== 城市批量采集 ====================

    async def scrape_city(self, city: str, city_code: str, keywords: list,
                          target: int = None, db=None) -> list:
        """采集单个城市"""
        all_jobs = []
        logger.info(f"\n{'='*40}\n猎聘 [{city}]\n{'='*40}")

        for kw in keywords:
            if target and len(all_jobs) >= target:
                logger.info(f"  已达目标 {target}")
                break

            try:
                jobs = await self.search(city, city_code, kw, max_pages=8)
                all_jobs.extend(jobs)

                # 每30条写入数据库
                if db and len(all_jobs) % 30 == 0:
                    batch = all_jobs[-30:]
                    n = db.insert_batch(batch)
                    logger.debug(f"  写入 {n} 条")

            except Exception as e:
                logger.error(f"  [{city}] {kw}: {e}")
                continue

            await self.random_sleep(4, 10)

        # 写入剩余
        if db and all_jobs:
            remaining = all_jobs[-(len(all_jobs) % 50):]
            if not remaining and all_jobs:
                remaining = all_jobs[-50:]
            if remaining:
                db.insert_batch(remaining)

        logger.info(f"[{city}] 完成: {len(all_jobs)} 条 "
                     f"(pages:{self.stats['pages']} cards:{self.stats['cards']} "
                     f"saved:{self.stats['saved']})")
        return all_jobs

    async def scrape_cities(self, cities: dict, keywords: list = None,
                            db=None) -> dict:
        """批量采集"""
        if keywords is None:
            keywords = SEARCH_KEYWORDS

        self.load_existing_keys(db)
        results = {}

        for city, city_code in cities.items():
            # 确定目标量
            tier = 'tier34'
            for tname, tmap in [('tier1', TIER1_CITIES), ('new_tier1', NEW_TIER1_CITIES),
                                 ('tier2', TIER2_CITIES)]:
                if city in tmap:
                    tier = tname
                    break
            target = TIER_TARGETS.get(tier, 150)

            jobs = await self.scrape_city(city, city_code, keywords, target, db)
            results[city] = len(jobs)

            # 城市间延迟
            await self.random_sleep(8, 15)

        return results


# ==================== 同步入口 ====================

def scrape_liepin(cities: dict, keywords: list = None,
                  headless: bool = True, db=None) -> dict:
    """猎聘采集同步入口"""
    async def run():
        scraper = LiepinScraper()
        try:
            await scraper.start(headless=headless)
            results = await scraper.scrape_cities(cities, keywords, db=db)
            return results
        finally:
            await scraper.close()

    return asyncio.run(run())
