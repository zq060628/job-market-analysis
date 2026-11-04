"""
Full rebuild: re-parse salaries with fixed parser, re-clean, re-sync
"""
import re, pymysql, pandas as pd, numpy as np, os, shutil
from datetime import datetime
from collections import Counter

HDFS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../data/hdfs/recruitment')

def parse_salary(text):
    """Fixed salary parser v2 - handles both text and already-numeric"""
    # Already numeric
    if isinstance(text, (int, float, np.integer, np.floating)):
        if pd.isna(text) or text <= 0:
            return None, None, None
        v = float(text)
        if v < 100:  # clearly wrong
            return None, None, None
        return v, v, v

    if not text or not isinstance(text, str):
        return None, None, None
    text = str(text).strip()
    if not text or text in ['面议', '薪资面议', '']:
        return None, None, None
    if '天' in text and ('元' in text or '日' in text):
        return None, None, None

    # XK-YK (both have K)
    m = re.match(r'(\d+\.?\d*)\s*[kK]\s*-\s*(\d+\.?\d*)\s*[kK]', text)
    if m:
        lo = float(m.group(1)) * 1000
        hi = float(m.group(2)) * 1000
        return lo, hi, (lo + hi) / 2

    # X-Y K (trailing K, e.g. 9-13K)
    m = re.match(r'(\d+\.?\d*)\s*-\s*(\d+\.?\d*)\s*[kK]', text)
    if m:
        lo = float(m.group(1)) * 1000
        hi = float(m.group(2)) * 1000
        return lo, hi, (lo + hi) / 2

    # X-Y万
    m = re.match(r'(\d+\.?\d*)\s*-\s*(\d+\.?\d*)\s*万', text)
    if m:
        lo = float(m.group(1)) * 10000
        hi = float(m.group(2)) * 10000
        return lo, hi, (lo + hi) / 2

    # X万-Y万
    m = re.match(r'(\d+\.?\d*)\s*万\s*-\s*(\d+\.?\d*)\s*万', text)
    if m:
        lo = float(m.group(1)) * 10000
        hi = float(m.group(2)) * 10000
        return lo, hi, (lo + hi) / 2

    # Plain X-Y
    m = re.match(r'(\d+\.?\d*)\s*-\s*(\d+\.?\d*)$', text)
    if m:
        lo = float(m.group(1))
        hi = float(m.group(2))
        if lo < 100 and hi < 200:
            lo *= 1000
            hi *= 1000
        return lo, hi, (lo + hi) / 2

    # Single value with K
    m = re.match(r'(\d+\.?\d*)\s*[kK]', text)
    if m:
        v = float(m.group(1)) * 1000
        return v, v, v

    # Single value with 万
    m = re.match(r'(\d+\.?\d*)\s*万', text)
    if m:
        v = float(m.group(1)) * 10000
        return v, v, v

    # Plain number
    m = re.match(r'(\d+)', text)
    if m:
        v = float(m.group(1))
        if v < 100:
            return None, None, None
        return v, v, v

    return None, None, None

# =============================================
# STEP 1: Load original source CSV files (raw salary text)
# =============================================
print('='*60)
print('STEP 1: Load original source data')
print('='*60)

# Load ORIGINAL pre-merge HDFS (2,961 records with proper numeric salary)
# The current HDFS was corrupted by the broken salary parser
ORIGINAL_BACKUP = HDFS_DIR + '_backup_20260710_012205'
if os.path.exists(ORIGINAL_BACKUP):
    old_dfs = []
    for d in os.listdir(ORIGINAL_BACKUP):
        p = os.path.join(ORIGINAL_BACKUP, d)
        if os.path.isdir(p) and d.startswith('city='):
            for f in os.listdir(p):
                if f.endswith('.csv'):
                    old_dfs.append(pd.read_csv(os.path.join(p, f)))
    old = pd.concat(old_dfs, ignore_index=True) if old_dfs else pd.DataFrame()
    print(f'Original HDFS data: {len(old)} records')
