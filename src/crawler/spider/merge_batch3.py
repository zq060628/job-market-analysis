"""Merge batch3 into main dataset"""
import pymysql, pandas as pd, numpy as np, os, shutil, re, sys
from datetime import datetime
from collections import Counter

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(BASE, 'backend'))
from apps.industry.classifier import classify_industry

HDFS_DIR = os.path.join(BASE, 'data', 'hdfs', 'recruitment')

def parse_salary(text):
    if not text or pd.isna(text) or not isinstance(text, str):
        return None, None, None
    if isinstance(text, (int, float)):
        if pd.isna(text) or float(text) <= 0 or float(text) < 100:
            return None, None, None
        v = float(text); return v, v, v
    text = str(text).strip()
    if not text or text in ['面议', '薪资面议']: return None, None, None
    if '天' in text and '元' in text:
        m = re.match(r'(\d+\.?\d*)\s*-\s*(\d+\.?\d*)\s*元?\s*/\s*[天日]', text)
        if m: return float(m.group(1))*22, float(m.group(2))*22, (float(m.group(1))+float(m.group(2)))*11
        m = re.match(r'(\d+\.?\d*)\s*元?\s*/\s*[天日]', text)
        if m: v = float(m.group(1))*22; return v, v, v
        return None, None, None
    m = re.match(r'(\d+\.?\d*)\s*[kK]\s*-\s*(\d+\.?\d*)\s*[kK]', text)
    if m: return float(m.group(1))*1000, float(m.group(2))*1000, (float(m.group(1))+float(m.group(2)))*500
    m = re.match(r'(\d+\.?\d*)\s*-\s*(\d+\.?\d*)\s*[kK]', text)
    if m: return float(m.group(1))*1000, float(m.group(2))*1000, (float(m.group(1))+float(m.group(2)))*500
    m = re.match(r'(\d+\.?\d*)\s*-\s*(\d+\.?\d*)\s*万', text)
    if m: return float(m.group(1))*10000, float(m.group(2))*10000, (float(m.group(1))+float(m.group(2)))*5000
    m = re.match(r'(\d+\.?\d*)\s*-\s*(\d+\.?\d*)$', text)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        if lo < 100 and hi < 200: lo *= 1000; hi *= 1000
        return lo, hi, (lo+hi)/2
    m = re.match(r'(\d+\.?\d*)\s*[kK]', text)
    if m: v = float(m.group(1))*1000; return v, v, v
    m = re.match(r'(\d+)', text)
    if m:
        v = float(m.group(1))
        if v < 100: return None, None, None
        return v, v, v
    return None, None, None

# Load batch3
print('Loading batch3...')
b3 = pd.read_csv('batch3_cities.csv')
b3 = b3.rename(columns={
    'job_name':'name', 'job_place':'region', 'job_company':'company',
    'job_scale':'scale', 'job_salary':'salary_raw', 'job_education':'education',
    'job_experience':'experience', 'job_label':'label', 'job_skill':'skill',
    'job_welfare':'welfare',
})
print(f'Batch3: {len(b3)} records, {b3["city"].nunique()} cities')

# Parse salaries
mins, maxs, avgs = [], [], []
for _, row in b3.iterrows():
    lo, hi, avg = parse_salary(row.get('salary_raw'))
    mins.append(lo); maxs.append(hi); avgs.append(avg)
b3['min_salary'] = mins; b3['max_salary'] = maxs; b3['avg_salary'] = avgs
print(f'Salaries: {sum(1 for a in avgs if a is not None)}/{len(b3)}')

# Load existing
conn = pymysql.connect(host='127.0.0.1', user='root', password=os.environ.get('DB_PASSWORD', ''), database='db_spark_job_b', charset='utf8mb4')
existing = pd.read_sql('SELECT * FROM employment', conn)
print(f'Existing: {len(existing)} records, {existing["city"].nunique()} cities')

# Align
for c in existing.columns:
    if c not in b3.columns: b3[c] = ''
b3 = b3[existing.columns.tolist()]

