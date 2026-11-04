"""
Playwright采集测试 — 验证反爬绕过能力
"""
import asyncio
import sys
sys.path.insert(0, '.')

from playwright.async_api import async_playwright
from config import random_ua, SEARCH_KEYWORDS


async def test_zhipin():
    """测试BOSS直聘采集"""
    print("\n" + "="*50)
    print("BOSS直聘 Playwright 测试")
    print("="*50)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,  # headful 模式减少检测
            args=['--disable-blink-features=AutomationControlled',
                  '--no-sandbox']
        )
        context = await browser.new_context(
            user_agent=random_ua(),
            viewport={'width': 1920, 'height': 1080},
            locale='zh-CN',
        )
        # 反检测脚本
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => false });
        """)

        page = await context.new_page()

        try:
            # 访问搜索页
            url = 'https://www.zhipin.com/web/geek/job?query=Java%E5%BC%80%E5%8F%91&city=100010000'
            print(f"访问: {url}")
            await page.goto(url, wait_until='domcontentloaded', timeout=30000)
            await asyncio.sleep(3)

            content = await page.content()
            print(f"页面长度: {len(content)} 字符")

            # 检查是否被拦截
            if '安全验证' in content:
                print("[!] 触发安全验证!")
            elif '登录' in content and ('boss' in content.lower() or 'zhipin' in content.lower()):
                print("[!] 需要登录 - BOSS直聘要求登录才能搜索")
                await page.screenshot(path='zhipin_screenshot.png')
                print("已截图: zhipin_screenshot.png")
            elif 'job-card' in content.lower() or 'job-name' in content.lower() or 'job-list' in content.lower():
                print("[OK] 成功获取岗位列表!")
                try:
                    names = await page.eval_on_selector_all(
                        '.job-name, [class*="job-name"], .job-title',
                        'els => els.map(el => el.textContent.trim()).slice(0, 5)'
                    )
                    print(f"前5个岗位: {names}")
                except:
                    print("无法提取岗位名称")
            elif len(content) > 10000:
                print(f"[?] 页面较大但无岗位列表, 前500字符: {content[:500]}")
            else:
                print(f"[?] 未知页面状态, 前500字符: {content[:500]}")

        except Exception as e:
            print(f"[X] 错误: {e}")
        finally:
            await browser.close()


async def test_51job():
    """测试51job采集"""
    print("\n" + "="*50)
    print("51job Playwright 测试")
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
            # 51job新版URL
            url = 'https://we.51job.com/pc/search?keyword=java&jobArea=010000'
            print(f"访问: {url}")
            await page.goto(url, wait_until='domcontentloaded', timeout=30000)
            await asyncio.sleep(5)

            content = await page.content()
            print(f"页面长度: {len(content)} 字符")

            # 检查岗位列表
            if 'job' in content.lower() and len(content) > 5000:
                print("[OK] 页面有内容!")
                # 尝试提取岗位信息
                titles = await page.eval_on_selector_all(
                    '[class*="job"], [class*="title"], [class*="name"]',
                    'els => [...new Set(els.slice(0,10).map(el => el.textContent.trim()))]'
                )
                print(f"提取到的文本: {titles[:5]}")
            else:
                print(f"前500字符: {content[:500]}")

            await page.screenshot(path='51job_screenshot.png')
            print("已截图: 51job_screenshot.png")

        except Exception as e:
            print(f"[ERR] 错误: {e}")
        finally:
            await browser.close()


if __name__ == '__main__':
    asyncio.run(test_zhipin())
    # asyncio.run(test_51job())
