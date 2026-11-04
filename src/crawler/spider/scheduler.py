"""
增量爬虫调度引擎 — 状态管理 + 增量检测
=======================================
提供爬取任务的全生命周期管理：
  - StateManager:  持久化每次爬取的状态（运行中/成功/失败/部分成功）
  - IncrementDetector: 指纹计算、新增/更新/跳过判定
  - 数据版本追踪: 支持回滚、变更审计

集成方式：
  被 scheduled_crawl.py 和 upsert_manager.py 引用，不独立运行。
"""
import os
import sys
import json
import time
import hashlib
import logging
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Tuple, Set

logger = logging.getLogger(__name__)

# ============================================================
# 路径 & 常量
# ============================================================

SPIDER_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DATA = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    'data', 'scheduler'
)
os.makedirs(PROJECT_DATA, exist_ok=True)

STATE_FILE = os.path.join(PROJECT_DATA, 'crawl_states.json')
VERSION_LOG = os.path.join(PROJECT_DATA, 'version_log.json')
DEFAULT_RETENTION_DAYS = 90  # 状态记录保留天数


# ============================================================
# 爬取状态数据结构
# ============================================================

@dataclass
class CrawlState:
    """单次爬取任务的完整状态快照"""
    run_id: str                              # 唯一运行ID: crawl_20260709_020000
    mode: str                                # full | increment | retry
    status: str                              # running | completed | failed | partial
    started_at: str                          # ISO 时间
    finished_at: str = ''                    # ISO 时间
    platforms: List[str] = field(default_factory=list)
    keywords_count: int = 0
    cities: int = 0
    pages_per_keyword: int = 0

    # 采集统计
    total_raw_collected: int = 0             # 各平台原始采集总和
    platform_details: Dict[str, int] = field(default_factory=dict)  # {platform: count}

    # 入库统计
    total_inserted: int = 0                  # 新增到 DB 的条数
    total_updated: int = 0                   # 更新的条数
    total_skipped: int = 0                   # 跳过的条数（指纹未变）
    total_errors: int = 0                    # 入库失败的条数

    # 质量指标
    quality_score: float = 0.0               # DataQualityMonitor 综合评分 (0-100)
    salary_parse_rate: float = 0.0           # 薪资解析成功率
    industry_coverage: float = 0.0           # 行业分类覆盖率

    # 失败信息
    failed_platforms: List[str] = field(default_factory=list)
    failed_combos: List[Dict] = field(default_factory=list)  # [{city, keyword, reason}]
    error_messages: List[str] = field(default_factory=list)  # 关键错误信息（最多20条）

    # 耗时
    duration_seconds: float = 0.0

    # 版本
    data_version: str = ''                   # 本次入库使用的版本号
    db_snapshot_before: int = 0              # 入库前 employment 表行数
    db_snapshot_after: int = 0               # 入库后 employment 表行数


# ============================================================
# 状态管理器
# ============================================================