# Clean
b3 = b3.dropna(subset=['name', 'city'])
b3 = b3[b3['name'].astype(str).str.len().between(2, 100)]
b3['city'] = b3['city'].astype(str).str.strip()
b3['education'] = b3['education'].fillna('学历不限').replace('', '学历不限')
b3['experience'] = b3['experience'].fillna('经验不限').replace('', '经验不限')
bad = (b3['avg_salary'].notna()) & (b3['avg_salary'] < 200) & (b3['avg_salary'] > 0)
b3.loc[bad, ['min_salary', 'max_salary', 'avg_salary']] = None

# Classify
print('Classifying...')
# Ensure string dtype for category columns
for col in ['industry_category', 'industry_sub']:
    b3[col] = b3[col].astype(object)
for idx, row in b3.iterrows():
    cat, sub = classify_industry(
        name=str(row.get('name','')), company=str(row.get('company','')),
        label=str(row.get('label','')), job_type=str(row.get('type','')),
        skill=str(row.get('skill','')))
    b3.at[idx, 'industry_category'] = cat
    b3.at[idx, 'industry_sub'] = sub

# Merge
combined = pd.concat([existing, b3], ignore_index=True)
before = len(combined)
combined = combined.drop_duplicates(subset=['name', 'company', 'city'], keep='first')
print(f'Merged: {before} -> {len(combined)} (dedup {before-len(combined)})')

for col in ['min_salary', 'max_salary', 'avg_salary']:
    combined[col] = pd.to_numeric(combined[col], errors='coerce')

# MySQL
cur = conn.cursor()
cur.execute('TRUNCATE TABLE employment')
mysql_cols = ['name', 'region', 'company', 'scale', 'min_salary', 'max_salary', 'avg_salary',
    'education', 'experience', 'label', 'skill', 'welfare', 'city', 'type',
    'industry_category', 'industry_sub', 'data_source']
placeholders = ', '.join(['%s'] * len(mysql_cols))
sql = f'INSERT INTO employment ({chr(44).join(mysql_cols)}) VALUES ({placeholders})'
batch = []; total = 0
for _, row in combined.iterrows():
    vals = []
    for c in mysql_cols:
        v = row.get(c)
        if pd.isna(v): vals.append(None)
        elif isinstance(v, (np.integer,)): vals.append(int(v))
        elif isinstance(v, (np.floating,)): vals.append(float(v))
        else: vals.append(v)
    batch.append(tuple(vals))
    if len(batch) >= 500:
        cur.executemany(sql, batch); conn.commit(); total += len(batch); batch = []
        print(f'  MySQL: {total}/{len(combined)}')
if batch:
    cur.executemany(sql, batch); conn.commit(); total += len(batch)

# HDFS
backup = HDFS_DIR + '_batch3_' + datetime.now().strftime('%Y%m%d_%H%M%S')
if os.path.exists(HDFS_DIR): shutil.move(HDFS_DIR, backup)
os.makedirs(HDFS_DIR, exist_ok=True)
for city, group in combined.groupby('city'):
    cname = str(city) if not pd.isna(city) and str(city).strip() else 'unknown'
    safe = cname.replace('/', '_').replace('\\', '_').replace(':', '_')
    d = os.path.join(HDFS_DIR, f'city={safe}')
    os.makedirs(d, exist_ok=True)
    group.to_csv(os.path.join(d, 'part-00000.csv'), index=False, encoding='utf-8-sig')
with open(os.path.join(HDFS_DIR, '_SUCCESS'), 'w') as f: f.write('')

# Stats
cur.execute('SELECT COUNT(*), COUNT(DISTINCT city), AVG(avg_salary) FROM employment')
t, c, a = cur.fetchone()
print(f'\nFINAL: {t} records | {c} cities | avg salary {a:.0f}')
cur.execute('SELECT industry_category, COUNT(*) FROM employment GROUP BY industry_category ORDER BY COUNT(*) DESC')
print('Industries:')
for r in cur.fetchall(): print(f'  {r[0]}: {r[1]}')

conn.close()
print('Done!')
