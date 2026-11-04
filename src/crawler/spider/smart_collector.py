"""
智能采集编排器 — 自动检测 + 多平台并行采集
==========================================
策略：
  1. 定期健康检查各平台（BOSS、51job、智联）
  2. 平台可用时自动启动对应采集脚本
  3. BOSS 解封后优先采集 T1+T2 城市
  4. 其他平台可用时并行采集
  5. 支持长时间运行（等 IP 冷却），按 Ctrl+C 中断

使用方式:
  # 持续监测模式（等待平台可用，自动采集）
  python smart_collector.py --watch

  # 立即尝试（不等待）
  python smart_collector.py --now

  # 只监测状态
  python smart_collector.py --check-only
"""

import csv
import json
import os
import sys
import time
import random
import logging
import argparse
import subprocess
import threading
from datetime import datetime
from urllib.parse import quote

import requests

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('smart_collector.log', encoding='utf-8'),
    ]
)
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# ============================================================
# 城市分组
# ============================================================
T1_CITIES = ['北京', '上海', '深圳', '广州']
T2_CITIES = [
    '杭州', '苏州', '成都', '武汉', '南京', '重庆', '天津',
    '西安', '长沙', '青岛', '郑州', '东莞', '宁波', '合肥',
    '佛山', '无锡', '厦门', '福州', '沈阳', '济南', '昆明', '大连',
]
ALL_TARGET_CITIES = T1_CITIES + T2_CITIES

# ============================================================
# 平台健康检查
# ============================================================