class StateManager:
    """
    爬取状态管理器

    功能：
      - 持久化每次爬取运行的完整状态到 JSON 文件
      - 支持查询、过滤、清理历史记录
      - 为增量检测提供「上次成功时间」
      - 自动清理超过保留期的记录

    数据文件: src/data/scheduler/crawl_states.json
    """

    def __init__(self, state_file: str = None):
        self.state_file = state_file or STATE_FILE
        self.states: List[Dict] = self._load()

    # ---- 持久化 ----

    def _load(self) -> List[Dict]:
        """从 JSON 加载状态列表"""
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                logger.warning(f"状态文件损坏或不可读: {e}，将初始化为空")
        return []

    def _save(self):
        """保存状态列表到 JSON（原子写入）"""
        tmp = self.state_file + '.tmp'
        try:
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.states, f, ensure_ascii=False, indent=2, default=str)
            os.replace(tmp, self.state_file)  # 原子替换
        except Exception as e:
            logger.error(f"保存状态文件失败: {e}")
            if os.path.exists(tmp):
                os.remove(tmp)

    # ---- 生命周期 ----

    def start_run(self, mode: str, platforms: List[str],
                  keywords_count: int = 0, cities: int = 0,
                  pages: int = 0) -> str:
        """
        开始一次爬取任务，生成 run_id 并写入初始状态。

        Returns:
            run_id: 唯一运行标识
        """
        now = datetime.now()
        run_id = f"crawl_{now.strftime('%Y%m%d_%H%M%S')}"

        state = CrawlState(
            run_id=run_id,
            mode=mode,
            status='running',
            started_at=now.isoformat(),
            platforms=platforms,
            keywords_count=keywords_count,
            cities=cities,
            pages_per_keyword=pages,
        )
        self.states.append(asdict(state))
        self._save()

        logger.info(f"[StateManager] 新任务 {run_id} (mode={mode}, platforms={platforms})")
        return run_id

    def update_run(self, run_id: str, **kwargs):
        """更新运行中的任务状态（如实时写入采集进度）"""
        for s in self.states:
            if s['run_id'] == run_id:
                s.update(kwargs)
                self._save()
                return
        logger.warning(f"[StateManager] 未找到 run_id={run_id}，无法更新")

    def complete_run(self, run_id: str, status: str = 'completed', **stats):
        """
        标记任务完成，写入最终统计。

        Args:
            run_id: 任务标识
            status: completed | failed | partial
            **stats: 任意统计字段（total_inserted, quality_score 等）
        """
        for s in self.states:
            if s['run_id'] == run_id:
                s['status'] = status
                s['finished_at'] = datetime.now().isoformat()
                # 计算耗时
                try:
                    t0 = datetime.fromisoformat(s['started_at'])
                    s['duration_seconds'] = round(
                        (datetime.now() - t0).total_seconds(), 1
                    )
                except Exception:
                    pass
                s.update(stats)
                self._save()
                logger.info(
                    f"[StateManager] 任务 {run_id} → {status} "
                    f"(+{stats.get('total_inserted', 0)} 新增, "
                    f"~{stats.get('total_updated', 0)} 更新, "
                    f"耗时 {s.get('duration_seconds', 0):.0f}s)"
                )
                return
        logger.warning(f"[StateManager] 未找到 run_id={run_id}，无法完成")

    # ---- 查询 ----

    def get_last_successful(self, platform: str = None) -> Optional[Dict]:
        """
        获取最近一次成功的爬取记录。
        可指定平台过滤；返回完整的状态字典。
        """
        for s in reversed(self.states):
            if s.get('status') != 'completed':
                continue
            if platform and platform not in s.get('platforms', []):
                continue
            return s
        return None

    def get_last_run_time(self, platform: str = 'boss') -> Optional[datetime]:
        """获取上次成功爬取的时间（供增量检测使用）"""
        last = self.get_last_successful(platform)
        if last and last.get('finished_at'):
            try:
                return datetime.fromisoformat(last['finished_at'])
            except Exception:
                pass
        return None

    def get_recent_runs(self, days: int = 7) -> List[Dict]:
        """获取最近 N 天的运行记录"""
        cutoff = datetime.now() - timedelta(days=days)
        recent = []
        for s in self.states:
            try:
                t = datetime.fromisoformat(s.get('started_at', ''))
                if t >= cutoff:
                    recent.append(s)
            except Exception:
                continue
        return recent

    def get_failed_runs(self, limit: int = 10) -> List[Dict]:
        """获取最近的失败记录"""
        failed = [s for s in self.states if s.get('status') in ('failed', 'partial')]
        return failed[-limit:]

    # ---- 统计 ----

    def get_stats(self) -> Dict:
        """汇总统计：总运行次数、成功率、累计入库等"""
        total = len(self.states)
        if total == 0:
            return {'total_runs': 0}

        completed = sum(1 for s in self.states if s['status'] == 'completed')
        failed = sum(1 for s in self.states if s['status'] == 'failed')
        partial = sum(1 for s in self.states if s['status'] == 'partial')
        total_inserted = sum(s.get('total_inserted', 0) for s in self.states)
        total_collected = sum(s.get('total_raw_collected', 0) for s in self.states)

        return {
            'total_runs': total,
            'completed': completed,
            'failed': failed,
            'partial': partial,
            'success_rate': round(completed / total * 100, 1),
            'total_inserted': total_inserted,
            'total_raw_collected': total_collected,
            'first_run': self.states[0].get('started_at', ''),
            'last_run': self.states[-1].get('started_at', ''),
        }

    # ---- 维护 ----

    def cleanup_old(self, retention_days: int = DEFAULT_RETENTION_DAYS):
        """
        清理超过保留期的旧记录（默认90天）。

        Returns:
            int: 已清理的记录数
        """
        cutoff = (datetime.now() - timedelta(days=retention_days)).isoformat()
        before = len(self.states)
        self.states = [
            s for s in self.states
            if s.get('started_at', '') >= cutoff
        ]
        removed = before - len(self.states)
        if removed > 0:
            self._save()
            logger.info(f"[StateManager] 清理 {removed} 条过期记录 (>{retention_days}天)")
        return removed

    def print_recent(self, n: int = 5):
        """打印最近 N 次运行摘要到控制台"""
        recent = self.states[-n:]
        if not recent:
            print("(No crawl records)")
            return

        print(f"\n{'='*80}")
        print(f"  Recent {len(recent)} crawl runs")
        print(f"{'='*80}")
        print(f"  {'Run ID':<28} {'Status':<10} {'Insert':<8} {'Update':<8} {'Time':<10} {'Score':<6}")
        print(f"  {'-'*70}")
        for s in reversed(recent):
            run_id = s.get('run_id', '')[:25]
            status = s.get('status', '?')
            icon = {'completed': 'OK', 'failed': 'XX', 'partial': '??'}.get(status, '--')
            inserted = s.get('total_inserted', 0)
            updated = s.get('total_updated', 0)
            dur = f"{s.get('duration_seconds', 0):.0f}s"
            score = f"{s.get('quality_score', 0):.0f}%"
            print(f"  {icon} {run_id:<25} {status:<8} +{inserted:<6} ~{updated:<6} {dur:<8} {score:<6}")
        print(f"{'='*80}\n")


