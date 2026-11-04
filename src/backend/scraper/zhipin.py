"""
BOSS直聘爬虫 (zhipin.com)
使用 Playwright 浏览器自动化采集
"""
import time
import random
import json
import logging
import asyncio
from datetime import date
from pathlib import Path

from playwright.async_api import async_playwright, TimeoutError as PWTimeout

from .config import (
    random_ua, random_delay, MAX_RETRIES, MAX_PAGES_PER_SEARCH,
)
from .cleaner import clean_job

logger = logging.getLogger('scraper.zhipin')

BASE_URL = 'https://www.zhipin.com'
SEARCH_URL = f'{BASE_URL}/web/geek/job'


class BossZhipinScraper:
    """BOSS直聘爬虫"""

    def __init__(self, headless: bool = True):
        self.headless = headless
        self.browser = None
        self.context = None
        self.page = None
        self.jobs_collected = []
        self.existing_keys = set()

    async def start(self):
        """启动浏览器"""
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=self.headless,
            args=[
                '--disable-blink-features=AutomationControlled',
                '--no-sandbox',
                '--disable-dev-shm-usage',
                '--disable-web-security',
                '--disable-features=IsolateOrigins,site-per-process',
            ]
        )
        self.context = await self.browser.new_context(
            user_agent=random_ua(),
            viewport={'width': 1920, 'height': 1080},
            locale='zh-CN',
            timezone_id='Asia/Shanghai',
        )
        # 反检测脚本
        await self.context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => false });
            window.chrome = { runtime: {} };
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
            Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh'] });
        """)
        self.page = await self.context.new_page()
        logger.info("BOSS直聘浏览器已启动")

    async def close(self):
        """关闭浏览器"""
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def random_sleep(self, min_s=1, max_s=3):
        """随机等待（模拟人类行为）"""
        await asyncio.sleep(random.uniform(min_s, max_s))

    async def safe_goto(self, url: str, timeout: int = 30000) -> bool:
        """安全访问页面"""
        for attempt in range(MAX_RETRIES):
            try:
                await self.page.goto(url, wait_until='domcontentloaded', timeout=timeout)
                await self.random_sleep(2, 4)
                # 检查是否被拦截
                content = await self.page.content()
                if '安全验证' in content or '访问限制' in content or '您的IP' in content:
                    logger.warning(f"页面被拦截，等待后重试... (attempt {attempt+1})")
                    await asyncio.sleep(30 * (attempt + 1))
                    continue
                if '登录' in content and '密码' in content and attempt == 0:
                    logger.warning("需要登录，等待60秒手动登录...")
                    await asyncio.sleep(60)
                    continue
                return True
            except PWTimeout:
                logger.warning(f"页面加载超时 (attempt {attempt+1}/{MAX_RETRIES})")
                await asyncio.sleep(10 * (attempt + 1))
            except Exception as e:
                logger.error(f"页面访问失败: {e}")
                await asyncio.sleep(5)
        return False

    async def load_existing_keys(self, db):
        """加载已有岗位去重键"""
        self.existing_keys = db.get_existing_keys()
        logger.info(f"已加载 {len(self.existing_keys)} 条已有岗位去重键")

    async def scroll_page(self):
        """模拟人类滚动"""
        for _ in range(random.randint(1, 3)):
            scroll_y = random.randint(300, 800)
            await self.page.evaluate(f'window.scrollBy(0, {scroll_y})')
            await self.random_sleep(0.5, 1.5)

    async def parse_job_cards(self, city: str) -> list:
        """解析当前页面的岗位卡片"""
        jobs = []
        try:
            # 等待岗位列表加载
            await self.page.wait_for_selector('.job-card-wrapper, .job-list-box li, [class*="job-card"]',
                                              timeout=10000)

            cards = await self.page.query_selector_all('.job-card-wrapper, .job-list-box > li')

            for card in cards:
                try:
                    job = await self._parse_card(card, city)
                    if job:
                        jobs.append(job)
                except Exception as e:
                    logger.debug(f"解析卡片失败: {e}")
                    continue

        except PWTimeout:
            # 可能没有结果
            logger.debug("未找到岗位卡片")
        except Exception as e:
            logger.error(f"解析页面失败: {e}")

        return jobs

    async def _parse_card(self, card, city: str) -> dict:
        """解析单个岗位卡片"""
        raw = {}

        # 岗位名称
        try:
            name_el = await card.query_selector('.job-name, .job-title, [class*="job-name"]')
            raw['name'] = (await name_el.text_content()).strip() if name_el else ''
        except:
            raw['name'] = ''

        # 薪资
        try:
            salary_el = await card.query_selector('.salary, .red, [class*="salary"]')
            raw['salary_text'] = (await salary_el.text_content()).strip() if salary_el else ''
        except:
            raw['salary_text'] = ''

        # 公司名
        try:
            comp_el = await card.query_selector('.company-name a, .company-text a, [class*="company"] a')
            raw['company'] = (await comp_el.text_content()).strip() if comp_el else ''
        except:
            raw['company'] = ''

        # 公司行业/规模
        try:
            info_el = await card.query_selector('.company-info, .company-text p, [class*="company-info"]')
            if info_el:
                info_text = (await info_el.text_content()).strip()
                # 解析 "互联网 / 不需要融资 / 100-499人"
                parts = [p.strip() for p in info_text.replace('·', '/').split('/')]
                raw['industry'] = parts[0] if len(parts) > 0 else ''
                raw['scale'] = parts[-1] if '人' in (parts[-1] if parts else '') else ''
            else:
                raw['industry'] = ''
                raw['scale'] = ''
        except:
            raw['industry'] = ''
            raw['scale'] = ''

        # 地区
        try:
            area_el = await card.query_selector('.job-area, [class*="job-area"]')
            raw['region'] = (await area_el.text_content()).strip() if area_el else ''
        except:
            raw['region'] = ''

        # 标签（学历、经验等）
        try:
            tag_els = await card.query_selector_all('.job-info .tag-item, .job-info li, [class*="tag"]')
            tags = []
            for tag_el in tag_els:
                t = (await tag_el.text_content()).strip()
                if t:
                    tags.append(t)
            # 通常顺序为: 经验 | 学历 | ...
            if len(tags) >= 1:
                raw['experience'] = tags[0]
            if len(tags) >= 2:
                raw['education'] = tags[1]
            if len(tags) > 2:
                raw['skill'] = ','.join(tags[2:])
        except:
            pass

        # 福利
        try:
            welfare_els = await card.query_selector_all('.info-desc .tag-item, [class*="welfare"] span')
            welfares = []
            for w_el in welfare_els[:8]:
                w = (await w_el.text_content()).strip()
                if w:
                    welfares.append(w)
            raw['welfare'] = ','.join(welfares)
        except:
            raw['welfare'] = ''

        raw['city'] = city
        raw['type'] = raw.get('name', '')

        # 清洗
        return clean_job(raw, data_source='boss_zhipin')

    async def search_city_keyword(self, city: str, city_code: str, keyword: str,
                                  max_pages: int = MAX_PAGES_PER_SEARCH) -> list:
        """在指定城市搜索指定关键词"""
        all_jobs = []
        from urllib.parse import quote

        for page_num in range(1, max_pages + 1):
            url = f'{SEARCH_URL}?query={quote(keyword)}&city={city_code}&page={page_num}'

            if page_num == 1:
                logger.info(f"  [{city}] 搜索: {keyword}")
            else:
                logger.debug(f"  [{city}] {keyword} page {page_num}")

            success = await self.safe_goto(url)
            if not success:
                break

            await self.scroll_page()

            jobs = await self.parse_job_cards(city)
            if not jobs:
                # 没有更多结果了
                break

            # 去重
            new_jobs = []
            for job in jobs:
                key = f"{job['name']}||{job['company']}||{job['city']}"
                if key not in self.existing_keys:
                    self.existing_keys.add(key)
                    new_jobs.append(job)

            all_jobs.extend(new_jobs)
            logger.debug(f"    第{page_num}页: 获取{len(jobs)}条, 新增{len(new_jobs)}条")

            # 如果本页结果不足，说明到底了
            if len(jobs) < 10:
                break

            # 随机延迟
            await self.random_sleep(3, 7)

        if all_jobs:
            logger.info(f"  [{city}] {keyword}: 共获取 {len(all_jobs)} 条新岗位")
        return all_jobs

    async def scrape_city(self, city: str, city_code: str, keywords: list,
                          target: int = None, db=None) -> list:
        """
        采集一个城市的所有关键词岗位
        """
        all_jobs = []
        logger.info(f"\n{'='*50}\n开始采集: {city} (code={city_code})\n{'='*50}")

        for kw in keywords:
            if target and len(all_jobs) >= target:
                logger.info(f"  [{city}] 已达到目标 {target} 条，停止")
                break

            try:
                jobs = await self.search_city_keyword(city, city_code, kw, max_pages=5)
                all_jobs.extend(jobs)

                # 每采集一定量就写入数据库
                if db and len(all_jobs) >= 50:
                    db.insert_batch(all_jobs[-50:])
                    logger.debug(f"  已写入数据库 (累计 {len(all_jobs)} 条)")

            except Exception as e:
                logger.error(f"  [{city}] {kw} 搜索异常: {e}")
                await self.random_sleep(5, 10)
                continue

            # 关键词间延迟
            await self.random_sleep(5, 10)

        # 写入剩余数据
        if db and all_jobs:
            remaining = all_jobs[-(len(all_jobs) % 50):] if len(all_jobs) >= 50 else all_jobs
            if remaining:
                db.insert_batch(remaining)

        logger.info(f"[{city}] 采集完成: 共 {len(all_jobs)} 条")
        self.jobs_collected.extend(all_jobs)
        return all_jobs

    async def scrape_cities(self, cities: dict, keywords: list, db=None) -> dict:
        """
        批量采集多个城市
        返回 {city: count} 的结果
        """
        results = {}
        await self.start()
        try:
            if db:
                await self.load_existing_keys(db)

            for city, city_code in cities.items():
                jobs = await self.scrape_city(city, city_code, keywords, db=db)
                results[city] = len(jobs)
                # 城市间较长延迟
                await self.random_sleep(10, 20)
        finally:
            await self.close()

        return results


# 同步入口（方便Django manage.py调用）
def scrape_zhipin(cities: dict, keywords: list, headless: bool = True, db=None) -> dict:
    """BOSS直聘采集同步入口"""
    scraper = BossZhipinScraper(headless=headless)
    return asyncio.run(scraper.scrape_cities(cities, keywords, db=db))
