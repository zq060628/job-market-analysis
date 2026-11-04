"""测试拦截browser-check脚本"""
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from playwright.async_api import async_playwright

async def test():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=['--no-sandbox'])
        ctx = await browser.new_context(viewport={'width':1920,'height':1080}, locale='zh-CN')
        page = await ctx.new_page()

        # BLOCK browser-check
        await page.route('**/browser-check*.js', lambda route: route.abort())
        await page.route('**/browser-check-v2.js', lambda route: route.abort())

        url = 'https://www.zhipin.com/web/geek/job?query=java&city=101010100&page=1'
        print(f'GET {url}')
        await page.goto(url, wait_until='domcontentloaded', timeout=25000)
        await asyncio.sleep(6)

        url_final = page.url
        content = await page.content()
        print(f'URL: {url_final[:120]}')
        print(f'Size: {len(content)} chars')

        if '403' in url_final:
            print('[FAIL] 403')
        else:
            cards = await page.query_selector_all('.job-card-wrapper, .job-list-box li, [class*="job-card"]')
            print(f'Job cards: {len(cards)}')
            if cards:
                for card in cards[:5]:
                    try:
                        name_el = await card.query_selector('.job-name, [class*="job-name"]')
                        sal_el = await card.query_selector('.salary, .red')
                        name = (await name_el.inner_text()).strip() if name_el else ''
                        sal = (await sal_el.inner_text()).strip() if sal_el else ''
                        print(f'  {name[:40]} | {sal}')
                    except:
                        pass
            else:
                text = await page.evaluate('document.body.innerText')
                print(f'Body text: {text[:400]}')
        await browser.close()

asyncio.run(test())
