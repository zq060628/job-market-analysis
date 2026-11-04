"""
增量入库管理器 — Upsert Engine
==============================
替代 csv_to-mysql.py 的 DELETE-ALL + INSERT-ALL 模式。
改为增量 Upsert：有则 UPDATE，无则 INSERT，不做全表删除。

核心改进（vs csv_to-mysql.py）:
   不 DELETE 全表 — 历史数据安全，服务不中断
   UPDATE 感知 — 同一岗位薪资变化会被追踪更新
   版本标记 — 每条数据标记 data_version 批次来源
   事务保护 — 出错自动回滚
   Dry Run — 预览模式，不实际写入
   自动 DDL — 检查并创建缺失的 data_version 列

用法:
  # Python API
  from upsert_manager import UpsertManager
  mgr = UpsertManager(db_config)
  stats = mgr.upsert('clean_xxx.csv', dry_run=False)

  # 命令行
  python upsert_manager.py --input clean_xxx.csv
  python upsert_manager.py --input clean_xxx.csv --dry-run
  python upsert_manager.py --rollback crawl_20260709_020000
  python upsert_manager.py --stats
"""
import os
import sys
import json
import time
import hashlib
import logging
import argparse
from datetime import datetime
from typing import Dict, List, Tuple, Optional

import pandas as pd
import numpy as np
import pymysql

logger = logging.getLogger(__name__)

# ============================================================
# 配置
# ============================================================

# 数据库连接配置（与 csv_to-mysql.py 保持一致）
DEFAULT_DB_CONFIG = {
    'host': '127.0.0.1',
    'user': 'root',
    'password': os.environ.get('DB_PASSWORD', ''),
    'database': 'db_spark_job_b',
    'charset': 'utf8mb4',
}

# 业务唯一键字段：这三个字段组合起来确定一条唯一的岗位记录
UNIQUE_KEY_FIELDS = ['name', 'company', 'city']

# 允许更新的字段（薪资变化、技能更新、标签调整等）
UPDATABLE_FIELDS = [
    'min_salary', 'max_salary', 'avg_salary',
    'education', 'experience', 'skill', 'label', 'welfare',
    'scale', 'region', 'type',
    'industry_category', 'industry_sub',
    'data_source', 'post_time',
]

# 批量 Upsert 每批条数
BATCH_SIZE = 200

# CSV 列名到 DB 列名的映射
COLUMN_ALIASES = {
    'job_name': 'name',         'job_place': 'region',
    'job_company': 'company',   'job_scale': 'scale',
    'job_salary': 'salary_desc',
    'job_education': 'education', 'job_experience': 'experience',
    'job_label': 'label',       'job_skill': 'skill',
    'job_welfare': 'welfare',
}


# ============================================================
# UpsertManager
# ============================================================

