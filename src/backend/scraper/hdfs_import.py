"""
HDFS数据导入 — 读取 city=* / part-00000.csv → 去重 → MySQL
"""
import csv, os, re, logging
from datetime import datetime
from collections import Counter
import pymysql

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')
logger = logging.getLogger('hdfs_import')

DB_CONFIG = {
    'host': '127.0.0.1', 'user': 'root', 'password': '',
    'database': 'db_spark_job_b', 'charset': 'utf8mb4',
}

HDFS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '..', 'data', 'hdfs', 'recruitment')

T1_CITIES = {'北京', '上海', '深圳', '广州'}
T2_CITIES = {
    '杭州', '苏州', '成都', '武汉', '南京', '重庆', '天津',
    '西安', '长沙', '青岛', '郑州', '东莞', '宁波', '合肥',
    '佛山', '无锡', '厦门', '福州', '沈阳', '济南', '昆明', '大连',
}
EXCLUDE_NAMES = ['实习', '实习生', 'intern', '兼职', '临时', '短期', '小时工', '钟点工', '暑假', '寒假', '志愿者', '义工']

# HDFS CSV columns (from targeted_hybrid_crawler.py output)
HDFS_HEADERS = [
    'name', 'region', 'company', 'scale', 'min_salary', 'max_salary',
    'avg_salary', 'education', 'experience', 'label', 'skill', 'welfare',
    'city', 'type', 'industry_category', 'industry_sub', 'data_source',
    'post_time', 'job_tags'
]


def parse_salary(val):
    """尝试将值转为整数"""
    if val is None or val == '':
        return 0
    try:
        return int(float(str(val).strip()))
    except:
        return 0


def is_excluded(name):
    name_lower = name.lower()
    for kw in EXCLUDE_NAMES:
        if kw.lower() in name_lower:
            return True
    return False