else:
    old = pd.DataFrame()
    print('WARNING: No original HDFS backup found!')

# Load new spider data (has raw salary text in 'avg_salary' column)
urgent = pd.read_csv('urgent_jobs_batch1.csv')
medium = pd.read_csv('medium_jobs_batch1.csv')
new_raw = pd.concat([urgent, medium], ignore_index=True)
print(f'New spider data: {len(new_raw)} records')

# Map columns for new data
col_map = {
    'job_name': 'name', 'job_place': 'region', 'job_company': 'company',
    'job_scale': 'scale', 'job_education': 'education',
    'job_experience': 'experience', 'job_label': 'label',
    'job_skill': 'skill', 'job_welfare': 'welfare',
    'job_salary': 'avg_salary_raw',  # keep raw salary text separate
}
new_raw = new_raw.rename(columns=col_map)

# Add missing columns
for c in old.columns:
    if c not in new_raw.columns:
        new_raw[c] = ''

# Re-parse salary from raw text in new spider data
print('\nRe-parsing salaries with FIXED parser...')
raw_sal_texts = new_raw['avg_salary_raw']  # Original text like '9-13K'
mins, maxs, avgs = [], [], []
parsed_count = 0
for raw_text in raw_sal_texts:
    lo, hi, avg = parse_salary(raw_text)
    mins.append(lo)
    maxs.append(hi)
    avgs.append(avg)
    if avg is not None:
        parsed_count += 1

new_raw['min_salary'] = mins
new_raw['max_salary'] = maxs
new_raw['avg_salary'] = avgs
new_raw = new_raw.drop(columns=['avg_salary_raw'])
print(f'Parsed: {parsed_count}/{len(new_raw)} with valid salary')

# Old data should already have proper numeric salaries
# Ensure they're numeric
for col in ['min_salary', 'max_salary', 'avg_salary']:
    if col in old.columns:
        old[col] = pd.to_numeric(old[col], errors='coerce')
print(f'Old data salaries validated')

# Align columns
new_raw = new_raw[old.columns.tolist()]

# =============================================
# STEP 2: Clean
# =============================================
print('\n' + '='*60)
print('STEP 2: Cleaning')
print('='*60)

df = pd.concat([old, new_raw], ignore_index=True)
before = len(df)
print(f'Combined: {before} records')

# Drop empties
df = df[df['name'].notna() & (df['name'].astype(str).str.strip() != '')]
df = df[df['company'].notna() & (df['company'].astype(str).str.strip() != '')]
df = df[df['city'].notna() & (df['city'].astype(str).str.strip() != '')]

# Clean names
df['name'] = df['name'].astype(str).str.strip()
df['name'] = df['name'].str.replace(r'\([^)]*\d{4,}[^)]*\)', '', regex=True).str.strip()

# Normalize education
df['education'] = df['education'].fillna('学历不限').replace('', '学历不限').replace('None', '学历不限')

# Normalize experience
df['experience'] = df['experience'].fillna('经验不限')
df['experience'] = df['experience'].replace('', '经验不限')
# For old data, the experience field might be numeric or different format
df['experience'] = df['experience'].astype(str).replace('None', '经验不限').replace('nan', '经验不限')

# Clean city
df['city'] = df['city'].astype(str).str.strip()

# Remove records with salary < 200 (unparseable daily rates)
bad_sal = (df['avg_salary'].notna()) & (df['avg_salary'] < 200) & (df['avg_salary'] > 0)
n_bad = bad_sal.sum()
if n_bad > 0:
    df.loc[bad_sal, ['min_salary', 'max_salary', 'avg_salary']] = None

# Remove records with salary 200-500 (suspicious)
susp = (df['avg_salary'].notna()) & (df['avg_salary'] >= 200) & (df['avg_salary'] < 500)
n_susp = susp.sum()
if n_susp > 0:
    df.loc[susp, ['min_salary', 'max_salary', 'avg_salary']] = None