class UpsertManager:
    """
    MySQL 增量 Upsert 管理器。

    核心逻辑:
      1. 加载清洗后 CSV
      2. 标准化列名（兼容 job_xxx 和 xxx 两种格式）
      3. 构建 DB 已有数据的 business_key → id + fingerprint 映射
      4. 逐行判定：INSERT（新记录） / UPDATE（变化记录） / SKIP（未变）
      5. 批量提交（每 BATCH_SIZE 条 commit 一次）
      6. 写入 data_version 标记批次来源
    """

    def __init__(self, db_config: Dict = None):
        self.db_config = db_config or DEFAULT_DB_CONFIG
        self.stats = {
            'inserted': 0,
            'updated': 0,
            'skipped': 0,
            'errors': 0,
            'version': '',
            'total_input': 0,
            'start_time': '',
            'end_time': '',
        }
        self._ensure_data_version_column()

    # ---- DDL 自动维护 ----

    def _ensure_data_version_column(self):
        """检查并自动添加 data_version 列（如果不存在）"""
        conn = pymysql.connect(**self.db_config)
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = %s
                      AND TABLE_NAME = 'employment'
                      AND COLUMN_NAME = 'data_version'
                """, (self.db_config.get('database', 'db_spark_job_b'),))
                if cursor.fetchone()[0] == 0:
                    logger.info("[Upsert] 检测到 data_version 列不存在，自动添加...")
                    cursor.execute("""
                        ALTER TABLE employment
                        ADD COLUMN data_version VARCHAR(50) DEFAULT ''
                        COMMENT '数据版本标识（批次ID）'
                    """)
                    conn.commit()
                    logger.info("[Upsert] data_version 列已添加 ")
        except Exception as e:
            logger.warning(f"[Upsert] data_version 列检查/创建失败: {e}")
            logger.warning("[Upsert] 将继续运行，但版本追踪功能不可用")
        finally:
            conn.close()

    def _ensure_post_time_column(self):
        """检查并自动添加 post_time 列（如果不存在）"""
        conn = pymysql.connect(**self.db_config)
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = %s
                      AND TABLE_NAME = 'employment'
                      AND COLUMN_NAME = 'post_time'
                """, (self.db_config.get('database', 'db_spark_job_b'),))
                if cursor.fetchone()[0] == 0:
                    logger.info("[Upsert] 检测到 post_time 列不存在，自动添加...")
                    cursor.execute("""
                        ALTER TABLE employment
                        ADD COLUMN post_time DATE DEFAULT NULL
                        COMMENT '岗位发布时间'
                    """)
                    conn.commit()
                    logger.info("[Upsert] post_time 列已添加 ")
        except Exception as e:
            logger.warning(f"[Upsert] post_time 列检查/创建失败: {e}")
        finally:
            conn.close()

    # ---- 数据加载 ----

    def load_csv(self, csv_path: str) -> pd.DataFrame:
        """
        加载清洗后的 CSV，标准化列名，补全缺失字段。

        Args:
            csv_path: CSV 文件路径

        Returns:
            标准化后的 DataFrame
        """
        if not os.path.exists(csv_path):
            raise FileNotFoundError(f"文件不存在: {csv_path}")

        logger.info(f"[Upsert] 加载 CSV: {csv_path}")
        df = pd.read_csv(csv_path, encoding='utf-8-sig')
        logger.info(f"[Upsert] 读取 {len(df)} 条记录, {len(df.columns)} 列")

        df = self._normalize_columns(df)
        df = self._fill_missing_fields(df)

        return df

    def _normalize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """列名标准化：job_xxx → xxx"""
        for old, new in COLUMN_ALIASES.items():
            if old in df.columns and new not in df.columns:
                df = df.rename(columns={old: new})
        return df

    def _fill_missing_fields(self, df: pd.DataFrame) -> pd.DataFrame:
        """补全缺失字段，填充默认值"""
        # 这些字段如果缺失，给默认值
        string_defaults = {
            'region': '', 'scale': '', 'education': '', 'experience': '',
            'label': '', 'skill': '', 'welfare': '', 'type': '',
            'industry_category': '', 'industry_sub': '', 'data_source': 'BOSS直聘',
        }
        for col, default in string_defaults.items():
            if col not in df.columns:
                df[col] = default
            else:
                df[col] = df[col].fillna(default).astype(str)

        # 薪资字段
        for col in ['min_salary', 'max_salary', 'avg_salary']:
            if col not in df.columns:
                df[col] = 0.0
            else:
                df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0.0)

        # post_time：没有就用当前日期
        if 'post_time' not in df.columns or df['post_time'].isna().all():
            df['post_time'] = datetime.now().strftime('%Y-%m-%d')

        return df

    # ---- 核心 Upsert ----

    def upsert(self, csv_path: str, dry_run: bool = False,
               version: str = None) -> Dict:
        """
        执行增量 Upsert。

        Args:
            csv_path: 清洗后的 CSV 文件路径
            dry_run: True = 仅预览统计，不写入数据库
            version: 数据版本标识（默认自动生成）

        Returns:
            stats dict: {inserted, updated, skipped, errors, version, ...}
        """
        self.stats['version'] = version or f"batch_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        self.stats['start_time'] = datetime.now().isoformat()
        self._ensure_post_time_column()

        # 1. 加载数据
        df = self.load_csv(csv_path)
        self.stats['total_input'] = len(df)

        if dry_run:
            return self._dry_run_analysis(df)

        # 2. 建立已有数据索引
        conn = pymysql.connect(**self.db_config)
        existing = {}  # {business_key: {'id': int, 'fingerprint': str}}
        try:
            with conn.cursor() as cursor:
                existing = self._build_existing_index(cursor)
            logger.info(f"[Upsert] DB 现有 {len(existing)} 条记录")

            # 记录入库前行数
            self.stats['db_before'] = len(existing)

            # 3. 逐批 Upsert
            conn.begin()
            batch = []
            for idx, (_, row) in enumerate(df.iterrows()):
                row_dict = row.to_dict()
                bk = self._make_business_key(row_dict)

                try:
                    if bk in existing:
                        # 判断是否需要更新
                        new_fp = self._make_fingerprint(row_dict)
                        if new_fp != existing[bk].get('fp', ''):
                            batch.append(('update', row_dict, existing[bk]['id']))
                            self.stats['updated'] += 1
                        else:
                            self.stats['skipped'] += 1
                    else:
                        batch.append(('insert', row_dict, None))
                        self.stats['inserted'] += 1
                        existing[bk] = {'id': -1, 'fp': self._make_fingerprint(row_dict)}
                except Exception as e:
                    logger.warning(f"[Upsert] 行 {idx} 处理失败 [{bk}]: {e}")
                    self.stats['errors'] += 1

                # 批量提交
                if len(batch) >= BATCH_SIZE:
                    self._flush_batch(conn, batch)
                    batch = []

            # 最后一组
            if batch:
                self._flush_batch(conn, batch)

            conn.commit()
            logger.info(
                f"[Upsert]  完成: +{self.stats['inserted']} 新增, "
                f"~{self.stats['updated']} 更新, "
                f"−{self.stats['skipped']} 跳过, "
                f"{self.stats['errors']} 失败"
            )

        except Exception as e:
            conn.rollback()
            logger.error(f"[Upsert]  事务回滚: {e}")
            raise
        finally:
            conn.close()

        self.stats['end_time'] = datetime.now().isoformat()
        return self.stats

    def _flush_batch(self, conn, batch: List[Tuple]):
        """执行一批 Upsert 操作"""
        with conn.cursor() as cursor:
            for action, row, existing_id in batch:
                try:
                    if action == 'insert':
                        self._do_insert(cursor, row)
                    elif action == 'update':
                        self._do_update(cursor, row, existing_id)
                except Exception as e:
                    logger.warning(f"[Upsert] 单条写入失败: {e}")
                    self.stats['errors'] += 1

    # ---- 数据库操作 ----

    def _build_existing_index(self, cursor) -> Dict[str, Dict]:
        """
        构建已有数据索引。

        Returns:
            {business_key: {'id': int, 'fp': str}}
        """
        cursor.execute("""
            SELECT id, name, company, city, education, experience,
                   min_salary, max_salary, type, scale
            FROM employment
        """)
        index = {}
        for row in cursor.fetchall():
            bk = f"{row[1] or ''}|{row[2] or ''}|{row[3] or ''}".strip().lower()
            if not bk:
                continue
            fp = self._make_fingerprint({
                'name': row[1], 'company': row[2], 'city': row[3],
                'education': row[4], 'experience': row[5],
                'min_salary': row[6], 'max_salary': row[7],
                'type': row[8], 'scale': row[9],
            })
            # 同名同公司同城只保留第一个
            if bk not in index:
                index[bk] = {'id': row[0], 'fp': fp}
        return index

    def _make_business_key(self, row: Dict) -> str:
        """生成业务唯一键"""
        parts = []
        for f in UNIQUE_KEY_FIELDS:
            val = str(row.get(f, '') or '').strip().lower()
            parts.append(val)
        return '|'.join(parts)

    @staticmethod
    def _make_fingerprint(row: Dict) -> str:
        """计算记录指纹（与 scheduler.IncrementDetector 保持一致）"""
        parts = []
        for f in ['name', 'company', 'city', 'education', 'experience',
                   'min_salary', 'max_salary', 'type', 'scale']:
            val = str(row.get(f, '') or '').strip().lower()
            parts.append(val)
        return hashlib.md5('|'.join(parts).encode('utf-8')).hexdigest()

    def _do_insert(self, cursor, row: Dict):
        """执行 INSERT"""
        fields = [
            'name', 'region', 'company', 'scale',
            'min_salary', 'max_salary', 'avg_salary',
            'education', 'experience', 'label', 'skill', 'welfare',
            'city', 'type', 'industry_category', 'industry_sub',
            'data_source', 'post_time', 'data_version',
        ]
        values = []
        for f in fields:
            v = row.get(f, '')
            if f == 'data_version':
                v = self.stats['version']
            # pandas NaN → None (NULL)
            if isinstance(v, float) and np.isnan(v):
                v = None
            elif v is None:
                v = None
            elif f in ('min_salary', 'max_salary', 'avg_salary'):
                try:
                    v = float(v) if v != '' else 0.0
                except (ValueError, TypeError):
                    v = 0.0
            values.append(v)

        placeholders = ', '.join(['%s'] * len(fields))
        columns = ', '.join(fields)
        cursor.execute(
            f"INSERT INTO employment ({columns}) VALUES ({placeholders})",
            values,
        )

    def _do_update(self, cursor, row: Dict, record_id: int):
        """执行 UPDATE（只更新变化的字段）"""
        set_parts = []
        values = []

        for f in UPDATABLE_FIELDS:
            if f not in row:
                continue
            v = row[f]
            if isinstance(v, float) and np.isnan(v):
                continue
            set_parts.append(f"{f} = %s")
            values.append(v if v is not None else None)

        if not set_parts:
            return

        # 总是更新版本标记
        set_parts.append("data_version = %s")
        values.append(self.stats['version'])
        values.append(record_id)

        sql = f"UPDATE employment SET {', '.join(set_parts)} WHERE id = %s"
        cursor.execute(sql, values)

    # ---- Dry Run ----

    def _dry_run_analysis(self, df: pd.DataFrame) -> Dict:
        """预演模式：只做统计分析，不实际写入数据库"""
        logger.info(f"[Upsert]  DRY RUN 模式 — 预览分析（不写入）")

        conn = pymysql.connect(**self.db_config)
        try:
            with conn.cursor() as cursor:
                existing = self._build_existing_index(cursor)
        finally:
            conn.close()

        est_new = 0
        est_update = 0
        est_skip = 0

        seen_keys = set()
        for _, row in df.iterrows():
            row_dict = row.to_dict()
            bk = self._make_business_key(row_dict)

            # 同批次内去重
            if bk in seen_keys:
                continue
            seen_keys.add(bk)

            if bk not in existing:
                est_new += 1
            else:
                new_fp = self._make_fingerprint(row_dict)
                if new_fp != existing[bk].get('fp', ''):
                    est_update += 1
                else:
                    est_skip += 1

        report = {
            'dry_run': True,
            'total_input': len(df),
            'unique_input': len(seen_keys),
            'estimated_new': est_new,
            'estimated_update': est_update,
            'estimated_skip': est_skip,
            'existing_in_db': len(existing),
            'db_after_estimated': len(existing) + est_new,
            'new_rate': f"{est_new / max(len(seen_keys), 1) * 100:.1f}%",
            'version': self.stats['version'],
        }

        print(f"""
┌──────────────────────────────────────────┐
│  Upsert Dry Run Preview                  │
├──────────────────────────────────────────┤
│  Input rows:  {report['total_input']:>6}                     │
│  Unique:      {report['unique_input']:>6}                     │
│  DB existing: {report['existing_in_db']:>6}                     │
│  ─────────────────────────────           │
│  Est. INSERT: {report['estimated_new']:>6} (+{report['new_rate']})            │
│  Est. UPDATE: {report['estimated_update']:>6}                     │
│  Est. SKIP:   {report['estimated_skip']:>6}                     │
│  ─────────────────────────────           │
│  After merge: {report['db_after_estimated']:>6}                     │
│  Version:     {report['version']}             │
└──────────────────────────────────────────┘
        """)

        return report

    # ---- 统计 & 回滚 ----

    def get_db_stats(self) -> Dict:
        """获取 employment 表当前统计信息"""
        conn = pymysql.connect(**self.db_config)
        try:
            with conn.cursor(pymysql.cursors.DictCursor) as cursor:
                cursor.execute("SELECT COUNT(*) as total FROM employment")
                total = cursor.fetchone()['total']

                cursor.execute("""
                    SELECT COUNT(DISTINCT city) as cities,
                           COUNT(DISTINCT company) as companies,
                           ROUND(AVG(avg_salary), 0) as avg_salary
                    FROM employment
                    WHERE avg_salary IS NOT NULL
                """)
                overview = cursor.fetchone()

                cursor.execute("""
                    SELECT data_source, COUNT(*) as count
                    FROM employment
                    WHERE data_source IS NOT NULL AND data_source != ''
                    GROUP BY data_source
                    ORDER BY count DESC
                """)
                sources = cursor.fetchall()

                cursor.execute("""
                    SELECT data_version, COUNT(*) as count
                    FROM employment
                    WHERE data_version IS NOT NULL AND data_version != ''
                    GROUP BY data_version
                    ORDER BY data_version DESC
                    LIMIT 10
                """)
                versions = cursor.fetchall()

                return {
                    'total': total,
                    'cities': overview['cities'],
                    'companies': overview['companies'],
                    'avg_salary': float(overview['avg_salary'] or 0),
                    'data_sources': {s['data_source']: s['count'] for s in sources},
                    'recent_versions': [
                        {'version': v['data_version'], 'count': v['count']}
                        for v in versions
                    ],
                }
        finally:
            conn.close()

    def rollback_version(self, version: str) -> int:
        """
        回滚指定版本：删除该版本写入的所有数据。

        Args:
            version: 数据版本标识

        Returns:
            int: 删除的记录数
        """
        conn = pymysql.connect(**self.db_config)
        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT COUNT(*) FROM employment WHERE data_version = %s",
                    (version,)
                )
                count = cursor.fetchone()[0]

                if count == 0:
                    logger.warning(f"[Upsert] 版本 {version} 无数据，无需回滚")
                    return 0

                logger.warning(
                    f"[Upsert]  即将删除版本 {version} 的 {count} 条记录！"
                )
                cursor.execute(
                    "DELETE FROM employment WHERE data_version = %s",
                    (version,)
                )
                deleted = cursor.rowcount
            conn.commit()
            logger.info(f"[Upsert] 已回滚版本 {version}: 删除 {deleted} 条")
            return deleted
        except Exception as e:
            conn.rollback()
            logger.error(f"[Upsert] 回滚失败: {e}")
            raise
        finally:
            conn.close()

    def mark_stale_jobs(self, stale_ids: List[int]):
        """
        标记可能已下架的岗位（软删除：设为 is_active=False）。
        注意：需要在 employment 表中有 is_active 列。
        如果没有，这条方法只记录日志不做修改。

        Args:
            stale_ids: 可能已下架的 employment.id 列表
        """
        if not stale_ids:
            return

        conn = pymysql.connect(**self.db_config)
        try:
            with conn.cursor() as cursor:
                # 检查 is_active 列是否存在
                cursor.execute("""
                    SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = %s
                      AND TABLE_NAME = 'employment'
                      AND COLUMN_NAME = 'is_active'
                """, (self.db_config.get('database', 'db_spark_job_b'),))
                if cursor.fetchone()[0] == 0:
                    # 没有 is_active 列，尝试添加
                    try:
                        cursor.execute("""
                            ALTER TABLE employment
                            ADD COLUMN is_active TINYINT(1) DEFAULT 1
                            COMMENT '是否仍在招聘(1=是,0=已下架)'
                        """)
                        conn.commit()
                        logger.info("[Upsert] is_active 列已添加")
                    except Exception:
                        logger.warning(
                            f"[Upsert] 无法添加 is_active 列，"
                            f"将跳过 {len(stale_ids)} 条下架标记"
                        )
                        return

            with conn.cursor() as cursor:
                # 分批更新
                batch_size = 500
                for i in range(0, len(stale_ids), batch_size):
                    batch = stale_ids[i:i + batch_size]
                    placeholders = ','.join(['%s'] * len(batch))
                    cursor.execute(
                        f"UPDATE employment SET is_active = 0 "
                        f"WHERE id IN ({placeholders})",
                        batch,
                    )
            conn.commit()
            logger.info(f"[Upsert] 标记 {len(stale_ids)} 条岗位为可能已下架")
        except Exception as e:
            conn.rollback()
            logger.error(f"[Upsert] 下架标记失败: {e}")
        finally:
            conn.close()


