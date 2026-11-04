"""
追加新采集数据到 MySQL — 不替换，只新增
=======================================
INSERT IGNORE：重复的 (name, company, city) 自动跳过
"""
import csv, pymysql, logging, os, re, sys
from datetime import datetime

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SOURCES = [
    os.path.join(SCRIPT_DIR, 'data', 'csv', 't1_full_jobs.csv'),
    os.path.join(SCRIPT_DIR, 'data', 'csv', 't2_full_jobs.csv'),
]

DB_CONFIG = {
    'host': '127.0.0.1', 'user': 'root', 'password': '',
    'database': 'db_spark_job_b', 'charset': 'utf8mb4',
}

CSV_TO_DB = {
    'job_name': 'name', 'job_place': 'region', 'job_company': 'company',
    'job_scale': 'scale', 'job_education': 'education',
    'job_experience': 'experience', 'job_label': 'label',
    'job_skill': 'skill', 'job_welfare': 'welfare',
    'city': 'city', 'type': 'type',
    'industry_category': 'industry_category',
    'industry_sub': 'industry_sub', 'data_source': 'data_source',
}

DB_COLS = [
    'name', 'region', 'company', 'scale',
    'min_salary', 'max_salary', 'avg_salary',
    'education', 'experience', 'label', 'skill', 'welfare',
    'city', 'type', 'industry_category', 'industry_sub',
    'data_source', 'post_time', 'job_tags', 'data_version',
]

BATCH = 500


def parse_salary(s):
    if not s: return 0, 0, 0
    s = str(s).strip()
    try:
        nums = re.findall(r'[\d.]+', s)
        if len(nums) >= 2:
            lo, hi = float(nums[0]), float(nums[1])
        elif len(nums) == 1:
            lo = hi = float(nums[0])
        else:
            return 0, 0, 0

        if '万/年' in s: lo, hi = lo * 10000 / 12, hi * 10000 / 12
        elif '万/月' in s: lo, hi = lo * 10000, hi * 10000
        elif '元/天' in s or '/天' in s: lo, hi = lo * 22, hi * 22
        elif '千/月' in s: lo, hi = lo * 1000, hi * 1000
        elif lo < 10: lo, hi = lo * 10000, hi * 10000
        else: lo, hi = lo * 1000, hi * 1000

        return int(lo), int(hi), int((lo + hi) / 2)
    except:
        return 0, 0, 0


def main():
    conn = pymysql.connect(**DB_CONFIG)
    cursor = conn.cursor()

    # Count before
    cursor.execute('SELECT COUNT(*) FROM employment')
    before = cursor.fetchone()[0]
    logger.info(f'Before: {before} rows')

    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    total_inserted = 0
    total_skipped = 0

    for src in SOURCES:
        if not os.path.isfile(src):
            logger.warning(f'Not found: {src}')
            continue

        rows = []
        with open(src, 'r', encoding='utf-8-sig') as f:
            for r in csv.DictReader(f):
                rows.append(r)
        logger.info(f'{os.path.basename(src)}: {len(rows)} rows')

        for i in range(0, len(rows), BATCH):
            batch = rows[i:i + BATCH]
            values = []
            for row in batch:
                db = {}
                for csv_k, db_k in CSV_TO_DB.items():
                    db[db_k] = row.get(csv_k, '')

                mn, mx, av = parse_salary(row.get('job_salary', ''))

                values.append((
                    db.get('name', ''),
                    db.get('region', ''),
                    db.get('company', ''),
                    db.get('scale', ''),
                    mn, mx, av,
                    db.get('education', ''),
                    db.get('experience', ''),
                    db.get('label', ''),
                    db.get('skill', ''),
                    db.get('welfare', ''),
                    db.get('city', ''),
                    db.get('type', ''),
                    db.get('industry_category', ''),
                    db.get('industry_sub', ''),
                    db.get('data_source', ''),
                    now, '', 'new_collect_v2',
                ))

            sql = """INSERT IGNORE INTO employment
                (name, region, company, scale, min_salary, max_salary, avg_salary,
                 education, experience, label, skill, welfare, city, type,
                 industry_category, industry_sub, data_source, post_time, job_tags, data_version)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"""

            cursor.executemany(sql, values)
            conn.commit()
            affected = cursor.rowcount
            total_inserted += affected
            total_skipped += (len(values) - affected)

        logger.info(f'  {os.path.basename(src)}: +{total_inserted} inserted, {total_skipped} skipped')

    # After
    cursor.execute('SELECT COUNT(*) FROM employment')
    after = cursor.fetchone()[0]
    logger.info(f'After: {after} rows (+{after - before})')

    # Distribution
    t1 = ['北京','上海','深圳','广州']
    t2 = ['杭州','苏州','成都','武汉','南京','重庆','天津','西安','长沙','青岛','郑州','东莞','宁波','合肥','佛山','无锡','厦门','福州','沈阳','济南','昆明','大连']

    for name, cities in [('T1', t1), ('T2', t2)]:
        ph = ','.join(['%s'] * len(cities))
        cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city IN ({ph})', cities)
        cnt = cursor.fetchone()[0]
        logger.info(f'{name}: {cnt} ({cnt/after*100:.1f}%)')

    all_t1t2 = t1 + t2
    ph = ','.join(['%s'] * len(all_t1t2))
    cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city NOT IN ({ph})', all_t1t2)
    t3 = cursor.fetchone()[0]
    logger.info(f'T3: {t3} ({t3/after*100:.1f}%)')

    conn.close()
    logger.info('Done!')


if __name__ == '__main__':
    main()
