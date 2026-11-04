"""
导入平衡数据到 MySQL
=====================
读取 balanced_data.csv → 清空 employment 表 → 批量插入
"""
import csv, pymysql, logging, sys, os

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT = os.path.join(SCRIPT_DIR, 'data', 'csv', 'balanced_data.csv')

DB_CONFIG = {
    'host': '127.0.0.1', 'user': 'root', 'password': '',
    'database': 'db_spark_job_b', 'charset': 'utf8mb4',
}

# CSV → DB column mapping
COLUMN_MAP = {
    'job_name': 'name', 'job_place': 'region', 'job_company': 'company',
    'job_scale': 'scale', 'job_salary': 'salary_desc',
    'job_education': 'education', 'job_experience': 'experience',
    'job_label': 'label', 'job_skill': 'skill', 'job_welfare': 'welfare',
    'city': 'city', 'type': 'type',
    'industry_category': 'industry_category', 'industry_sub': 'industry_sub',
    'data_source': 'data_source',
}

BATCH_SIZE = 500


def parse_salary(salary_str):
    """解析薪资字符串为 min/max/avg"""
    if not salary_str:
        return None, None, None
    s = str(salary_str).strip()
    try:
        # Format: 10-15K or 10K-15K or 1-2万/月
        import re
        # Extract numbers
        nums = re.findall(r'[\d.]+', s)
        if len(nums) >= 2:
            lo, hi = float(nums[0]), float(nums[1])
        elif len(nums) == 1:
            lo = hi = float(nums[0])
        else:
            return None, None, None

        # Unit detection
        if '万/年' in s or 'W/年' in s or '万/年' in s:
            lo, hi = lo * 10000 / 12, hi * 10000 / 12
        elif '万/月' in s or 'W/月' in s:
            lo, hi = lo * 10000, hi * 10000
        elif '元/天' in s or '/天' in s:
            lo, hi = lo * 22, hi * 22
        elif '千/月' in s:
            lo, hi = lo * 1000, hi * 1000
        # Default: assume K/month

        if lo > 200 or hi > 200:  # Already in raw numbers
            pass
        elif lo < 10 and hi < 10:  # 万/月 format
            lo, hi = lo * 10000, hi * 10000
        else:  # K/month format
            lo, hi = lo * 1000, hi * 1000

        avg = (lo + hi) / 2
        return int(lo), int(hi), int(avg)
    except:
        return None, None, None


def main():
    if not os.path.isfile(INPUT):
        logger.error(f'Input file not found: {INPUT}')
        sys.exit(1)

    # Read CSV
    rows = []
    with open(INPUT, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(r)
    logger.info(f'Read {len(rows)} rows from {os.path.basename(INPUT)}')

    # Connect to MySQL
    conn = pymysql.connect(**DB_CONFIG)
    cursor = conn.cursor()

    try:
        # Backup count
        cursor.execute('SELECT COUNT(*) FROM employment')
        old_count = cursor.fetchone()[0]
        logger.info(f'Current employment table: {old_count} rows')

        # Truncate
        logger.info('Truncating employment table...')
        cursor.execute('TRUNCATE TABLE employment')
        conn.commit()
        logger.info('Table truncated')

        # Insert in batches
        inserted = 0
        from datetime import datetime
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        for i in range(0, len(rows), BATCH_SIZE):
            batch = rows[i:i + BATCH_SIZE]
            values = []

            for row in batch:
                # Map CSV columns to DB columns
                db_row = {}
                for csv_col, db_col in COLUMN_MAP.items():
                    db_row[db_col] = row.get(csv_col, '')

                # Parse salary
                min_sal, max_sal, avg_sal = parse_salary(db_row.get('salary_desc', ''))
                db_row['min_salary'] = min_sal or 0
                db_row['max_salary'] = max_sal or 0
                db_row['avg_salary'] = avg_sal or 0

                # Default values
                db_row['post_time'] = now
                db_row['job_tags'] = ''
                db_row['data_version'] = 'balanced_v2'

                values.append((
                    db_row.get('name', ''),
                    db_row.get('region', ''),
                    db_row.get('company', ''),
                    db_row.get('scale', ''),
                    db_row['min_salary'],
                    db_row['max_salary'],
                    db_row['avg_salary'],
                    db_row.get('education', ''),
                    db_row.get('experience', ''),
                    db_row.get('label', ''),
                    db_row.get('skill', ''),
                    db_row.get('welfare', ''),
                    db_row.get('city', ''),
                    db_row.get('type', ''),
                    db_row.get('industry_category', ''),
                    db_row.get('industry_sub', ''),
                    db_row.get('data_source', ''),
                    db_row['post_time'],
                    db_row['job_tags'],
                    db_row['data_version'],
                ))

            # Bulk insert
            sql = """INSERT INTO employment
                (name, region, company, scale, min_salary, max_salary, avg_salary,
                 education, experience, label, skill, welfare, city, type,
                 industry_category, industry_sub, data_source, post_time, job_tags, data_version)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"""

            cursor.executemany(sql, values)
            conn.commit()
            inserted += len(values)
            logger.info(f'  Inserted {inserted}/{len(rows)} ({inserted*100//len(rows)}%)')

        # Verify
        cursor.execute('SELECT COUNT(*) FROM employment')
        new_count = cursor.fetchone()[0]
        logger.info(f'\nImport complete: {old_count} → {new_count} rows')

        # City tier stats
        logger.info(f'\nCity tier distribution in DB:')
        t1 = {'北京','上海','深圳','广州'}
        t2 = {'杭州','苏州','成都','武汉','南京','重庆','天津','西安','长沙','青岛','郑州','东莞','宁波','合肥','佛山','无锡','厦门','福州','沈阳','济南','昆明','大连'}

        for tier_name, city_set in [('T1', t1), ('T2', t2)]:
            placeholders = ','.join(['%s'] * len(city_set))
            cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city IN ({placeholders})', list(city_set))
            cnt = cursor.fetchone()[0]
            logger.info(f'  {tier_name}: {cnt} ({cnt/new_count*100:.1f}%)')

        cursor.execute(f'SELECT COUNT(*) FROM employment')
        t3_cnt = new_count - sum(1 for _ in [])
        # T3 = total - T1 - T2
        cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city NOT IN (SELECT city FROM employment WHERE city IN (%s))')
        # Simpler:
        t1t2 = t1 | t2
        placeholders = ','.join(['%s'] * len(t1t2))
        cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city NOT IN ({placeholders})', list(t1t2))
        t3_cnt = cursor.fetchone()[0]
        logger.info(f'  T3: {t3_cnt} ({t3_cnt/new_count*100:.1f}%)')

    except Exception as e:
        logger.error(f'Error: {e}')
        conn.rollback()
        # Restore from backup if possible
        logger.error('Import failed, table may be empty! Restore from merged_all.csv if needed.')
        raise
    finally:
        cursor.close()
        conn.close()

    logger.info('Done!')


if __name__ == '__main__':
    main()
