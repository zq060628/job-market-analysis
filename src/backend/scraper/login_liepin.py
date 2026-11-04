"""
猎聘网 (liepin.com) 登录浏览器
"""
import asyncio
import sys
import os
from pathlib import Path
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright

LOG_FILE = Path(__file__).parent / 'logs' / 'login_liepin.log'
LOG_FILE.parent.mkdir(exist_ok=True)


def log(msg):
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


async def main():
    log("猎聘网登录浏览器")

    session_dir = Path(__file__).parent / 'sessions'
    session_dir.mkdir(exist_ok=True)

    async with async_playwright() as p:
        log("启动Chrome...")
        browser = await p.chromium.launch(
            headless=False,
            args=[
                '--disable-blink-features=AutomationControlled',
                '--no-sandbox',
                '--start-maximized',
            ],
        )

        context = await browser.new_context(
            viewport=None,
            locale='zh-CN',
            timezone_id='Asia/Shanghai',
        )

        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => false });
            window.chrome = { runtime: {} };
            Object.defineProperty(navigator, 'plugins', { get: () => [1,2,3,4,5] });
            Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN','zh','en'] });
        """)

        page = await context.new_page()

        # 测试搜索页
        log("访问猎聘搜索页...")
        await page.goto(
            'https://www.liepin.com/zhaopin/?city=010&key=java',
            wait_until='domcontentloaded', timeout=30000
        )
        await asyncio.sleep(5)

        current_url = page.url
        content = await page.content()
        log(f"URL: {current_url[:100]}")
        log(f"页面大小: {len(content)} 字符")

        # 检查是否有岗位
        cards = await page.query_selector_all(
            '.job-list-item, [class*="job-list"] li, [class*="job-card"], '
            '[class*="job-item"], .job-info'
        )
        log(f"找到 {len(cards)} 个岗位元素")

        if len(cards) == 0:
            # 检查是否需要登录
            if 'login' in current_url.lower() or '登录' in content[:2000]:
                log("需要登录，跳转登录页...")
                await page.goto('https://www.liepin.com/login/', wait_until='domcontentloaded', timeout=20000)
                await asyncio.sleep(3)
                log(">>> 请在浏览器中登录猎聘 <<<")
                log(">>> 等待中 (最多5分钟)... <<<")

                for i in range(150):
                    await asyncio.sleep(2)
                    try:
                        await page.goto(
                            'https://www.liepin.com/zhaopin/?city=010&key=java',
                            wait_until='domcontentloaded', timeout=10000
                        )
                        await asyncio.sleep(2)
                        cards = await page.query_selector_all(
                            '[class*="job-list"] li, [class*="job-item"], [class*="job-card"]'
                        )
                        if len(cards) > 0:
                            log(f"[OK] 登录成功! {len(cards)} 个岗位元素")
                            break
                    except:
                        pass

                    if i % 15 == 14:
                        log(f"  等待中... ({(i+1)*2}s)")

        # 尝试提取一些岗位看看
        if len(cards) > 0:
            log("页面中的岗位文本预览:")
            for idx, card in enumerate(cards[:5]):
                try:
                    txt = (await card.inner_text()).strip()[:120]
                    log(f"  [{idx+1}] {txt}")
                except:
                    pass

        # 保存会话
        await asyncio.sleep(2)
        session_file = session_dir / 'liepin_session.json'
        await context.storage_state(path=str(session_file))
        log(f"[OK] 会话已保存 ({session_file.stat().st_size/1024:.1f} KB)")

        await browser.close()
        log("[SUCCESS] 完成!")
        return str(session_file)


if __name__ == '__main__':
    result = asyncio.run(main())
    if result:
        print(f"\n[SUCCESS] 猎聘会话就绪!")
    else:
        print(f"\n[FAILED] 登录失败")