class PlatformHealthChecker:
    """检测各招聘平台是否可用"""

    def __init__(self):
        self.status = {
            'boss': {'available': False, 'last_check': None, 'message': ''},
            '51job': {'available': False, 'last_check': None, 'message': ''},
            'zhilian': {'available': False, 'last_check': None, 'message': ''},
        }

    def check_boss(self):
        """检查 BOSS 直聘 API 是否可用"""
        try:
            # 加载 Cookie
            cookie_file = os.path.join(SCRIPT_DIR, 'cookies', 'boss_cookies.json')
            session = requests.Session()

            if os.path.isfile(cookie_file):
                with open(cookie_file, 'r', encoding='utf-8') as f:
                    cookies = json.load(f)
                for name, value in cookies.items():
                    if value and isinstance(value, str):
                        session.cookies.set(name, value, domain='.zhipin.com')

            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'Referer': 'https://www.zhipin.com/web/geek/job?city=101010100&query=Java',
                'Origin': 'https://www.zhipin.com',
            }
            resp = session.get(
                'https://www.zhipin.com/wapi/zpgeek/search/joblist.json',
                params={'scene': '1', 'query': 'Java', 'city': '101010100', 'page': '1', 'pageSize': '10'},
                headers=headers, timeout=15
            )

            if resp.status_code == 200:
                data = resp.json()
                code = data.get('code', -1)
                if code == 0:
                    zp = data.get('zpData', {})
                    total = zp.get('resCount', 0)
                    jobs = zp.get('jobList', [])
                    self.status['boss'] = {
                        'available': True,
                        'last_check': datetime.now().isoformat(),
                        'message': f'OK: 北京Java共{total}条, 返回{len(jobs)}条',
                    }
                    return True
                else:
                    msg = data.get('message', f'code={code}')
                    self.status['boss'] = {
                        'available': False,
                        'last_check': datetime.now().isoformat(),
                        'message': f'Blocked: {msg}',
                    }
                    return False
            else:
                self.status['boss'] = {
                    'available': False,
                    'last_check': datetime.now().isoformat(),
                    'message': f'HTTP {resp.status_code}',
                }
                return False
        except Exception as e:
            self.status['boss'] = {
                'available': False,
                'last_check': datetime.now().isoformat(),
                'message': f'Error: {str(e)[:100]}',
            }
            return False

    def check_51job(self):
        """检查 51job API 是否可用"""
        try:
            session = requests.Session()
            # Try to get past WAF
            resp = session.get('https://www.51job.com/', timeout=15,
                             headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'})

            payload = {
                'keyword': 'Java', 'keywordType': '0',
                'location': '010000', 'locationName': '北京',
                'pageNum': '1', 'pageSize': '10',
            }
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Content-Type': 'application/json;charset=UTF-8',
                'Origin': 'https://we.51job.com',
                'Referer': 'https://we.51job.com/',
            }
            resp = session.post(
                'https://we.51job.com/api/job/search-pc',
                json=payload, headers=headers, timeout=15
            )

            if resp.status_code == 200 and len(resp.text) > 100:
                # Check if it's JSON or WAF page
                if resp.text.strip().startswith('{'):
                    data = resp.json()
                    total = data.get('data', {}).get('total', 0)
                    self.status['51job'] = {
                        'available': True,
                        'last_check': datetime.now().isoformat(),
                        'message': f'OK: total={total}',
                    }
                    return True
                elif 'renderData' in resp.text or 'aliyun_waf' in resp.text:
                    self.status['51job'] = {
                        'available': False,
                        'last_check': datetime.now().isoformat(),
                        'message': 'WAF protected (Alibaba Cloud)',
                    }
                    return False

            self.status['51job'] = {
                'available': False,
                'last_check': datetime.now().isoformat(),
                'message': f'Not available (HTTP {resp.status_code}, len={len(resp.text)})',
            }
            return False
        except Exception as e:
            self.status['51job'] = {
                'available': False,
                'last_check': datetime.now().isoformat(),
                'message': f'Error: {str(e)[:100]}',
            }
            return False

    def check_zhilian(self):
        """检查智联招聘 API 是否可用"""
        try:
            session = requests.Session()
            resp = session.get(
                'https://fe-api.zhaopin.com/c/i/sou',
                params={
                    'pageSize': 10, 'cityId': 530, 'kw': 'Java', 'page': 1,
                    'workExperience': -1, 'education': -1, 'companyType': -1,
                    'employmentType': -1, 'jobWelfareTag': -1,
                },
                headers={
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                    'Accept': 'application/json',
                    'Referer': 'https://www.zhaopin.com/',
                },
                timeout=15
            )
            if resp.status_code == 200:
                data = resp.json()
                if data.get('code') == 200:
                    results = data.get('data', {}).get('results', [])
                    self.status['zhilian'] = {
                        'available': len(results) > 0,
                        'last_check': datetime.now().isoformat(),
                        'message': f'Results: {len(results)}' if results else 'Empty results',
                    }
                    return len(results) > 0
            self.status['zhilian'] = {
                'available': False,
                'last_check': datetime.now().isoformat(),
                'message': f'Not available',
            }
            return False
        except Exception as e:
            self.status['zhilian'] = {
                'available': False,
                'last_check': datetime.now().isoformat(),
                'message': f'Error: {str(e)[:100]}',
            }
            return False

    def check_all(self):
        """检查所有平台"""
        results = {}
        for name, check_fn in [
            ('boss', self.check_boss),
            ('51job', self.check_51job),
            ('zhilian', self.check_zhilian),
        ]:
            try:
                results[name] = check_fn()
            except Exception as e:
                results[name] = False
                self.status[name] = {
                    'available': False,
                    'last_check': datetime.now().isoformat(),
                    'message': f'Exception: {str(e)[:100]}',
                }
        return results

    def print_status(self):
        """打印平台状态"""
        print(f'\n{"="*60}')
        print(f'  平台健康状态 — {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
        print(f'{"="*60}')
        for name, info in self.status.items():
            icon = '[OK]' if info['available'] else '[ERR]'
            print(f'  {icon} {name:12s}: {info["message"]}')
        print(f'{"="*60}')
        return any(info['available'] for info in self.status.values())


# ============================================================
# 采集启动器
# ============================================================

class CollectionLauncher:
    """启动采集脚本"""

    def __init__(self):
        self.running_processes = {}
        self.collected_files = []

    def launch_boss_t1(self, cookie_file=None, pages=8):
        """启动 BOSS T1 城市采集"""
        script = os.path.join(SCRIPT_DIR, 'batch_t1_t2.py')
        cmd = [
            sys.executable, script,
            '--group', 't1',
            '--t1-pages', str(pages),
            '--output-dir', SCRIPT_DIR,
        ]
        if cookie_file:
            cmd.extend(['--cookie-file', cookie_file])

        logger.info('Launching BOSS T1: %s', ' '.join(cmd))
        return self._run_async(cmd, 'boss_t1')

    def launch_boss_t2(self, cookie_file=None, pages=4):
        """启动 BOSS T2 城市采集"""
        script = os.path.join(SCRIPT_DIR, 'batch_t1_t2.py')
        cmd = [
            sys.executable, script,
            '--group', 't2',
            '--t2-pages', str(pages),
            '--output-dir', SCRIPT_DIR,
        ]
        if cookie_file:
            cmd.extend(['--cookie-file', cookie_file])

        logger.info('Launching BOSS T2: %s', ' '.join(cmd))
        return self._run_async(cmd, 'boss_t2')

    def launch_51job(self, tier='all', pages=5):
        """启动 51job 采集"""
        script = os.path.join(SCRIPT_DIR, 'spider_51job.py')
        cmd = [
            sys.executable, script,
            '--tier', tier,
            '--pages', str(pages),
            '--output', os.path.join(SCRIPT_DIR, '51job_jobs.csv'),
        ]
        logger.info('Launching 51job: %s', ' '.join(cmd))
        return self._run_async(cmd, '51job')

    def _run_async(self, cmd, name):
        """异步运行脚本"""
        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding='utf-8',
                errors='replace',
                cwd=SCRIPT_DIR,
            )
            self.running_processes[name] = process
            logger.info(f'Started [{name}] PID={process.pid}')
            return process
        except Exception as e:
            logger.error(f'Failed to launch [{name}]: {e}')
            return None

    def check_processes(self):
        """检查运行中的进程"""
        finished = []
        for name, proc in list(self.running_processes.items()):
            ret = proc.poll()
            if ret is not None:
                output = proc.stdout.read() if proc.stdout else ''
                logger.info(f'[{name}] exited with code {ret}')
                if ret == 0:
                    logger.info(f'[{name}] completed successfully')
                    self.collected_files.append(name)
                else:
                    logger.warning(f'[{name}] may have errors. Output tail:')
                    for line in output.split('\n')[-5:]:
                        if line.strip():
                            logger.warning(f'  {line[:200]}')
                finished.append(name)

        for name in finished:
            del self.running_processes[name]

        return len(self.running_processes)

    def wait_all(self, check_interval=30):
        """等待所有进程完成"""
        logger.info(f'Waiting for {len(self.running_processes)} processes...')
        while self.running_processes:
            time.sleep(check_interval)
            self.check_processes()
        logger.info('All processes completed')


