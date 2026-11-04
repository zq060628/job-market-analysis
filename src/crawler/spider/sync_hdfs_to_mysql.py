"""
Sync HDFS data to MySQL with salary parsing
"""
import pymysql, os, pandas as pd
import numpy as np
import re

HDFS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../data/hdfs/recruitment')

def parse_salary(text):
    """Parse salary text like '9-13K' to (min, max, avg) in decimal"""
    if not text or pd.isna(text) or not isinstance(text, str):
        return None, None, None
    text = str(text).strip().upper().replace('K', '000').replace('W', '0000')
    # Match patterns like '9-13千', '9000-13000', '9-13K'
    m = re.match(r'(\d+\.?\d*)\s*-\s*(\d+\.?\d*)\s*(?:[元块]|$)?', text)
    if m:
        lo = float(m.group(1))
        hi = float(m.group(2))
        # If values look like 9 and 13 (K notation converted), they'd be 9000, 13000
        # But the regex already handled K -> 000, so 9K -> 9000
        return lo, hi, (lo + hi) / 2
    # Single value
    m = re.match(r'(\d+\.?\d*)', text)
    if m:
        v = float(m.group(1))
        return v, v, v
    return None, None, None

# Load HDFS
print('Loading HDFS...')
dfs = []
for d in os.listdir(HDFS_DIR):
    p = os.path.join(HDFS_DIR, d)
    if os.path.isdir(p) and d.startswith('city='):
        for f in os.listdir(p):
            if f.endswith('.csv'):
                dfs.append(pd.read_csv(os.path.join(p, f)))
df = pd.concat(dfs, ignore_index=True)
print(f'Loaded: {len(df)} records')

# Parse salaries
print('Parsing salaries...')
mins, maxs, avgs = [], [], []
for _, row in df.iterrows():
    sal = row.get('avg_salary', '')
    lo, hi, avg = parse_salary(sal)
    mins.append(lo)
    maxs.append(hi)
    avgs.append(avg)

df['min_salary'] = mins
df['max_salary'] = maxs
df['avg_salary'] = avgs

parsed = sum(1 for v in avgs if v is not None)
print(f'Parsed salaries: {parsed}/{len(df)}')

# MySQL columns needed
mysql_cols = [
    'name', 'region', 'company', 'scale', 'min_salary', 'max_salary', 'avg_salary',
    'education', 'experience', 'label', 'skill', 'welfare', 'city', 'type',
    'industry_category', 'industry_sub', 'data_source'
]

# Connect and truncate
conn = pymysql.connect(host='127.0.0.1', user='root', password=os.environ.get('DB_PASSWORD', ''),
                       database='db_spark_job_b', charset='utf8mb4')
cur = conn.cursor()
print('Truncating...')
cur.execute('TRUNCATE TABLE employment')

# Insert
placeholders = ', '.join(['%s'] * len(mysql_cols))
sql = f'INSERT INTO employment ({chr(44).join(mysql_cols)}) VALUES ({placeholders})'

batch = []
total = 0
for _, row in df.iterrows():
    vals = []
    for c in mysql_cols:
        v = row.get(c)
        if pd.isna(v):
            vals.append(None)
        elif isinstance(v, (np.integer,)):
            vals.append(int(v))
        elif isinstance(v, (np.floating,)):
            vals.append(float(v))
        else:
            vals.append(v)
    batch.append(tuple(vals))
    if len(batch) >= 500:
        cur.executemany(sql, batch)
        conn.commit()
        total += len(batch)
        print(f'  {total}/{len(df)}')
        batch = []

if batch:
    cur.executemany(sql, batch)
    conn.commit()
    total += len(batch)

print(f'Inserted: {total}')
cur.execute('SELECT COUNT(*) FROM employment')
print(f'MySQL: {cur.fetchone()[0]} records')
conn.close()
print('Done!')
