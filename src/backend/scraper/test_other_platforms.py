"""
测试猎聘、智联招聘 — Playwright方案
"""
import asyncio
import sys
sys.path.insert(0, '.')

from playwright.async_api import async_playwright
from config import random_ua


async def test_liepin():
    """测试猎聘"""
    print("\n" + "="*50)
    print("猎聘 (liepin.com) Playwright 测试")
    print("="*50)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=['--disable-blink-features=AutomationControlled', '--no-sandbox']
        )
        context = await browser.new_context(
            user_agent=random_ua(),
            viewport={'width': 1920, 'height': 1080},
            locale='zh-CN',
        )
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => false });
        """)

        page = await context.new_page()

        try:
            url = 'https://www.liepin.com/zhaopin/?city=010&key=java'
            print(f"访问: {url}")
            await page.goto(url, wait_until='domcontentloaded', timeout=30000)
            await asyncio.sleep(5)

            content = await page.content()
            print(f"页面长度: {len(content)} 字符")

            if '安全验证' in content or 'verify' in content.lower():
                print("[!] 触发安全验证!")
            elif 'job' in content.lower() and len(content) > 5000:
                print("[OK] 页面有内容!")
                # 检查岗位相关元素
                try:
                    titles = await page.eval_on_selector_all(
                        '[class*="job"], [class*="title"], h3, [class*="name"]',
                        'els => [...new Set(els.slice(0,10).map(el => el.textContent.trim()).filter(t => t.length > 2 && t.length < 80))]'
                    )
                    print(f"提取到的文本: {titles[:8]}")
                except Exception as e:
                    print(f"提取失败: {e}")

            await page.screenshot(path='liepin_screenshot.png')
            print("已截图: liepin_screenshot.png")

        except Exception as e:
            print(f"[X] 错误: {e}")
        finally:
            await browser.close()


async def test_zhaopin():
    """测试智联招聘"""
    print("\n" + "="*50)
    print("智联招聘 (zhaopin.com) Playwright 测试")
    print("="*50)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=['--disable-blink-features=AutomationControlled', '--no-sandbox']
        )
        context = await browser.new_context(
            user_agent=random_ua(),
            viewport={'width': 1920, 'height': 1080},
            locale='zh-CN',
        )
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => false });
        """)

        page = await context.new_page()

        try:
            url = 'https://www.zhaopin.com/sou/?kw=java&city=530'
            print(f"访问: {url}")
            await page.goto(url, wait_until='domcontentloaded', timeout=30000)
            await asyncio.sleep(5)

            content = await page.content()
            print(f"页面长度: {len(content)} 字符")

            if '安全验证' in content or 'verify' in content.lower():
                print("[!] 触发安全验证!")
            elif 'job' in content.lower() and len(content) > 5000:
                print("[OK] 页面有内容!")
                try:
                    titles = await page.eval_on_selector_all(
                        '[class*="job"], [class*="title"], h3, [class*="name"], a[href*="job"]',
                        'els => [...new Set(els.slice(0,10).map(el => el.textContent.trim()).filter(t => t.length > 2 && t.length < 80))]'
                    )
                    print(f"提取到的文本: {titles[:8]}")
                except Exception as e:
                    print(f"提取失败: {e}")

            await page.screenshot(path='zhaopin_screenshot.png')
            print("已截图: zhaopin_screenshot.png")

        except Exception as e:
            print(f"[X] 错误: {e}")
        finally:
            await browser.close()


if __name__ == '__main__':
    asyncio.run(test_liepin())
