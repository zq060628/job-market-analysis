"""恢复 employment 表从备份"""
import pymysql, csv, logging, sys, os

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKUP = os.path.join(SCRIPT_DIR, 'data', 'csv', 'employment_backup.csv')

if not os.path.isfile(BACKUP):
    logger.error(f'Backup not found: {BACKUP}')
    sys.exit(1)

conn = pymysql.connect(host='127.0.0.1', user='root', password='', database='db_spark_job_b', charset='utf8mb4')
cursor = conn.cursor()

# Read backup
with open(BACKUP, 'r', encoding='utf-8-sig') as f:
    reader = csv.DictReader(f)
    all_rows = list(reader)

logger.info(f'Read {len(all_rows)} rows from backup')

# Get columns excluding 'id' (auto-increment)
with open(BACKUP, 'r', encoding='utf-8-sig') as f:
    headers = f.readline().strip().split(',')

# Clean headers, remove id
cols = [h.strip().strip('"').strip("'") for h in headers if h.strip().strip('"').strip("'") != 'id']
logger.info(f'Columns: {cols[:5]}... ({len(cols)} total)')

# Truncate
cursor.execute('TRUNCATE TABLE employment')
conn.commit()
logger.info('Table truncated')

# Build INSERT
col_names = ', '.join([f'`{c}`' for c in cols])
placeholders = ', '.join(['%s'] * len(cols))
sql = f'INSERT INTO employment ({col_names}) VALUES ({placeholders})'

# Insert in batches
batch_size = 500
inserted = 0
for i in range(0, len(all_rows), batch_size):
    batch = all_rows[i:i + batch_size]
    values = []
    for row in batch:
        vals = []
        for c in cols:
            v = row.get(c, '')
            # Handle empty values for various field types
            if v == '' and c in ('post_time',):
                v = None
            elif v == '' and c in ('min_salary', 'max_salary', 'avg_salary'):
                v = 0
            elif v == '' and c in ('is_active',):
                v = 1
            elif v == '' and c in ('data_version',):
                v = 'backup'
            vals.append(v)
        values.append(vals)
    cursor.executemany(sql, values)
    conn.commit()
    inserted += len(values)

logger.info(f'Restored {inserted} rows')

# Verify
cursor.execute('SELECT COUNT(*) FROM employment')
total = cursor.fetchone()[0]
logger.info(f'Table now: {total} rows')

t1 = ['北京','上海','深圳','广州']
t2 = ['杭州','苏州','成都','武汉','南京','重庆','天津','西安','长沙','青岛','郑州','东莞','宁波','合肥','佛山','无锡','厦门','福州','沈阳','济南','昆明','大连']

for name, cities in [('T1', t1), ('T2', t2)]:
    ph = ','.join(['%s'] * len(cities))
    cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city IN ({ph})', cities)
    cnt = cursor.fetchone()[0]
    logger.info(f'{name}: {cnt} ({cnt/total*100:.1f}%)')

all_t1t2 = t1 + t2
ph = ','.join(['%s'] * len(all_t1t2))
cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city NOT IN ({ph})', all_t1t2)
t3 = cursor.fetchone()[0]
logger.info(f'T3: {t3} ({t3/total*100:.1f}%)')

conn.close()
logger.info('Rollback complete!')
