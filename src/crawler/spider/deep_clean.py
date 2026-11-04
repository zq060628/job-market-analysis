"""
Deep data cleaning: remove unrepresentative records, normalize fields
"""
import pymysql, os, pandas as pd, numpy as np, shutil, re
from datetime import datetime
from collections import Counter

HDFS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../data/hdfs/recruitment')
conn = pymysql.connect(host='127.0.0.1', user='root', password=os.environ.get('DB_PASSWORD', ''),
                       database='db_spark_job_b', charset='utf8mb4')
cur = conn.cursor()

# Load all from MySQL
print('Loading from MySQL...')
df = pd.read_sql('SELECT * FROM employment', conn)
initial = len(df)
print(f'Initial: {initial} records')

issues_log = []

# ======================
# 1. REMOVE RECORDS WITH UNPARSEABLE SALARY (< 200 = clearly wrong daily rates)
# ======================
low_sal_mask = (df['avg_salary'] < 200) & (df['avg_salary'].notna()) & (df['avg_salary'] > 0)
n_low = low_sal_mask.sum()
if n_low > 0:
    # These are real internship postings but salary parser failed (daily rate -> monthly)
    # Don't delete, just set salary to NULL
    df.loc[low_sal_mask, ['min_salary', 'max_salary', 'avg_salary']] = None
    issues_log.append(f'Fixed {n_low} records with unparseable salary (<200): set to NULL (daily rates mis-parsed)')

# ======================
# 2. SET SALARY 200-500 TO NULL (uncertain parsing)
# ======================
mid_sal_mask = (df['avg_salary'] >= 200) & (df['avg_salary'] < 500) & (df['avg_salary'].notna())
n_mid = mid_sal_mask.sum()
if n_mid > 0:
    df.loc[mid_sal_mask, ['min_salary', 'max_salary', 'avg_salary']] = None
    issues_log.append(f'Fixed {n_mid} records with suspicious salary (200-500): set to NULL')

# ======================
# 3. MARK EXTREME OUTLIER (>80k) - keep but flag
# ======================
outlier_mask = df['avg_salary'] > 80000
n_outlier = outlier_mask.sum()
if n_outlier > 0:
    issues_log.append(f'Flagged {n_outlier} extreme salary outlier(s) (>80k/month) - kept but noted')

# ======================
# 4. REMOVE RECORDS WITH EMPTY NAME/COMPANY/CITY
# ======================
before = len(df)
df = df[df['name'].notna() & (df['name'].astype(str).str.strip() != '')]
df = df[df['company'].notna() & (df['company'].astype(str).str.strip() != '')]
df = df[df['city'].notna() & (df['city'].astype(str).str.strip() != '')]
removed = before - len(df)
if removed:
    issues_log.append(f'Removed {removed} records with empty name/company/city')

# ======================
# 5. NORMALIZE TEXT FIELDS
# ======================
before = len(df)

# Normalize education
edu_map = {
    '学历不限': '学历不限', '中专': '中专', '中技': '中专/中技',
    '中专/中技': '中专/中技', '大专': '大专', '本科': '本科',
    '硕士': '硕士', '博士': '博士', 'MBA': '硕士',
    '': '学历不限', None: '学历不限',
}
df['education'] = df['education'].fillna('学历不限')
df['education'] = df['education'].replace('', '学历不限')

# Normalize experience
exp_map = {
    '': '经验不限', None: '经验不限', 'None': '经验不限',
    '在校/应届': '在校/应届', '应届生': '在校/应届',
    '1年以内': '1年以内', '1-3年': '1-3年', '3-5年': '3-5年',
    '5-10年': '5-10年', '10年以上': '10年以上',
    '经验不限': '经验不限',
}
df['experience'] = df['experience'].fillna('经验不限')
df['experience'] = df['experience'].replace('', '经验不限')
df['experience'] = df['experience'].replace('None', '经验不限')

# Normalize city names
df['city'] = df['city'].astype(str).str.strip()

# Clean job names
df['name'] = df['name'].astype(str).str.strip()
df['name'] = df['name'].str.replace(r'\([^)]*\d{4,}[^)]*\)', '', regex=True)  # Remove internal codes like (J13056)
df['name'] = df['name'].str.strip()

# Remove records with names too short after cleaning
name_too_short = df['name'].str.len() <= 1
n_short = name_too_short.sum()
if n_short > 0:
    df = df[~name_too_short]
    issues_log.append(f'Removed {n_short} records with name <= 1 char')

