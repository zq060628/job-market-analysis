"""
数据清洗 & HDFS 合并 — 采集后处理管线
=====================================
1. 读取新采集的数据 + 现有 HDFS 数据
2. 去重（基于 job_name + company + city）
3. 质量过滤（去除无效/测试数据）
4. 按城市重新分区写入 HDFS
5. 输出最终分布报告

用法:
  python merge_to_hdfs.py --new targeted_hybrid_jobs.csv
  python merge_to_hdfs.py --new targeted_hybrid_jobs.csv --dry-run  # 仅预览
"""

import csv
import json
import os
import sys
import shutil
import logging
import argparse
from collections import Counter
from datetime import datetime

import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# 路径配置
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SPIDER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)))
HDFS_DIR = os.path.join(BASE_DIR, 'data', 'hdfs', 'recruitment')


def load_hdfs_data(hdfs_dir=HDFS_DIR):
    """从 HDFS 模拟目录加载所有现有数据"""
    if not os.path.exists(hdfs_dir):
        logger.warning(f'HDFS 目录不存在: {hdfs_dir}')
        return pd.DataFrame()

    all_dfs = []
    for item in os.listdir(hdfs_dir):
        item_path = os.path.join(hdfs_dir, item)
        if os.path.isdir(item_path) and item.startswith('city='):
            for f in os.listdir(item_path):
                if f.endswith('.csv'):
                    fp = os.path.join(item_path, f)
                    try:
                        df = pd.read_csv(fp)
                        all_dfs.append(df)
                    except Exception as e:
                        logger.warning(f'读取失败: {fp}: {e}')

    if all_dfs:
        result = pd.concat(all_dfs, ignore_index=True)
        logger.info(f'从 HDFS 读取: {len(result)} 条记录, {result["city"].nunique()} 个城市')
        return result
    return pd.DataFrame()


def load_new_data(filepath):
    """加载新采集的数据"""
    if not os.path.exists(filepath):
        logger.error(f'文件不存在: {filepath}')
        return pd.DataFrame()

    df = pd.read_csv(filepath)
    logger.info(f'新数据: {len(df)} 条记录, {df["city"].nunique()} 个城市')
    return df


def clean_dataframe(df, source_label=''):
    """清洗 DataFrame"""
    initial = len(df)
    issues = []

    # 1. 去除空行
    df = df.dropna(subset=['job_name', 'city'])
    if len(df) < initial:
        issues.append(f'去除空行: {initial - len(df)} 条')

    # 2. 去除明显无效数据
    df = df[~df['job_name'].str.contains('test|测试|TEST', na=False)]
    if len(df) < initial:
        issues.append(f'去除测试数据')

    # 3. city 字段标准化
    df['city'] = df['city'].astype(str).str.strip()

    # 4. 去除异常薪资（如果有 salary 列且看起来不正常）
    # 保留所有数据，不做薪资过滤

    # 5. 去除完全重复行
    before_dedup = len(df)
    if 'job_name' in df.columns and 'job_company' in df.columns and 'city' in df.columns:
        df = df.drop_duplicates(subset=['job_name', 'job_company', 'city'], keep='first')
        dup_count = before_dedup - len(df)
        if dup_count > 0:
            issues.append(f'去除重复: {dup_count} 条')

    # 6. 去除异常短/长的岗位名
    df = df[df['job_name'].str.len().between(2, 100)]

    final = len(df)
    if issues:
        for issue in issues:
            logger.info(f'  [{source_label}] {issue}')
    logger.info(f'  [{source_label}] {initial} → {final} 条 (过滤 {initial - final} 条)')

    return df


def merge_and_dedup(existing_df, new_df):
    """合并新旧数据并去重"""
    if existing_df.empty:
        return new_df
    if new_df.empty:
        return existing_df

    combined = pd.concat([existing_df, new_df], ignore_index=True)

    # 基于 (岗位名+公司+城市) 去重，保留第一次出现
    before = len(combined)
    combined = combined.drop_duplicates(
        subset=['job_name', 'job_company', 'city'],
        keep='first'
    )
    after = len(combined)
    logger.info(f'合并去重: {before} → {after} 条 (去重 {before - after} 条)')

    return combined


def write_to_hdfs(df, hdfs_dir=HDFS_DIR, backup=True):
    """写入 HDFS 模拟目录"""
    # 备份旧数据
    if backup and os.path.exists(hdfs_dir):
        backup_dir = hdfs_dir + f'_backup_{datetime.now().strftime("%Y%m%d_%H%M%S")}'
        shutil.move(hdfs_dir, backup_dir)
        logger.info(f'旧数据备份到: {backup_dir}')

    # 清空重建
    if os.path.exists(hdfs_dir):
        shutil.rmtree(hdfs_dir)
    os.makedirs(hdfs_dir, exist_ok=True)

    total = 0
    city_stats = {}
    for city, group in df.groupby('city'):
        if not city or pd.isna(city) or str(city).strip() == '':
            city = '未知'
        safe_city = str(city).replace('/', '_').replace('\\', '_').replace(':', '_')
        city_dir = os.path.join(hdfs_dir, f'city={safe_city}')
        os.makedirs(city_dir, exist_ok=True)

        part_file = os.path.join(city_dir, 'part-00000.csv')
        group.to_csv(part_file, index=False, encoding='utf-8-sig')
        total += len(group)
        city_stats[safe_city] = len(group)

    # 写入 _SUCCESS 标记
    with open(os.path.join(hdfs_dir, '_SUCCESS'), 'w') as f:
        f.write('')

    logger.info(f'HDFS 写入完成: {total} 条 → {len(city_stats)} 个城市')
    return city_stats


