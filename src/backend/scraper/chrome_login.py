"""
使用本地Chrome用户数据登录采集
利用你已经在Chrome中登录的BOSS直聘/猎聘账号
"""
import asyncio
import sys
import os
from pathlib import Path

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright

CHROME_USER_DATA = os.path.expandvars(
    r'%LOCALAPPDATA%\Google\Chrome\User Data'
)


async def test_with_chrome_profile():
    """使用Chrome默认Profile测试BOSS直聘访问"""
    print(f"Chrome User Data: {CHROME_USER_DATA}")
    print(f"Exists: {Path(CHROME_USER_DATA).exists()}")

    if not Path(CHROME_USER_DATA).exists():
        print("[X] Chrome用户数据目录不存在!")
        print("   尝试 Edge...")
        edge_data = os.path.expandvars(r'%LOCALAPPDATA%\Microsoft\Edge\User Data')
        print(f"Edge User Data: {edge_data}")
        print(f"Exists: {Path(edge_data).exists()}")
        if Path(edge_data).exists():
            return await _test(edge_data, 'Edge')
        return None

    return await _test(CHROME_USER_DATA, 'Chrome')


async def _test(user_data_dir, browser_name):
    """测试浏览器Profile能否访问BOSS直聘"""
    async with async_playwright() as p:
        try:
            # 使用持久化上下文（复用Chrome Profile）
            context = await p.chromium.launch_persistent_context(
                user_data_dir=user_data_dir,
                headless=False,
                channel='chrome',  # 使用系统Chrome
                args=['--disable-blink-features=AutomationControlled'],
                viewport={'width': 1920, 'height': 1080},
                locale='zh-CN',
            )

            page = context.pages[0] if context.pages else await context.new_page()

            print(f"\n[1] 使用{browser_name} Profile访问BOSS直聘...")
            await page.goto(
                'https://www.zhipin.com/web/geek/job?query=Java%E5%BC%80%E5%8F%91&city=100010000',
                wait_until='domcontentloaded', timeout=30000
            )
            await asyncio.sleep(3)

            content = await page.content()
            print(f"    页面长度: {len(content)} 字符")

            # 检查是否有岗位卡片
            cards = await page.query_selector_all(
                '.job-card-wrapper, .job-list-box li, [class*="job-card"]'
            )
            print(f"    找到 {len(cards)} 个岗位卡片")

            if len(cards) > 0:
                print("\n[OK] 成功! Chrome登录态可用!")
                # 保存session
                session_dir = Path(__file__).parent / 'sessions'
                session_dir.mkdir(exist_ok=True)
                session_file = session_dir / 'zhipin_session.json'
                await context.storage_state(path=str(session_file))
                print(f"[OK] 会话已保存: {session_file}")
                await context.close()
                return str(session_file)
            else:
                # 检查是否被拦截
                if '登录' in content[:500]:
                    print("\n[!] 需要登录 - Chrome Profile中没有BOSS直聘登录态")
                    print("    请先在Chrome浏览器中登录 zhipin.com")
                elif '安全验证' in content:
                    print("\n[!] 触发安全验证")
                else:
                    print(f"\n[?] 未知状态，前300字符:")
                    print(content[:300])

                await context.close()
                return None

        except Exception as e:
            print(f"\n[X] 错误: {e}")
            if 'context' in locals():
                await context.close()
            return None


async def main():
    result = await test_with_chrome_profile()
    if result:
        print(f"\n{'='*50}")
        print(f"会话就绪! 路径: {result}")
        print(f"现在可以运行: python run_scraper.py test")
        print(f"{'='*50}")
    else:
        print(f"\n{'='*50}")
        print(f"[!] 未能获取会话")
        print(f"    请确保Chrome中已登录BOSS直聘, 然后关闭Chrome再试")
        print(f"    或手动运行: python scraper/session_manager.py zhipin")
        print(f"{'='*50}")


if __name__ == '__main__':
    asyncio.run(main())
