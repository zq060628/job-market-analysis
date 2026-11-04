"""
使用用户的真实Chrome Profile访问BOSS直聘
请先关闭所有Chrome窗口再运行
"""
import asyncio, os
from pathlib import Path
from playwright.async_api import async_playwright

USER_DATA = os.path.expandvars(r'%LOCALAPPDATA%\Google\Chrome\User Data')

async def test():
    print(f'Chrome profile: {USER_DATA}')
    print(f'Exists: {Path(USER_DATA).exists()}')
    if not Path(USER_DATA).exists():
        print('[FAIL] Chrome not installed at default location')
        return

    async with async_playwright() as p:
        browser = await p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA,
            headless=False,
            channel='chrome',
            args=['--disable-blink-features=AutomationControlled'],
            viewport={'width': 1920, 'height': 1080},
            locale='zh-CN',
        )

        page = browser.pages[0] if browser.pages else await browser.new_page()

        print('Accessing BOSS直聘 search page...')
        await page.goto(
            'https://www.zhipin.com/web/geek/job?query=java&city=100010000',
            timeout=30000
        )
        await asyncio.sleep(4)

        content = await page.content()
        url = page.url
        print(f'URL: {url[:100]}')
        print(f'Page size: {len(content)} chars')

        if '403' in url:
            print('[FAIL] 403 Forbidden - IP still blocked')
        elif 'login' in url.lower() or 'passport' in url.lower():
            print('[FAIL] Need to login in the browser window')
            print('Please login manually, then press Enter...')
            input()
            await page.goto(
                'https://www.zhipin.com/web/geek/job?query=java&city=100010000',
                timeout=30000
            )
            await asyncio.sleep(3)

        # Recheck
        cards = await page.query_selector_all(
            '.job-card-wrapper, .job-list-box li, [class*="job-card"]'
        )
        print(f'Job cards found: {len(cards)}')

        if len(cards) > 0:
            names = []
            for card in cards[:5]:
                try:
                    name_el = await card.query_selector('[class*="job-name"], [class*="title"]')
                    if name_el:
                        names.append((await name_el.text_content()).strip()[:50])
                except:
                    pass
            print(f'Sample: {names}')

            # Save session
            session_dir = Path(__file__).parent / 'sessions'
            session_dir.mkdir(parents=True, exist_ok=True)
            await browser.storage_state(path=str(session_dir / 'zhipin_chrome.json'))
            print('[OK] Session saved! Ready for scraping.')
        else:
            print('[FAIL] No job cards found.')

        await browser.close()

asyncio.run(test())