def print_distribution(city_stats, title='最终城市分布'):
    """打印分布报告"""
    total = sum(city_stats.values())
    print(f'\n{"="*60}')
    print(f'  {title}')
    print(f'  总计: {total} 条 | {len(city_stats)} 个城市')
    print(f'{"="*60}')

    # 分级
    tiers = {
        '[A] 充足 (>=100条)': [],
        '[B] 良好 (50-99条)': [],
        '[C] 一般 (20-49条)': [],
        '[D] 不足 (<20条)': [],
    }

    sorted_cities = sorted(city_stats.items(), key=lambda x: x[1], reverse=True)
    for city, count in sorted_cities:
        pct = count / total * 100
        if count >= 100:
            tiers['[A] 充足 (>=100条)'].append((city, count, pct))
        elif count >= 50:
            tiers['[B] 良好 (50-99条)'].append((city, count, pct))
        elif count >= 20:
            tiers['[C] 一般 (20-49条)'].append((city, count, pct))
        else:
            tiers['[D] 不足 (<20条)'].append((city, count, pct))

    for label, items in tiers.items():
        if items:
            print(f'\n  {label}: {len(items)} 个城市')
            for city, count, pct in items:
                bar = '#' * int(count / max(1, total/50))
                print(f'    {city:<8} {count:>5} 条 ({pct:>4.1f}%) {bar}')

    # 保存 JSON 报告
    report = {
        'timestamp': datetime.now().isoformat(),
        'total': total,
        'num_cities': len(city_stats),
        'distribution': [{'city': c, 'count': n, 'pct': round(n/total*100, 1)}
                        for c, n in sorted_cities],
        'tiers': {
            label: len(items) for label, items in tiers.items()
        },
    }
    report_path = os.path.join(os.path.dirname(HDFS_DIR), 'distribution_report.json')
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    logger.info(f'分布报告已保存: {report_path}')


def main():
    parser = argparse.ArgumentParser(description='数据合并 → HDFS 分区存储')
    parser.add_argument('--new', type=str, default='targeted_hybrid_jobs.csv',
                        help='新采集的 CSV 文件')
    parser.add_argument('--new-files', type=str, nargs='*',
                        help='多个新 CSV 文件')
    parser.add_argument('--hdfs-dir', type=str, default=HDFS_DIR,
                        help='HDFS 目录路径')
    parser.add_argument('--dry-run', action='store_true',
                        help='仅预览，不实际写入')
    parser.add_argument('--no-backup', action='store_true',
                        help='不备份旧数据')
    args = parser.parse_args()

    # 1. 加载现有 HDFS 数据
    logger.info('=' * 60)
    logger.info('Step 1: 加载现有 HDFS 数据')
    logger.info('=' * 60)
    existing = load_hdfs_data(args.hdfs_dir)

    # 2. 加载新数据
    logger.info('\n' + '=' * 60)
    logger.info('Step 2: 加载新采集数据')
    logger.info('=' * 60)

    new_files = args.new_files if args.new_files else [args.new]
    new_dfs = []
    for f in new_files:
        if os.path.exists(f):
            df = load_new_data(f)
            if not df.empty:
                new_dfs.append(df)
        else:
            logger.warning(f'文件不存在跳过: {f}')

    if not new_dfs:
        logger.error('没有找到任何新数据文件！')
        if not existing.empty:
            logger.info('仅显示现有数据分布:')
            city_stats = existing.groupby('city').size().to_dict()
            print_distribution(city_stats, '现有数据分布')
        return

    new_data = pd.concat(new_dfs, ignore_index=True) if len(new_dfs) > 1 else new_dfs[0]
    logger.info(f'新数据合计: {len(new_data)} 条')

    # 3. 清洗
    logger.info('\n' + '=' * 60)
    logger.info('Step 3: 数据清洗')
    logger.info('=' * 60)
    existing_clean = clean_dataframe(existing, '现有数据') if not existing.empty else existing
    new_clean = clean_dataframe(new_data, '新数据')

    # 4. 合并去重
    logger.info('\n' + '=' * 60)
    logger.info('Step 4: 合并 & 去重')
    logger.info('=' * 60)
    merged = merge_and_dedup(existing_clean, new_clean)

    # 5. 写入 HDFS
    if args.dry_run:
        logger.info('\n[DRY RUN] 跳过写入，仅显示预览')
        city_stats = merged.groupby('city').size().to_dict()
    else:
        logger.info('\n' + '=' * 60)
        logger.info('Step 5: 写入 HDFS')
        logger.info('=' * 60)
        city_stats = write_to_hdfs(merged, args.hdfs_dir, backup=not args.no_backup)

    # 6. 分布报告
    print_distribution(city_stats)

    # 7. 对比改善情况
    if not existing.empty:
        old_stats = existing.groupby('city').size().to_dict()
        print(f'\n{"="*60}')
        print(f'  数据改善对比')
        print(f'{"="*60}')
        improved = []
        for city, new_count in city_stats.items():
            old_count = old_stats.get(city, 0)
            if new_count > old_count:
                improved.append((city, old_count, new_count, new_count - old_count))

        improved.sort(key=lambda x: x[3], reverse=True)
        for city, old, new, diff in improved[:20]:
            print(f'  {city:<8} {old:>4} → {new:>4} 条 (+{diff})')
        if len(improved) > 20:
            print(f'  ... 共 {len(improved)} 个城市有增长')


if __name__ == '__main__':
    main()