# Drop very short names
df = df[df['name'].str.len() > 1]

# Dedup
df = df.drop_duplicates(subset=['name', 'company', 'city'], keep='first')

# Ensure all salary columns are numeric
for col in ['min_salary', 'max_salary', 'avg_salary']:
    df[col] = pd.to_numeric(df[col], errors='coerce')

final = len(df)
print(f'Final: {final} records (removed {before-final})')

# Salary stats
valid_sal = df['avg_salary'].dropna()
print(f'\nSalary stats (fixed parser):')
print(f'  Valid: {len(valid_sal)}/{final}')
print(f'  Mean: {valid_sal.mean():.0f}')
print(f'  Median: {valid_sal.median():.0f}')
for p in [10, 25, 75, 90]:
    print(f'  P{p}: {valid_sal.quantile(p/100):.0f}')

# =============================================
# STEP 3: Write
# =============================================
print('\n' + '='*60)
print('STEP 3: Write to HDFS + MySQL')
print('='*60)

# Backup HDFS
backup = HDFS_DIR + '_oldparser_backup_' + datetime.now().strftime('%Y%m%d_%H%M%S')
if os.path.exists(HDFS_DIR):
    shutil.move(HDFS_DIR, backup)

# Write HDFS
os.makedirs(HDFS_DIR, exist_ok=True)
city_stats = {}
for city, group in df.groupby('city'):
    cname = str(city) if not pd.isna(city) and str(city).strip() else 'unknown'
    safe = cname.replace('/', '_').replace('\\', '_').replace(':', '_')
    d = os.path.join(HDFS_DIR, f'city={safe}')
    os.makedirs(d, exist_ok=True)
    group.to_csv(os.path.join(d, 'part-00000.csv'), index=False, encoding='utf-8-sig')
    city_stats[cname] = len(group)

with open(os.path.join(HDFS_DIR, '_SUCCESS'), 'w') as f:
    f.write('')

# Write MySQL
conn = pymysql.connect(host='127.0.0.1', user='root', password=os.environ.get('DB_PASSWORD', ''),
                       database='db_spark_job_b', charset='utf8mb4')
cur = conn.cursor()
cur.execute('TRUNCATE TABLE employment')

mysql_cols = [
    'name', 'region', 'company', 'scale', 'min_salary', 'max_salary', 'avg_salary',
    'education', 'experience', 'label', 'skill', 'welfare', 'city', 'type',
    'industry_category', 'industry_sub', 'data_source'
]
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
        print(f'  MySQL: {total}/{final}')
        batch = []

if batch:
    cur.executemany(sql, batch)
    conn.commit()
    total += len(batch)

cur.execute('SELECT COUNT(*), AVG(avg_salary), MIN(avg_salary), MAX(avg_salary) FROM employment WHERE avg_salary IS NOT NULL')
t, a, lo, hi = cur.fetchone()
cur.execute('SELECT COUNT(DISTINCT city) FROM employment')
nc = cur.fetchone()[0]
conn.close()

print(f'\n{"="*60}')
print(f'  FINAL RESULT')
print(f'{"="*60}')
print(f'HDFS: {sum(city_stats.values())} records, {len(city_stats)} cities')
print(f'MySQL: {t} records, {nc} cities')
print(f'Salary: avg={a:.0f}, min={lo:.0f}, max={hi:.0f}')

# City tier stats
tiers = {'>=100': [], '50-99': [], '20-49': [], '<20': []}
for c, n in sorted(city_stats.items(), key=lambda x: x[1], reverse=True):
    if n >= 100: tiers['>=100'].append((c, n))
    elif n >= 50: tiers['50-99'].append((c, n))
    elif n >= 20: tiers['20-49'].append((c, n))
    else: tiers['<20'].append((c, n))
for label, items in tiers.items():
    print(f'[{label}] {len(items)} cities')

print('Done!')
