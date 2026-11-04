"""
会话管理器 — 手动登录后持久化浏览器会话
"""
import os
import asyncio
import logging
from pathlib import Path

from playwright.async_api import async_playwright
from .config import random_ua

logger = logging.getLogger('scraper.session')

SESSION_DIR = Path(__file__).parent / 'sessions'


async def login_and_save_session(platform: str, headless: bool = False):
    """
    打开浏览器让用户手动登录，然后保存会话状态
    platform: 'zhipin' | 'liepin' | 'zhaopin'
    返回保存的session文件路径
    """
    SESSION_DIR.mkdir(exist_ok=True)
    session_file = SESSION_DIR / f'{platform}_session.json'

    platform_config = {
        'zhipin': {
            'name': 'BOSS直聘',
            'login_url': 'https://www.zhipin.com/web/user/?ka=header-login',
            'test_url': 'https://www.zhipin.com/web/geek/job?query=Java%E5%BC%80%E5%8F%91&city=100010000',
            'test_selector': '.job-card-wrapper, .job-list-box li',
        },
        'liepin': {
            'name': '猎聘',
            'login_url': 'https://www.liepin.com/login/',
            'test_url': 'https://www.liepin.com/zhaopin/?city=010&key=java',
            'test_selector': '.job-list-item, [class*="job-list"] li',
        },
        'zhaopin': {
            'name': '智联招聘',
            'login_url': 'https://passport.zhaopin.com/login',
            'test_url': 'https://www.zhaopin.com/sou/?kw=java&city=530',
            'test_selector': '.joblist-box__item, [class*="joblist"] div',
        },
    }

    config = platform_config.get(platform)
    if not config:
        raise ValueError(f"未知平台: {platform}")

    print(f"\n{'='*60}")
    print(f"  {config['name']} 手动登录")
    print(f"{'='*60}")
    print(f"  1. 浏览器将打开登录页面")
    print(f"  2. 请使用微信扫码或手机号登录")
    print(f"  3. 登录成功后，浏览器会自动检测并保存会话")
    print(f"  4. 看到 '登录成功!' 提示后即可关闭浏览器")
    print(f"{'='*60}\n")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=headless,
            args=[
                '--disable-blink-features=AutomationControlled',
                '--no-sandbox',
                '--disable-dev-shm-usage',
            ]
        )

        # 尝试加载已有session
        if session_file.exists():
            context = await browser.new_context(
                storage_state=str(session_file),
                user_agent=random_ua(),
                viewport={'width': 1920, 'height': 1080},
                locale='zh-CN',
            )
            logger.info(f"加载已有session: {session_file}")
        else:
            context = await browser.new_context(
                user_agent=random_ua(),
                viewport={'width': 1920, 'height': 1080},
                locale='zh-CN',
            )

        # 反检测
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => false });
            window.chrome = { runtime: {} };
        """)

        page = await context.new_page()

        # 先测试是否已登录
        await page.goto(config['test_url'], wait_until='domcontentloaded', timeout=30000)
        await asyncio.sleep(3)

        content = await page.content()
        already_logged_in = False

        # 检查是否已有岗位列表
        try:
            count = await page.eval_on_selector_all(
                config['test_selector'],
                'els => els.length'
            )
            if count > 0:
                already_logged_in = True
                print(f"[OK] 检测到已有登录态! (找到 {count} 个岗位)")
        except:
            pass

        if not already_logged_in:
            # 需要登录
            print(f"[!] 未登录，正在跳转登录页面...")
            await page.goto(config['login_url'], wait_until='domcontentloaded', timeout=30000)
            await asyncio.sleep(2)

            print("\n>>> 请在浏览器中完成登录 <<<")
            print("    (等待中，最多5分钟)...")

            # 等待用户登录（最多5分钟）
            logged_in = False
            for i in range(150):  # 150 * 2s = 300s
                await asyncio.sleep(2)

                # 检查当前页面URL是否已跳离登录页
                current_url = page.url
                if 'login' not in current_url.lower() and 'passport' not in current_url.lower():
                    # 可能已登录，验证是否能访问搜索结果
                    await page.goto(config['test_url'], wait_until='domcontentloaded', timeout=15000)
                    await asyncio.sleep(2)

                    try:
                        count = await page.eval_on_selector_all(
                            config['test_selector'],
                            'els => els.length'
                        )
                        if count > 0:
                            logged_in = True
                            print(f"\n[OK] 登录成功! (检测到 {count} 个岗位)")
                            break
                    except:
                        pass

                if i % 15 == 0 and i > 0:  # 每30秒提示一次
                    print(f"   等待中... ({i*2}秒)")

            if not logged_in:
                print("[X] 登录超时 (5分钟)")
                await browser.close()
                return None

        # 保存会话状态
        await context.storage_state(path=str(session_file))
        print(f"[OK] 会话已保存到: {session_file}")

        await browser.close()
        return str(session_file)


def get_session_file(platform: str) -> Path:
    """获取平台会话文件路径"""
    return SESSION_DIR / f'{platform}_session.json'


def has_session(platform: str) -> bool:
    """检查是否有该平台的已保存会话"""
    return get_session_file(platform).exists()


async def check_session_valid(platform: str) -> bool:
    """检查已保存的会话是否仍然有效"""
    session_file = get_session_file(platform)
    if not session_file.exists():
        return False

    platform_config = {
        'zhipin': {
            'test_url': 'https://www.zhipin.com/web/geek/job?query=Java%E5%BC%80%E5%8F%91&city=100010000',
            'test_selector': '.job-card-wrapper, .job-list-box li',
        },
        'liepin': {
            'test_url': 'https://www.liepin.com/zhaopin/?city=010&key=java',
            'test_selector': '.job-list-item, [class*="job-list"] li',
        },
    }
    config = platform_config.get(platform, platform_config['zhipin'])

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            storage_state=str(session_file),
            viewport={'width': 1920, 'height': 1080},
        )
        page = await context.new_page()

        try:
            await page.goto(config['test_url'], wait_until='domcontentloaded', timeout=20000)
            await asyncio.sleep(2)
            count = await page.eval_on_selector_all(
                config['test_selector'], 'els => els.length'
            )
            return count > 0
        except:
            return False
        finally:
            await browser.close()


if __name__ == '__main__':
    import sys
    platform = sys.argv[1] if len(sys.argv) > 1 else 'zhipin'
    asyncio.run(login_and_save_session(platform, headless=False))
