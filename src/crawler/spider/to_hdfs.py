"""
HDFS 模拟存储 — 将清洗后数据按城市分区存储到本地文件系统
Windows 环境下用本地目录模拟 HDFS 的分布式文件存储结构

目录结构：
  /data/hdfs/recruitment/
    ├── city=北京/
    │   └── part-00000.csv
    ├── city=上海/
    │   └── part-00000.csv
    ├── city=深圳/
    │   └── part-00000.csv
    └── ...
"""
import os
import sys
import pandas as pd
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

# HDFS 模拟根目录
HDFS_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'data', 'hdfs')
RECRUITMENT_DIR = os.path.join(HDFS_ROOT, 'recruitment')


def ensure_dir(path):
    """确保目录存在"""
    os.makedirs(path, exist_ok=True)


def save_to_hdfs(input_csv='cleaned_jobs.csv', base_dir=None):
    """
    将清洗后的 CSV 按城市分区存储到 HDFS 模拟目录

    Args:
        input_csv: 输入CSV文件路径
        base_dir: HDFS根目录（默认使用 RECRUITMENT_DIR）
    """
    if base_dir is None:
        base_dir = RECRUITMENT_DIR

    # 查找输入文件
    search_paths = [
        input_csv,
        os.path.join(os.path.dirname(__file__), input_csv),
        os.path.join(os.path.dirname(os.path.dirname(__file__)), input_csv),
    ]

    found = None
    for p in search_paths:
        if os.path.exists(p):
            found = p
            break

    if not found:
        logger.error(f"找不到输入文件: {input_csv}")
        logger.info(f"搜索路径: {search_paths}")
        # 尝试从MySQL导出
        logger.info("尝试从MySQL导出数据...")
        return export_from_mysql(base_dir)

    logger.info(f"读取数据: {found}")
    df = pd.read_csv(found)
    logger.info(f"共 {len(df)} 条记录, {df['city'].nunique()} 个城市")

    # 清理旧数据
    if os.path.exists(base_dir):
        import shutil
        shutil.rmtree(base_dir)
        logger.info(f"清理旧HDFS目录: {base_dir}")

    ensure_dir(base_dir)

    # 按城市分区写入
    total_written = 0
    for city, group in df.groupby('city'):
        if not city or pd.isna(city):
            city = '未知'

        # 清理城市名中的特殊字符
        safe_city = str(city).replace('/', '_').replace('\\', '_').replace(':', '_')
        city_dir = os.path.join(base_dir, f'city={safe_city}')
        ensure_dir(city_dir)

        part_file = os.path.join(city_dir, 'part-00000.csv')
        group.to_csv(part_file, index=False, encoding='utf-8-sig')
        total_written += len(group)
        logger.info(f"  city={safe_city}: {len(group)} 条记录")

    # 写入 _SUCCESS 标记文件
    with open(os.path.join(base_dir, '_SUCCESS'), 'w') as f:
        f.write('')

    logger.info(f"HDFS模拟存储完成: {total_written} 条记录 → {base_dir}")
    return total_written


def export_from_mysql(base_dir):
    """从MySQL直接导出到HDFS模拟目录"""
    import pymysql

    db_config = {
        'host': '127.0.0.1',
        'user': 'root',
        'password': os.environ.get('DB_PASSWORD', ''),
        'database': 'db_spark_job_b',
        'charset': 'utf8mb4',
    }

    try:
        conn = pymysql.connect(**db_config)
        df = pd.read_sql("SELECT * FROM employment", conn)
        conn.close()
        logger.info(f"从MySQL读取 {len(df)} 条记录")

        if os.path.exists(base_dir):
            import shutil
            shutil.rmtree(base_dir)
        ensure_dir(base_dir)

        total_written = 0
        for city, group in df.groupby('city'):
            if not city or pd.isna(city):
                city = '未知'
            safe_city = str(city).replace('/', '_').replace('\\', '_').replace(':', '_')
            city_dir = os.path.join(base_dir, f'city={safe_city}')
            ensure_dir(city_dir)
            part_file = os.path.join(city_dir, 'part-00000.csv')
            group.to_csv(part_file, index=False, encoding='utf-8-sig')
            total_written += len(group)

        with open(os.path.join(base_dir, '_SUCCESS'), 'w') as f:
            f.write('')

        logger.info(f"MySQL → HDFS模拟存储完成: {total_written} 条记录")
        return total_written
    except Exception as e:
        logger.error(f"MySQL导出失败: {e}")
        return 0


def read_from_hdfs(base_dir=None):
    """
    从HDFS模拟目录读取所有数据

    Returns:
        pd.DataFrame: 合并后的DataFrame
    """
    if base_dir is None:
        base_dir = RECRUITMENT_DIR

    if not os.path.exists(base_dir):
        logger.error(f"HDFS目录不存在: {base_dir}")
        return pd.DataFrame()

    all_data = []
    for item in os.listdir(base_dir):
        item_path = os.path.join(base_dir, item)
        if os.path.isdir(item_path) and item.startswith('city='):
            for f in os.listdir(item_path):
                if f.endswith('.csv'):
                    fp = os.path.join(item_path, f)
                    df = pd.read_csv(fp)
                    all_data.append(df)
                    logger.info(f"读取: {item}/{f} ({len(df)} 条)")

    if all_data:
        result = pd.concat(all_data, ignore_index=True)
        logger.info(f"总计读取 {len(result)} 条记录")
        return result
    return pd.DataFrame()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='HDFS模拟存储工具')
    parser.add_argument('--input', type=str, default='final_job_data_clean.csv', help='输入CSV文件')
    parser.add_argument('--mode', type=str, choices=['save', 'read', 'export'], default='save',
                        help='模式: save(从CSV存储), read(从HDFS读取), export(从MySQL导出)')
    parser.add_argument('--dir', type=str, default=None, help='HDFS目录')
    args = parser.parse_args()

    if args.mode == 'save':
        save_to_hdfs(args.input, args.dir)
    elif args.mode == 'read':
        df = read_from_hdfs(args.dir)
        if not df.empty:
            print(f"\n数据预览:\n{df.head()}")
            print(f"\n数据统计:\n{df.describe()}")
    elif args.mode == 'export':
        export_from_mysql(args.dir or RECRUITMENT_DIR)