# ============================================================
# 增量检测引擎
# ============================================================

class IncrementDetector:
    """
    增量检测引擎

    三种策略：
      Strategy 1 — 指纹对比 (Fingerprint Diff)
        对每条记录计算 MD5(name|company|city|edu|exp|salary)
        与数据库中已有记录对比，判定新增/更新/跳过

      Strategy 2 — 时间窗口 (Time Window)
        如果 post_time 字段可用，仅爬取 post_time >= last_crawl_time 的数据
        （由爬虫端在搜索参数中实现）

      Strategy 3 — 全量+Hash (Full + Hash)
        爬取全量 → 计算指纹 → 只入库变化部分
        （全量模式下自动使用）

    指纹计算使用的字段:
      name, company, city, education, experience, min_salary, max_salary
    """

    # 用于生成业务唯一键的字段
    BUSINESS_KEY_FIELDS = ['name', 'company', 'city']

    # 用于指纹计算的字段（变更这些字段 = 视为需要更新）
    FINGERPRINT_FIELDS = [
        'name', 'company', 'city', 'education', 'experience',
        'min_salary', 'max_salary', 'type', 'scale'
    ]

    @staticmethod
    def business_key(row: Dict) -> str:
        """
        生成业务唯一键。
        同一岗位（同名+同公司+同城）视为同一业务实体。

        Example:
            "java开发|阿里巴巴|北京"
        """
        parts = []
        for f in IncrementDetector.BUSINESS_KEY_FIELDS:
            val = str(row.get(f, '') or '').strip().lower()
            parts.append(val)
        return '|'.join(parts)

    @staticmethod
    def compute_fingerprint(row: Dict) -> str:
        """
        计算一条岗位记录的指纹。

        指纹用于检测数据是否发生了变化（薪资涨了？学历要求变了？）
        指纹相同 → 跳过；指纹不同 → 更新。

        Example input row (raw CSV format):
            {'job_name': 'Java开发', 'job_company': '阿里巴巴', 'city': '北京', ...}
            or
            {'name': 'Java开发', 'company': '阿里巴巴', 'city': '北京', ...}

        Returns:
            32 位 MD5 hex 字符串
        """
        parts = []

        # 兼容 job_xxx 和 xxx 两种列名
        field_aliases = {
            'name': ['name', 'job_name'],
            'company': ['company', 'job_company'],
            'city': ['city'],
            'education': ['education', 'job_education'],
            'experience': ['experience', 'job_experience'],
            'min_salary': ['min_salary'],
            'max_salary': ['max_salary'],
            'type': ['type'],
            'scale': ['scale', 'job_scale'],
        }

        for field, aliases in field_aliases.items():
            val = ''
            for alias in aliases:
                if alias in row:
                    val = str(row.get(alias, '') or '').strip().lower()
                    break
            parts.append(val)

        raw = '|'.join(parts)
        return hashlib.md5(raw.encode('utf-8')).hexdigest()

    @staticmethod
    def classify_rows(new_rows: List[Dict],
                      existing_index: Dict[str, str]) -> Tuple[List[Dict], List[Dict], int]:
        """
        将新数据分类为：新增、更新、跳过。

        Args:
            new_rows: 新爬取的数据行列表
            existing_index: DB 中已有的 {business_key: fingerprint}

        Returns:
            (to_insert, to_update, skipped_count)
            - to_insert: 新增列表（DB 中不存在）
            - to_update: 更新列表（存在但指纹不同）
            - skipped_count: 跳过的数量（存在且指纹相同）
        """
        to_insert = []
        to_update = []
        skipped = 0

        for row in new_rows:
            bk = IncrementDetector.business_key(row)
            fp = IncrementDetector.compute_fingerprint(row)

            if bk not in existing_index:
                # 全新记录
                to_insert.append(row)
            elif existing_index[bk] != fp:
                # 已有记录但内容变化
                to_update.append(row)
            else:
                # 指纹完全一致，跳过
                skipped += 1

        logger.debug(
            f"[IncrementDetector] 分类结果: "
            f"+{len(to_insert)} 新增, ~{len(to_update)} 更新, "
            f"−{skipped} 跳过 (共 {len(new_rows)} 条输入)"
        )
        return to_insert, to_update, skipped

    @staticmethod
    def build_existing_index(db_config: Dict) -> Dict[str, str]:
        """
        从 MySQL employment 表构建已有数据索引。

        Args:
            db_config: {'host', 'user', 'password', 'database', ...}

        Returns:
            {business_key: fingerprint} 字典
        """
        import pymysql

        conn = pymysql.connect(**db_config)
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT name, company, city, education, experience,
                           min_salary, max_salary, type, scale
                    FROM employment
                """)
                index = {}
                for row in cursor.fetchall():
                    # row 是 tuple，转为 dict
                    d = {
                        'name': row[0], 'company': row[1], 'city': row[2],
                        'education': row[3], 'experience': row[4],
                        'min_salary': row[5], 'max_salary': row[6],
                        'type': row[7], 'scale': row[8],
                    }
                    bk = IncrementDetector.business_key(d)
                    fp = IncrementDetector.compute_fingerprint(d)
                    # 如果出现重名（不同id同一岗位），保留第一个
                    if bk not in index:
                        index[bk] = fp
                logger.debug(f"[IncrementDetector] 已加载 {len(index)} 条已有数据索引")
                return index
        finally:
            conn.close()

    @staticmethod
    def detect_stale_jobs(db_config: Dict,
                          current_business_keys: Set[str]) -> List[int]:
        """
        检测可能已下架的岗位。
        在 DB 中存在但本次爬取未出现的岗位。

        Args:
            db_config: 数据库配置
            current_business_keys: 本次爬取到的所有 business_key 集合

        Returns:
            可能已下架的 employment.id 列表
        """
        import pymysql

        conn = pymysql.connect(**db_config)
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT id, name, company, city FROM employment")
                stale_ids = []
                for row in cursor.fetchall():
                    bk = f"{row[1] or ''}|{row[2] or ''}|{row[3] or ''}".strip().lower()
                    if bk and bk not in current_business_keys:
                        stale_ids.append(row[0])
                logger.info(
                    f"[IncrementDetector] 下架检测: {len(stale_ids)} 条可能已下架 "
                    f"(DB中有但本次未采集到)"
                )
                return stale_ids
        finally:
            conn.close()


# ============================================================
# 版本追踪
# ============================================================

class VersionTracker:
    """
    数据版本追踪器

    记录每次入库的版本信息，支持：
      - 版本历史查询
      - 指定版本的数据量统计
      - 版本间变化对比
    """

    def __init__(self, version_log_file: str = None):
        self.log_file = version_log_file or VERSION_LOG
        self.versions = self._load()

    def _load(self) -> List[Dict]:
        if os.path.exists(self.log_file):
            try:
                with open(self.log_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                pass
        return []

    def _save(self):
        tmp = self.log_file + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self.versions, f, ensure_ascii=False, indent=2, default=str)
        os.replace(tmp, self.log_file)

    def log_version(self, version: str, inserted: int, updated: int,
                    total_db: int, run_id: str = ''):
        """记录一个版本的入库信息"""
        entry = {
            'version': version,
            'run_id': run_id,
            'timestamp': datetime.now().isoformat(),
            'inserted': inserted,
            'updated': updated,
            'total_db_after': total_db,
        }
        self.versions.append(entry)
        # 只保留最近 200 条版本记录
        if len(self.versions) > 200:
            self.versions = self.versions[-200:]
        self._save()
        logger.info(f"[VersionTracker] 记录版本 {version}: +{inserted}/~{updated}")

    def get_recent_versions(self, n: int = 10) -> List[Dict]:
        """获取最近 N 个版本"""
        return self.versions[-n:]

    def get_version(self, version: str) -> Optional[Dict]:
        """查找特定版本"""
        for v in self.versions:
            if v['version'] == version:
                return v
        return None

    def get_growth_trend(self, n: int = 10) -> List[Dict]:
        """
        获取数据增长趋势。

        Returns:
            [{version, total_db_after, inserted}, ...]
            适合前端绘制折线图
        """
        return [
            {'version': v['version'], 'total': v['total_db_after'],
             'inserted': v['inserted'], 'time': v['timestamp']}
            for v in self.versions[-n:]
        ]


# ============================================================
# 自检 & 测试入口
# ============================================================

if __name__ == '__main__':
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(message)s',
    )

    print("=" * 60)
    print("  Scheduler Engine - Self Check")
    print("=" * 60)

    # 1. StateManager
    print("\n[1] StateManager")
    mgr = StateManager()
    stats = mgr.get_stats()
    print(f"    History: {stats['total_runs']} runs")
    if stats['total_runs'] > 0:
        print(f"    Success rate: {stats['success_rate']}%")
        print(f"    Total inserted: {stats['total_inserted']}")
    mgr.print_recent(5)

    # 2. IncrementDetector
    print("\n[2] IncrementDetector")
    test_rows = [
        {'name': 'Java开发', 'company': '阿里巴巴', 'city': '北京',
         'education': '本科', 'experience': '3-5年',
         'min_salary': 15000, 'max_salary': 25000},
        {'name': 'Python开发', 'company': '腾讯', 'city': '深圳',
         'education': '硕士', 'experience': '5-10年',
         'min_salary': 25000, 'max_salary': 40000},
        {'name': 'Java开发', 'company': '阿里巴巴', 'city': '北京',
         'education': '本科', 'experience': '3-5年',
         'min_salary': 20000, 'max_salary': 30000},  # 薪资变了
    ]
    for r in test_rows:
        bk = IncrementDetector.business_key(r)
        fp = IncrementDetector.compute_fingerprint(r)
        print(f"    business_key: {bk}")
        print(f"    fingerprint:  {fp}")
        print()

    # 模拟分类
    mock_index = {
        'java开发|阿里巴巴|北京': IncrementDetector.compute_fingerprint(test_rows[0]),
    }
    ins, upd, skp = IncrementDetector.classify_rows(test_rows, mock_index)
    print(f"    Classification: +{len(ins)} new, ~{len(upd)} update, -{skp} skip")

    # 3. VersionTracker
    print("\n[3] VersionTracker")
    vt = VersionTracker()
    vt.log_version('crawl_20260709_test', inserted=100, updated=20,
                   total_db=3100, run_id='test_run')
    recent_v = vt.get_recent_versions(5)
    print(f"    Recent versions: {len(recent_v)}")
    for v in recent_v:
        print(f"      {v['version']}: +{v['inserted']} ~{v['updated']} ({v['timestamp'][:19]})")

    print("\n  Self check complete [OK]")
