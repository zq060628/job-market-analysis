"""
基于登录会话的招聘数据采集器
使用 Playwright + 已保存的登录状态进行数据采集
"""
import asyncio
import json
import logging
import time
import random
from pathlib import Path
from datetime import datetime
from urllib.parse import quote

from playwright.async_api import async_playwright, TimeoutError as PWTimeout

from .config import (
    random_ua, SEARCH_KEYWORDS, ALL_CITIES,
    TIER1_CITIES, NEW_TIER1_CITIES, TIER2_CITIES, TIER34_CITIES,
    TIER_TARGETS, PROGRESS_DIR,
)
from .cleaner import clean_job, parse_salary_range
from .session_manager import get_session_file, has_session

logger = logging.getLogger('scraper.session_scraper')


class SessionBasedScraper:
    """基于登录会话的采集器"""

    def __init__(self, platform: str = 'zhipin'):
        """
        platform: 'zhipin' | 'liepin'
        """
        self.platform = platform
        self.browser = None
        self.context = None
        self.page = None
        self.existing_keys = set()
        self.jobs_collected = []
        self.stats = {'pages': 0, 'cards': 0, 'saved': 0, 'skipped': 0}
        self.progress = {}
        self.paused = False

    async def start(self, headless: bool = True):
        """启动浏览器并加载会话"""
        session_file = get_session_file(self.platform)
        if not session_file.exists():
            raise RuntimeError(
                f"未找到{self.platform}的登录会话!\n"
                f"请先运行: python -m scraper.session_manager {self.platform}"
            )

        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=headless,
            args=[
                '--disable-blink-features=AutomationControlled',
                '--no-sandbox',
                '--disable-dev-shm-usage',
            ]
        )

        self.context = await self.browser.new_context(
            storage_state=str(session_file),
            user_agent=random_ua(),
            viewport={'width': 1920, 'height': 1080},
            locale='zh-CN',
            timezone_id='Asia/Shanghai',
        )

        # 反检测注入
        await self.context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => false });
            window.chrome = { runtime: {} };
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5]
            });
        """)

        self.page = await self.context.new_page()
        logger.info(f"{self.platform} 浏览器已启动 (session loaded)")

    async def close(self):
        """关闭"""
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
        self._save_progress()

    async def random_delay(self, min_s=1.0, max_s=4.0):
        """随机等待"""
        delay = random.uniform(min_s, max_s)
        await asyncio.sleep(delay)

    def load_existing_keys(self, db):
        """加载已有岗位去重键"""
        if db:
            self.existing_keys = db.get_existing_keys()
            logger.info(f"去重键已加载: {len(self.existing_keys)} 条")

    # ==================== 进度管理 ====================

    def _progress_path(self) -> Path:
        return Path(PROGRESS_DIR) / f'{self.platform}_scrape_progress.json'

    def _load_progress(self):
        p = self._progress_path()
        if p.exists():
            self.progress = json.loads(p.read_text(encoding='utf-8'))
        else:
            self.progress = {
                'completed_cities': {},
                'total_collected': 0,
                'started_at': None,
                'last_update': None,
            }

    def _save_progress(self):
        self.progress['last_update'] = datetime.now().isoformat()
        self._progress_path().write_text(
            json.dumps(self.progress, ensure_ascii=False, indent=2),
            encoding='utf-8'
        )

    # ==================== 页面解析 ====================

    async def _parse_zhipin_card(self, card, city: str) -> dict:
        """解析BOSS直聘岗位卡片"""
        raw = {}
        try:
            # 岗位名称
            el = await card.query_selector('.job-name, [class*="job-name"]')
            raw['name'] = (await el.inner_text()).strip() if el else ''

            # 薪资
            el = await card.query_selector('.salary, .red, [class*="salary"]')
            raw['salary_text'] = (await el.inner_text()).strip() if el else ''

            # 公司
            el = await card.query_selector('.company-name a, [class*="company-name"] a, [class*="company"] a')
            raw['company'] = (await el.inner_text()).strip() if el else ''

            # 公司信息（行业/规模）
            el = await card.query_selector('.company-info, .company-text, [class*="company-info"]')
            if el:
                info = (await el.inner_text()).strip()
                parts = [p.strip() for p in info.replace('\n', ' ').split(' ') if p.strip()]
                # 通常: 行业 融资/上市 规模
                # 找包含"人"的作为规模
                for p in parts:
                    if '人' in p and any(c.isdigit() for c in p):
                        raw['scale'] = p
                        break
                # 第一个不含数字的作为行业
                for p in parts:
                    if p and not any(c.isdigit() for c in p) and p not in ['不需要融资', '未融资', '已上市', '天使轮', 'A轮', 'B轮', 'C轮', 'D轮']:
                        raw['industry'] = p
                        break

            # 地区/经验/学历标签
            tags_el = await card.query_selector_all('.job-info .tag-item, .tag-list li, [class*="tag"]')
            tags = []
            for t in tags_el:
                txt = (await t.inner_text()).strip()
                if txt:
                    tags.append(txt)

            raw['region'] = tags[0] if len(tags) > 0 else ''
            raw['experience'] = tags[1] if len(tags) > 1 else ''
            raw['education'] = tags[2] if len(tags) > 2 else ''

            # 技能标签
            skill_tags = tags[3:] if len(tags) > 3 else []
            raw['skill'] = ','.join(skill_tags)

            # 福利
            welfare_els = await card.query_selector_all('.info-desc .tag-item, [class*="tag"]')
            welfares = []
            for w in welfare_els[:6]:
                txt = (await w.inner_text()).strip()
                if txt:
                    welfares.append(txt)
            raw['welfare'] = ','.join(welfares)

            raw['city'] = city
            raw['type'] = raw.get('name', '')

            self.stats['cards'] += 1
            return clean_job(raw, data_source='boss_zhipin')

        except Exception as e:
            logger.debug(f"卡片解析失败: {e}")
            return None

    async def _parse_liepin_card(self, card, city: str) -> dict:
        """解析猎聘岗位卡片"""
        raw = {}
        try:
            el = await card.query_selector('[class*="job-title"], [class*="job-name"], h3 a')
            raw['name'] = (await el.inner_text()).strip() if el else ''

            el = await card.query_selector('[class*="salary"], [class*="pay"]')
            raw['salary_text'] = (await el.inner_text()).strip() if el else ''

            el = await card.query_selector('[class*="company-name"], [class*="company"] a')
            raw['company'] = (await el.inner_text()).strip() if el else ''

            el = await card.query_selector('[class*="job-detail"], [class*="requirement"]')
            if el:
                detail = (await el.inner_text()).strip()
                parts = [p.strip() for p in detail.replace('|', '/').replace('·', '/').split('/')]
                raw['experience'] = parts[0] if len(parts) > 0 else ''
                raw['education'] = parts[1] if len(parts) > 1 else ''
                raw['region'] = parts[2] if len(parts) > 2 else ''

            raw['city'] = city
            raw['type'] = raw.get('name', '')
            raw['industry'] = ''
            raw['scale'] = ''

            self.stats['cards'] += 1
            return clean_job(raw, data_source='liepin')

        except Exception as e:
            logger.debug(f"卡片解析失败: {e}")
            return None

    # ==================== 搜索采集 ====================

    async def search_zhipin(self, city: str, city_code: str, keyword: str,
                            max_pages: int = 10) -> list:
        """BOSS直聘搜索"""
        all_jobs = []

        for page_num in range(1, max_pages + 1):
            url = (f'https://www.zhipin.com/web/geek/job'
                   f'?query={quote(keyword)}&city={city_code}&page={page_num}')

            try:
                await self.page.goto(url, wait_until='domcontentloaded', timeout=20000)
                await self.random_delay(2, 4)
                self.stats['pages'] += 1

                # 检查是否被登出/拦截
                content = await self.page.content()
                if '登录' in content[:500] and 'boss' in content[:1000].lower():
                    logger.warning(f"[{city}] 登录态失效，请重新登录")
                    self.paused = True
                    break
                if '安全验证' in content:
                    logger.warning(f"[{city}] 触发安全验证，等待60秒...")
                    await asyncio.sleep(60)
                    continue

                # 解析岗位卡片
                cards = await self.page.query_selector_all(
                    '.job-card-wrapper, .job-list-box > li, [class*="job-card"]'
                )
                if not cards:
                    break

                for card in cards:
                    job = await self._parse_zhipin_card(card, city)
                    if job:
                        key = f"{job['name']}||{job['company']}||{job['city']}"
                        if key not in self.existing_keys:
                            self.existing_keys.add(key)
                            all_jobs.append(job)
                            self.stats['saved'] += 1
                        else:
                            self.stats['skipped'] += 1

                logger.debug(f"   p{page_num}: {len(cards)} cards, {len(all_jobs)} new")

                if len(cards) < 10:
                    break

                await self.random_delay(3, 8)

            except PWTimeout:
                logger.warning(f"   p{page_num} timeout")
                break
            except Exception as e:
                logger.error(f"   p{page_num} error: {e}")
                continue

        return all_jobs

    async def search_liepin(self, city: str, city_code: str, keyword: str,
                            max_pages: int = 10) -> list:
        """猎聘搜索"""
        all_jobs = []
        # 猎聘城市编码不同
        liepin_city_map = {
            '北京': '010', '上海': '020', '广州': '0502', '深圳': '0501',
            '杭州': '0702', '成都': '2802', '武汉': '1702', '南京': '0602',
        }
        lpc = liepin_city_map.get(city, '010')

        for page_num in range(0, max_pages):
            url = (f'https://www.liepin.com/zhaopin/'
                   f'?city={lpc}&key={quote(keyword)}&page={page_num}')

            try:
                await self.page.goto(url, wait_until='domcontentloaded', timeout=20000)
                await self.random_delay(3, 5)
                self.stats['pages'] += 1

                cards = await self.page.query_selector_all(
                    '.job-list-item, [class*="job-list"] > li, [class*="job-list-item"]'
                )
                if not cards:
                    break

                for card in cards:
                    job = await self._parse_liepin_card(card, city)
                    if job:
                        key = f"{job['name']}||{job['company']}||{job['city']}"
                        if key not in self.existing_keys:
                            self.existing_keys.add(key)
                            all_jobs.append(job)
                            self.stats['saved'] += 1

                if len(cards) < 10:
                    break

                await self.random_delay(5, 10)

            except Exception as e:
                logger.error(f"猎聘 [{city}] {keyword} p{page_num}: {e}")
                continue

        return all_jobs

    # ==================== 批量采集 ====================

    async def scrape_city(self, city: str, city_code: str, keywords: list,
                          target: int = None, db=None) -> list:
        """采集单个城市"""
        all_jobs = []
        logger.info(f"\n{'='*40}\n[{self.platform}] {city}\n{'='*40}")

        search_fn = self.search_zhipin if self.platform == 'zhipin' else self.search_liepin

        for kw in keywords:
            if target and len(all_jobs) >= target:
                logger.info(f"  已达目标 {target}，停止")
                break
            if self.paused:
                break

            try:
                jobs = await search_fn(city, city_code, kw, max_pages=5)
                all_jobs.extend(jobs)

                # 定期写入数据库
                if db and len(all_jobs) % 20 == 0:
                    recent = all_jobs[-20:]
                    db.insert_batch(recent)
                    logger.debug(f"  写入 {len(recent)} 条")

            except Exception as e:
                logger.error(f"  [{city}] {kw}: {e}")
                continue

            await self.random_delay(5, 12)

        # 写入剩余
        if db and all_jobs:
            remaining = all_jobs[-(len(all_jobs) % 30):]
            if not remaining:
                remaining = all_jobs[-30:] if len(all_jobs) >= 30 else all_jobs
            if remaining:
                db.insert_batch(remaining)

        logger.info(f"[{city}] 完成: {len(all_jobs)} 条 "
                     f"(pages:{self.stats['pages']} cards:{self.stats['cards']} "
                     f"saved:{self.stats['saved']} skipped:{self.stats['skipped']})")
        return all_jobs

    async def scrape_cities(self, cities: dict, keywords: list = None,
                            db=None) -> dict:
        """批量采集城市"""
        if keywords is None:
            keywords = SEARCH_KEYWORDS

        self._load_progress()
        self.load_existing_keys(db)

        if not self.progress.get('started_at'):
            self.progress['started_at'] = datetime.now().isoformat()

        results = {}

        for city, city_code in cities.items():
            if city in self.progress.get('completed_cities', {}):
                logger.info(f"跳过已完成: {city}")
                continue
            if self.paused:
                break

            tier = 'unknown'
            for tname, tmap in [('tier1', TIER1_CITIES), ('new_tier1', NEW_TIER1_CITIES),
                                 ('tier2', TIER2_CITIES), ('tier34', TIER34_CITIES)]:
                if city in tmap:
                    tier = tname
                    break

            target = TIER_TARGETS.get(tier, 500)
            jobs = await self.scrape_city(city, city_code, keywords, target, db)
            results[city] = len(jobs)

            self.progress['completed_cities'][city] = len(jobs)
            self.progress['total_collected'] += len(jobs)
            self._save_progress()

            # 城市间长延迟
            await self.random_delay(15, 30)

        return results


# ==================== 便捷入口 ====================

async def run_scrape(platform: str, cities: dict, keywords: list = None,
                     headless: bool = True, db=None) -> dict:
    """运行采集的便捷入口"""
    scraper = SessionBasedScraper(platform)
    try:
        await scraper.start(headless=headless)
        results = await scraper.scrape_cities(cities, keywords, db=db)
        return results
    finally:
        await scraper.close()


def scrape_with_session(platform: str, cities: dict, keywords: list = None,
                        headless: bool = True, db=None) -> dict:
    """同步入口"""
    return asyncio.run(run_scrape(platform, cities, keywords, headless, db))