# ============================================================
# 主流程
# ============================================================

def watch_mode(check_interval=300, max_wait_hours=24):
    """
    监测模式：持续检测，平台可用时自动采集
    默认每 5 分钟检测一次，最多等待 24 小时
    """
    checker = PlatformHealthChecker()
    launcher = CollectionLauncher()
    launched = set()

    start_time = time.time()
    max_wait_seconds = max_wait_hours * 3600

    logger.info(f'{"="*60}')
    logger.info(f'智能采集编排器 — 监测模式')
    logger.info(f'检测间隔: {check_interval}s ({check_interval//60}min)')
    logger.info(f'最大等待: {max_wait_hours}h')
    logger.info(f'目标: T1({len(T1_CITIES)}城) + T2({len(T2_CITIES)}城)')
    logger.info(f'{"="*60}')

    check_count = 0
    while True:
        check_count += 1
        elapsed = time.time() - start_time

        logger.info(f'\n--- 第 {check_count} 次检查 (已等待 {elapsed/3600:.1f}h) ---')

        # 健康检查
        results = checker.check_all()
        checker.print_status()

        # BOSS 可用 → 启动采集
        if results.get('boss') and 'boss' not in launched:
            logger.info('BOSS 直聘 已恢复! 启动 T1+T2 采集...')
            launcher.launch_boss_t1(pages=8)
            time.sleep(5)
            launcher.launch_boss_t2(pages=4)
            launched.add('boss')

        # 51job 可用 → 启动采集
        if results.get('51job') and '51job' not in launched:
            logger.info('51job 可用! 启动采集...')
            launcher.launch_51job(tier='all', pages=5)
            launched.add('51job')

        # 智联可用 → 记录（暂无独立采集脚本）
        if results.get('zhilian') and 'zhilian' not in launched:
            logger.info('智联招聘可用（采集脚本待完善）')
            launched.add('zhilian')

        # 检查运行中进程
        launcher.check_processes()

        # 全部任务完成？
        if launched and not launcher.running_processes:
            logger.info('[OK] 所有采集任务已完成!')
            break

        # 超时？
        if elapsed > max_wait_seconds:
            logger.warning(f'已等待 {max_wait_hours}h，超时退出')
            break

        # 等待下次检查
        if not launcher.running_processes:
            logger.info(f'等待 {check_interval}s 后进行下次检查...')
            time.sleep(check_interval)
        else:
            # 有运行中的进程，更频繁检查
            time.sleep(60)

    # 汇总
    logger.info(f'\n{"="*60}')
    logger.info(f'采集编排完成')
    logger.info(f'已启动: {launched}')
    logger.info(f'采集文件: {launcher.collected_files}')

    # 如果有采集文件，提示合并
    if launcher.collected_files:
        logger.info('\n下一步: python merge_all_data.py 合并并去重采集数据')
        logger.info(f'查看数据: python check_progress.py')

    return launcher