# ======================
# 6. REMOVE DUPLICATES
# ======================
before = len(df)
df = df.drop_duplicates(subset=['name', 'company', 'city'], keep='first')
dup_removed = before - len(df)
if dup_removed:
    issues_log.append(f'Removed {dup_removed} duplicate records')

# ======================
# 7. SANITY: city count per job (spam detection)
# Only flag TRULY suspicious patterns: exact same company posting identical job in 30+ cities
# Common job names like "销售" appearing in many cities is NORMAL (deliberately crawled with universal keywords)
# ======================
spam_combos = df.groupby(['name', 'company'])['city'].nunique()
spam_combos = spam_combos[spam_combos > 30]
if len(spam_combos) > 0:
    before = len(df)
    spam_set = set(spam_combos.index.tolist())
    spam_mask = df.apply(lambda r: (r['name'], r['company']) in spam_set, axis=1)
    df = df[~spam_mask]
    issues_log.append(f'Removed {before - len(df)} records: same company posting same job in >30 cities (likely spam agency)')

# ======================
# SUMMARY
# ======================
final = len(df)
print(f'\nCleaning complete: {initial} -> {final} records')
print(f'Removed: {initial - final} ({100*(initial-final)/initial:.1f}%)')
for issue in issues_log:
    print(f'  - {issue}')

# ======================
# WRITE BACK
# ======================

# 1. HDFS
print('\nWriting to HDFS...')
backup = HDFS_DIR + '_preclean_backup_' + datetime.now().strftime('%Y%m%d_%H%M%S')
if os.path.exists(HDFS_DIR):
    shutil.move(HDFS_DIR, backup)
    print(f'Backup: {backup}')

os.makedirs(HDFS_DIR, exist_ok=True)
city_stats = {}
for city, group in df.groupby('city'):
    if not city or pd.isna(city):
        city = 'unknown'
    safe = str(city).replace('/', '_').replace('\\', '_').replace(':', '_')
    d = os.path.join(HDFS_DIR, f'city={safe}')
    os.makedirs(d, exist_ok=True)
    group.to_csv(os.path.join(d, 'part-00000.csv'), index=False, encoding='utf-8-sig')
    city_stats[str(city)] = len(group)

with open(os.path.join(HDFS_DIR, '_SUCCESS'), 'w') as f:
    f.write('')

# 2. MySQL
print('Writing to MySQL...')
mysql_cols = [
    'name', 'region', 'company', 'scale', 'min_salary', 'max_salary', 'avg_salary',
    'education', 'experience', 'label', 'skill', 'welfare', 'city', 'type',
    'industry_category', 'industry_sub', 'data_source'
]
cur.execute('TRUNCATE TABLE employment')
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
        batch = []

if batch:
    cur.executemany(sql, batch)
    conn.commit()
    total += len(batch)

# Verify
cur.execute('SELECT COUNT(*), COUNT(DISTINCT city) FROM employment')
t, c = cur.fetchone()
cur.execute('SELECT AVG(avg_salary), STDDEV(avg_salary) FROM employment WHERE avg_salary IS NOT NULL')
avg_s, std_s = cur.fetchone()

print(f'\n{"="*60}')
print(f'  FINAL CLEAN DATA')
print(f'{"="*60}')
print(f'Records: {total} | Cities: {c}')
print(f'Salary: avg={avg_s:.0f}, std={std_s:.0f}')

# City distribution
cur.execute('SELECT city, COUNT(*) as cnt FROM employment GROUP BY city ORDER BY cnt DESC')
city_data = cur.fetchall()

tiers = {'>=100': [], '50-99': [], '20-49': [], '<20': []}
for city, cnt in city_data:
    if cnt >= 100: tiers['>=100'].append((city, cnt))
    elif cnt >= 50: tiers['50-99'].append((city, cnt))
    elif cnt >= 20: tiers['20-49'].append((city, cnt))
    else: tiers['<20'].append((city, cnt))

for label, items in tiers.items():
    if items:
        print(f'[{label}] {len(items)} cities')
        for c, n in items[:10]:
            print(f'  {c:<12} {n:>5}')
        if len(items) > 10:
            print(f'  ... and {len(items)-10} more')

conn.close()
print(f'\nHDFS: {sum(city_stats.values())} records in {len(city_stats)} cities')
print('Done!')
