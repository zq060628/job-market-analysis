"""
BOSS直聘登录浏览器 — 使用系统Chrome避免被检测
"""
import asyncio
import sys
import os
from pathlib import Path
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright

LOG_FILE = Path(__file__).parent / 'logs' / 'login_browser.log'
LOG_FILE.parent.mkdir(exist_ok=True)


def log(msg):
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


async def main():
    log("BOSS直聘登录浏览器 (System Chrome)")

    session_dir = Path(__file__).parent / 'sessions'
    session_dir.mkdir(exist_ok=True)

    async with async_playwright() as p:
        # 使用系统Chrome（真实浏览器指纹，更难被检测）
        log("启动系统Chrome...")
        try:
            browser = await p.chromium.launch(
                channel='chrome',
                headless=False,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--start-maximized',
                ],
            )
        except Exception as e:
            log(f"系统Chrome启动失败: {e}")
            log("尝试使用Playwright自带Chromium...")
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

        log("访问BOSS直聘...")
        try:
            await page.goto(
                'https://www.zhipin.com/web/geek/job?query=Java&city=100010000',
                wait_until='domcontentloaded', timeout=30000
            )
        except Exception as e:
            log(f"页面加载失败: {e}")
            await browser.close()
            return None

        await asyncio.sleep(3)
        current_url = page.url
        log(f"当前URL: {current_url[:100]}")

        # 检查403
        if '403' in current_url:
            log("[X] BOSS直聘返回403禁止访问!")
            log("    可能原因: IP被标记 / 浏览器指纹被识别")
            log("    建议: 切换网络或使用VPN后再试")
            await asyncio.sleep(5)
            await browser.close()
            return None

        # 检查登录状态
        cards = await page.query_selector_all(
            '.job-card-wrapper, .job-list-box li, [class*="job-card"]'
        )

        if len(cards) > 0:
            log(f"[OK] 已有登录态! 检测到 {len(cards)} 个岗位")
        else:
            log("需要登录，跳转登录页...")
            try:
                await page.goto(
                    'https://www.zhipin.com/web/user/',
                    wait_until='domcontentloaded', timeout=20000
                )
            except:
                pass
            await asyncio.sleep(3)

            log("=" * 40)
            log(">>> 请在浏览器中登录BOSS直聘 <<<")
            log(">>> 微信扫码 / 手机号 / 账号密码 <<<")
            log(">>> 等待中 (最多5分钟)... <<<")
            log("=" * 40)

            for i in range(150):
                await asyncio.sleep(2)
                try:
                    await page.goto(
                        'https://www.zhipin.com/web/geek/job?query=Java&city=100010000',
                        wait_until='domcontentloaded', timeout=10000
                    )
                    await asyncio.sleep(1)

                    if '403' in page.url:
                        log("[X] 仍被403拦截")
                        break

                    cards = await page.query_selector_all(
                        '.job-card-wrapper, .job-list-box li'
                    )
                    if len(cards) > 0:
                        log(f"[OK] 登录成功! {len(cards)} 个岗位")
                        break
                except:
                    pass

                if i % 15 == 14:
                    log(f"  等待中... ({(i+1)*2}s)")

        # 保存会话
        await asyncio.sleep(2)
        session_file = session_dir / 'zhipin_session.json'
        await context.storage_state(path=str(session_file))
        log(f"[OK] 会话已保存 ({session_file.stat().st_size/1024:.1f} KB)")

        await browser.close()
        log("[SUCCESS] 完成!")
        return str(session_file)


if __name__ == '__main__':
    result = asyncio.run(main())
    if result:
        print(f"\n[SUCCESS] 可以开始采集了!")
    else:
        print(f"\n[FAILED] 登录失败，请查看日志")