# ============================================================
# 命令行入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description='增量入库管理器 — Upsert Engine',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 预览（不写入）
  python upsert_manager.py --input clean_xxx.csv --dry-run

  # 正式入库
  python upsert_manager.py --input clean_xxx.csv

  # 查看数据库当前统计
  python upsert_manager.py --stats

  # 回滚指定版本
  python upsert_manager.py --rollback crawl_20260709_020000
        """
    )
    parser.add_argument('--input', type=str, help='清洗后的 CSV 文件路径')
    parser.add_argument('--dry-run', action='store_true', help='预览模式，不实际写入')
    parser.add_argument('--version', type=str, help='自定义数据版本标识')
    parser.add_argument('--stats', action='store_true', help='查看数据库当前统计')
    parser.add_argument('--rollback', type=str, help='回滚指定版本的数据')
    parser.add_argument('--host', type=str, default='127.0.0.1')
    parser.add_argument('--user', type=str, default='root')
    parser.add_argument('--password', type=str, default=os.environ.get('DB_PASSWORD', ''))
    parser.add_argument('--database', type=str, default='db_spark_job_b')
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(message)s',
    )

    db_config = {
        'host': args.host,
        'user': args.user,
        'password': args.password,
        'database': args.database,
        'charset': 'utf8mb4',
    }

    mgr = UpsertManager(db_config)

    if args.stats:
        stats = mgr.get_db_stats()
        print(f"\nemployment table stats:")
        print(f"   Total:      {stats['total']:,}")
        print(f"   Cities:     {stats['cities']}")
        print(f"   Companies:  {stats['companies']}")
        print(f"   Avg salary: {stats['avg_salary']:,.0f}")
        print(f"   Sources:    {stats['data_sources']}")
        print(f"   Recent versions:")
        for v in stats['recent_versions']:
            print(f"     {v['version']}: {v['count']:,} rows")
        return

    if args.rollback:
        confirm = input(f"Confirm rollback of version {args.rollback}? Type yes: ")
        if confirm.lower() == 'yes':
            deleted = mgr.rollback_version(args.rollback)
            print(f"Deleted {deleted} records")
        else:
            print("Cancelled")
        return

    if not args.input:
        parser.print_help()
        return

    result = mgr.upsert(args.input, dry_run=args.dry_run, version=args.version)
    if args.dry_run:
        print("Dry run complete. Remove --dry-run to write to DB.")
    else:
        print(f"\nUpsert done: +{result['inserted']} inserted, "
              f"~{result['updated']} updated, "
              f"-{result['skipped']} skipped")


if __name__ == '__main__':
    main()
