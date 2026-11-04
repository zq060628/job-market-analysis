"""
Cookie 加载器 — 从 boss_cookies.json 加载已验证的登录 Cookie
==============================================================
支持从 JSON 文件加载 Cookie 并注入到 requests.Session。

用法:
  from cookie_loader import load_boss_cookies, inject_cookies

  session = requests.Session()
  inject_cookies(session)  # 从默认文件 boss_cookies.json 加载
  # 或者
  cookies = load_boss_cookies('path/to/cookies.json')
"""
import json
import os
import logging

logger = logging.getLogger(__name__)

# 默认 Cookie 文件路径
DEFAULT_COOKIE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'boss_cookies.json')

# BOSS 直聘需要的关键 Cookie 名称
ESSENTIAL_COOKIE_NAMES = [
    '__zp_stoken__',   # 核心认证 token
    '__c',             # 会话标识
    '__l',             # 登录信息
    '__a',             # 账户标识
    '__g',             # 设备标识
    'wt2',             # WebToken2
    'zp_at',           # ZP access token
    'ab_guid',         # A/B 测试 GUID
    'lastCity',        # 最后访问城市
    'wbg',             # Web BG
    'bst',             # Browser security token
]

# BOSS 直聘需要的关键 Header
BOSS_HEADERS_TEMPLATE = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    'Accept-Encoding': 'gzip, deflate, br',
    'Cache-Control': 'no-cache',
    'Connection': 'keep-alive',
    'Origin': 'https://www.zhipin.com',
    'Sec-Fetch-Dest': 'empty',
    'Sec-Fetch-Mode': 'cors',
    'Sec-Fetch-Site': 'same-origin',
}


def load_boss_cookies(file_path=None):
    """
    从 JSON 文件加载 BOSS 直聘 Cookie

    Args:
        file_path: Cookie 文件路径，默认使用同目录下的 boss_cookies.json

    Returns:
        dict: Cookie 名称 -> 值 的字典
    """
    path = file_path or DEFAULT_COOKIE_FILE

    if not os.path.isfile(path):
        logger.warning(f'Cookie 文件不存在: {path}')
        return {}

    try:
        with open(path, 'r', encoding='utf-8') as f:
            cookies = json.load(f)

        if isinstance(cookies, dict):
            logger.info(f'从 {os.path.basename(path)} 加载了 {len(cookies)} 个 Cookie')

            # 检查关键 Cookie
            missing = [name for name in ESSENTIAL_COOKIE_NAMES if name not in cookies]
            if missing:
                logger.warning(f'缺少关键 Cookie: {missing}')
            else:
                logger.info('所有关键 Cookie 已加载 [OK]')

            return cookies
        else:
            logger.error(f'Cookie 文件格式不正确: {path} (期望 JSON 对象)')
            return {}
    except json.JSONDecodeError as e:
        logger.error(f'Cookie 文件 JSON 解析失败: {e}')
        return {}
    except Exception as e:
        logger.error(f'Cookie 文件加载失败: {e}')
        return {}


def inject_cookies(session, file_path=None, domain='.zhipin.com'):
    """
    将 BOSS Cookie 注入到 requests.Session

    Args:
        session: requests.Session 对象
        file_path: Cookie 文件路径（默认 boss_cookies.json）
        domain: Cookie 域名（默认 .zhipin.com）

    Returns:
        int: 成功注入的 Cookie 数量
    """
    cookies = load_boss_cookies(file_path)
    if not cookies:
        return 0

    count = 0
    for name, value in cookies.items():
        if value and isinstance(value, str) and len(value) > 0:
            session.cookies.set(name, value, domain=domain)
            count += 1

    logger.info(f'已注入 {count} 个 Cookie 到 Session (domain={domain})')
    return count


def save_boss_cookies(cookies, file_path=None):
    """
    保存 Cookie 到 JSON 文件

    Args:
        cookies: Cookie 字典
        file_path: 保存路径（默认 boss_cookies.json）
    """
    path = file_path or DEFAULT_COOKIE_FILE

    # 清理：只保留字符串值
    clean = {k: v for k, v in cookies.items() if isinstance(v, str)}

    with open(path, 'w', encoding='utf-8') as f:
        json.dump(clean, f, ensure_ascii=False, indent=2)

    logger.info(f'Cookie 已保存到 {os.path.basename(path)} ({len(clean)} 个)')


def create_authenticated_session(cookie_file=None):
    """
    创建带认证的 requests.Session（一步到位）

    Args:
        cookie_file: Cookie 文件路径

    Returns:
        requests.Session: 已注入 Cookie 的会话对象
    """
    import requests

    session = requests.Session()

    # 设置基础请求头
    session.headers.update(BOSS_HEADERS_TEMPLATE)

    # 注入 Cookie
    injected = inject_cookies(session, file_path=cookie_file)

    if injected == 0:
        logger.warning('未能注入任何 Cookie，Session 将以未认证状态运行')
    else:
        logger.info(f'已创建认证 Session ({injected} 个 Cookie)')

    return session


def refresh_cookies_from_browser(output_file=None):
    """
    从浏览器刷新 Cookie（使用 DrissionPage）
    当保存的 Cookie 过期时调用此函数

    Args:
        output_file: 输出文件路径（默认 boss_cookies.json）

    Returns:
        dict: 新的 Cookie 字典
    """
    try:
        from DrissionPage import ChromiumPage
    except ImportError:
        logger.error('需要安装 DrissionPage: pip install DrissionPage')
        return {}

    path = output_file or DEFAULT_COOKIE_FILE
    logger.info('启动浏览器获取新 Cookie...')

    page = None
    try:
        page = ChromiumPage()
        page.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')

        import time
        time.sleep(5)  # 等待页面完全加载

        # 提取 Cookie
        cookies = {}
        try:
            if hasattr(page, 'cookies'):
                raw = page.cookies()
            elif hasattr(page, 'get_cookies'):
                raw = page.get_cookies()
            else:
                raw = []

            if isinstance(raw, dict):
                cookies = raw
            else:
                for c in raw:
                    name = c.get('name', '') if isinstance(c, dict) else getattr(c, 'name', '')
                    value = c.get('value', '') if isinstance(c, dict) else getattr(c, 'value', '')
                    if name:
                        cookies[name] = value
        except Exception as e:
            logger.error(f'Cookie 提取失败: {e}')

        if cookies:
            save_boss_cookies(cookies, path)
            logger.info(f'已刷新 {len(cookies)} 个 Cookie → {os.path.basename(path)}')

        return cookies
    except Exception as e:
        logger.error(f'浏览器 Cookie 刷新失败: {e}')
        return {}
    finally:
        if page:
            try:
                page.quit()
            except Exception:
                pass


if __name__ == '__main__':
    # 测试：加载 Cookie
    logging.basicConfig(level=logging.INFO)

    cookies = load_boss_cookies()
    print(f'\n加载了 {len(cookies)} 个 Cookie')

    # 显示关键 Cookie 状态
    for name in ESSENTIAL_COOKIE_NAMES:
        status = '[OK]' if name in cookies and cookies[name] else '[ERR]'
        print(f'  {status} {name}')

    # 创建 Session 并验证
    session = create_authenticated_session()
    print(f'\nSession Cookie 数量: {len(session.cookies)}')