def read_hdfs_csv(filepath, city_name):
    """读取HDFS CSV文件"""
    if not os.path.isfile(filepath):
        return []
    rows = []
    try:
        with open(filepath, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # 标准化
                clean = {}
                name = row.get('name', '').strip()
                company = row.get('company', '').strip()
                city = row.get('city', city_name).strip()

                if not name or not company:
                    continue
                if is_excluded(name):
                    continue

                # 直接映射（HDFS CSV headers match DB columns）
                clean['name'] = name
                clean['region'] = row.get('region', city).strip()
                clean['company'] = company
                clean['scale'] = row.get('scale', '').strip()
                clean['min_salary'] = parse_salary(row.get('min_salary', 0))
                clean['max_salary'] = parse_salary(row.get('max_salary', 0))
                clean['avg_salary'] = parse_salary(row.get('avg_salary', 0))
                clean['education'] = row.get('education', '').strip()
                clean['experience'] = row.get('experience', '').strip()
                clean['label'] = row.get('label', '').strip()
                clean['skill'] = row.get('skill', '').strip()
                clean['welfare'] = row.get('welfare', '').strip()
                clean['city'] = city
                clean['type'] = row.get('type', '').strip()
                clean['industry_category'] = row.get('industry_category', '').strip()
                clean['industry_sub'] = row.get('industry_sub', '').strip()
                clean['data_source'] = row.get('data_source', 'hdfs').strip()
                clean['post_time'] = row.get('post_time', datetime.now().strftime('%Y-%m-%d')).strip()
                clean['job_tags'] = row.get('job_tags', '').strip()

                rows.append(clean)
    except Exception as e:
        logger.warning(f'  Error reading {filepath}: {e}')
    return rows


def main():
    logger.info('=' * 60)
    logger.info('  HDFS数据导入 MySQL')
    logger.info('=' * 60)

    # 1. 读取所有HDFS CSV
    all_rows = []
    city_stats = {}
    for d in sorted(os.listdir(HDFS_DIR)):
        if not d.startswith('city='):
            continue
        city_name = d[5:]
        csv_path = os.path.join(HDFS_DIR, d, 'part-00000.csv')
        rows = read_hdfs_csv(csv_path, city_name)
        if rows:
            all_rows.extend(rows)
            city_stats[city_name] = len(rows)

    logger.info(f'  城市: {len(city_stats)}个, 数据: {len(all_rows)}条')

    # 2. 去重 (name + company + city)
    seen = set()
    unique = []
    dup = 0
    for row in all_rows:
        key = (row['name'], row['company'], row['city'])
        if key not in seen:
            seen.add(key)
            unique.append(row)
        else:
            dup += 1
    logger.info(f'  去重后: {len(unique)}条 (移除{dup}条)')

    # 3. 梯队统计
    tier_count = Counter()
    for row in unique:
        c = row['city']
        if c in T1_CITIES:
            tier_count['T1'] += 1
        elif c in T2_CITIES:
            tier_count['T2'] += 1
        else:
            tier_count['T3'] += 1
    logger.info(f'  梯队: T1={tier_count["T1"]}, T2={tier_count["T2"]}, T3={tier_count["T3"]}')

    # 4. 连接MySQL
    conn = pymysql.connect(**DB_CONFIG)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT name, company, city FROM employment WHERE name != '' AND company != '' AND city != ''")
        existing = set()
        for row in cursor.fetchall():
            existing.add((row[0].strip(), row[1].strip(), row[2].strip()))
        logger.info(f'  DB现有: {len(existing)}条')

        # 5. 筛选新数据
        new_rows = []
        for row in unique:
            key = (row['name'], row['company'], row['city'])
            if key not in existing:
                new_rows.append(row)

        logger.info(f'  待导入: {len(new_rows)}条')

        new_tiers = Counter()
        for row in new_rows:
            c = row['city']
            if c in T1_CITIES:
                new_tiers['T1'] += 1
            elif c in T2_CITIES:
                new_tiers['T2'] += 1
            else:
                new_tiers['T3'] += 1
        logger.info(f'  新增: T1={new_tiers["T1"]}, T2={new_tiers["T2"]}, T3={new_tiers["T3"]}')

        if not new_rows:
            logger.info('  无新数据!')
            conn.close()
            return

        # 6. 批量插入
        BATCH = 500
        inserted = 0
        for i in range(0, len(new_rows), BATCH):
            batch = new_rows[i:i + BATCH]
            values = []
            for row in batch:
                values.append((
                    row['name'], row['region'], row['company'], row['scale'],
                    row['min_salary'], row['max_salary'], row['avg_salary'],
                    row['education'], row['experience'], row['label'],
                    row['skill'], row['welfare'], row['city'], row['type'],
                    row['industry_category'], row['industry_sub'],
                    row['data_source'], row['post_time'], row['job_tags'],
                ))

            sql = """INSERT INTO employment
                (name, region, company, scale, min_salary, max_salary, avg_salary,
                 education, experience, label, skill, welfare, city, type,
                 industry_category, industry_sub, data_source, post_time, job_tags)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"""
            cursor.executemany(sql, values)
            conn.commit()
            inserted += len(values)
            logger.info(f'  已导入: {inserted}/{len(new_rows)} ({inserted*100//len(new_rows)}%)')

        # 7. 最终统计
        cursor.execute('SELECT COUNT(*) FROM employment')
        final_total = cursor.fetchone()[0]
        logger.info(f'\n{"=" * 60}')
        logger.info(f'  HDFS导入完成! 总计: {final_total}条')

        for tier_name, city_set in [('T1-一线', T1_CITIES), ('T2-新一线', T2_CITIES)]:
            ph = ','.join(['%s'] * len(city_set))
            cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city IN ({ph})', list(city_set))
            cnt = cursor.fetchone()[0]
            logger.info(f'  {tier_name}: {cnt} ({cnt/final_total*100:.1f}%)')

        t1t2 = T1_CITIES | T2_CITIES
        ph = ','.join(['%s'] * len(t1t2))
        cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city NOT IN ({ph}) OR city IS NULL', list(t1t2))
        t3_cnt = cursor.fetchone()[0]
        logger.info(f'  T3-其他: {t3_cnt} ({t3_cnt/final_total*100:.1f}%)')

    except Exception as e:
        logger.error(f'导入失败: {e}', exc_info=True)
        conn.rollback()
    finally:
        conn.close()

    logger.info('Done!')


if __name__ == '__main__':
    main()