def now_mode():
    """立即尝试模式"""
    checker = PlatformHealthChecker()
    launcher = CollectionLauncher()

    logger.info('立即尝试模式 — 检测并启动可用平台采集')

    results = checker.check_all()
    checker.print_status()

    launched = set()

    if results.get('boss'):
        logger.info('BOSS 可用 → 启动 T1+T2 采集')
        launcher.launch_boss_t1(pages=8)
        time.sleep(3)
        launcher.launch_boss_t2(pages=4)
        launched.add('boss')
    else:
        logger.warning('BOSS 不可用，建议等待 IP 冷却后重试')

    if results.get('51job'):
        logger.info('51job 可用 → 启动采集')
        launcher.launch_51job(tier='all', pages=5)
        launched.add('51job')

    if not launched:
        logger.warning('\n[WARN] 所有平台当前均不可用。')
        logger.warning('建议:')
        logger.warning('  1. 运行 python smart_collector.py --watch  等待自动恢复')
        logger.warning('  2. 更换 IP 后重试')
        logger.warning('  3. 等待数小时后重试 (BOSS IP 封锁通常持续 2-12 小时)')
    else:
        logger.info(f'\n已启动 {len(launched)} 个平台采集，等待完成...')
        launcher.wait_all()

    return launcher


def check_only():
    """仅检查状态"""
    checker = PlatformHealthChecker()
    checker.check_all()
    checker.print_status()
    return checker


def main():
    parser = argparse.ArgumentParser(
        description='智能采集编排器 — 多平台自动检测与采集',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python smart_collector.py --watch              # 监测模式（等待平台可用）
  python smart_collector.py --watch --interval 600  # 每10分钟检测一次
  python smart_collector.py --now                # 立即尝试
  python smart_collector.py --check-only         # 仅检测状态
  python smart_collector.py --watch --max-wait 12  # 最多等12小时
        """
    )
    parser.add_argument('--watch', action='store_true',
                        help='监测模式：持续检测，平台可用时自动采集')
    parser.add_argument('--now', action='store_true',
                        help='立即尝试模式')
    parser.add_argument('--check-only', action='store_true',
                        help='仅检查平台状态')
    parser.add_argument('--interval', type=int, default=300,
                        help='检测间隔秒数 (默认: 300 = 5分钟)')
    parser.add_argument('--max-wait', type=float, default=24,
                        help='最大等待小时数 (默认: 24)')
    args = parser.parse_args()

    if args.check_only:
        check_only()
    elif args.now:
        now_mode()
    elif args.watch:
        try:
            watch_mode(check_interval=args.interval, max_wait_hours=args.max_wait)
        except KeyboardInterrupt:
            logger.info('\n用户中断')
    else:
        # 默认：检测 + 询问
        checker = check_only()
        any_available = any(info['available'] for info in checker.status.values())
        if any_available:
            print('\n有平台可用！运行 --now 立即采集，或 --watch 持续监测')
        else:
            print('\n所有平台暂不可用。运行 --watch 等待恢复，或稍后重试')


if __name__ == '__main__':
    main()
