"""
Apply industry classifier to all records with empty industry_category
"""
import sys, os, pymysql, pandas as pd, numpy as np, shutil
from datetime import datetime
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'backend'))
from apps.industry.classifier import classify_industry

HDFS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../data/hdfs/recruitment')

conn = pymysql.connect(host='127.0.0.1', user='root', password=os.environ.get('DB_PASSWORD', ''),
                       database='db_spark_job_b', charset='utf8mb4')

# Load all records
print('Loading from MySQL...')
df = pd.read_sql('SELECT * FROM employment', conn)
print(f'Total: {len(df)}')

# Find records needing classification
empty_mask = df['industry_category'].isna() | (df['industry_category'].astype(str).str.strip() == '')
n_empty = empty_mask.sum()
print(f'Need classification: {n_empty}')

if n_empty == 0:
    cur = conn.cursor()
    cur.execute('SELECT industry_category, COUNT(*) FROM employment GROUP BY industry_category ORDER BY COUNT(*) DESC')
    print('All classified! Distribution:')
    for r in cur.fetchall():
        print(f'  {r[0]}: {r[1]}')
    conn.close()
    exit()

# Process records needing classification
records = df[empty_mask]
total = len(records)
print(f'Classifying {total} records...')

stats = Counter()
classified_count = 0

cur = conn.cursor()
for i, (idx, row) in enumerate(records.iterrows()):
    cat, sub = classify_industry(
        name=str(row.get('name', '') or ''),
        company=str(row.get('company', '') or ''),
        label=str(row.get('label', '') or ''),
        job_type=str(row.get('type', '') or ''),
        skill=str(row.get('skill', '') or ''),
    )
    cur.execute('UPDATE employment SET industry_category = %s, industry_sub = %s WHERE id = %s',
               (cat, sub, int(row['id'])))
    stats[cat] += 1
    if cat != '其他':
        classified_count += 1

    if (i + 1) % 3000 == 0:
        conn.commit()
        pct = 100 * (i+1) / total
        print(f'  {i+1}/{total} ({pct:.0f}%) - {classified_count} classified so far')

conn.commit()
coverage = classified_count / total * 100 if total > 0 else 0
print(f'\nDone! {classified_count}/{total} classified ({coverage:.1f}%)')
print(f'Other: {stats.get("其他", 0)}')

print('\nDistribution of newly classified:')
for cat, cnt in stats.most_common():
    print(f'  {cat}: {cnt} ({100*cnt/total:.1f}%)')

# Verify
cur.execute('''SELECT industry_category, COUNT(*) FROM employment
    GROUP BY industry_category ORDER BY COUNT(*) DESC''')
print('\nFull distribution:')
for r in cur.fetchall():
    print(f'  {r[0]}: {r[1]}')

# Sync to HDFS
print('\nSyncing to HDFS...')
backup = HDFS_DIR + '_preclassify_' + datetime.now().strftime('%Y%m%d_%H%M%S')
if os.path.exists(HDFS_DIR):
    shutil.move(HDFS_DIR, backup)
    print(f'Backup: {backup}')
os.makedirs(HDFS_DIR, exist_ok=True)

df_all = pd.read_sql('SELECT * FROM employment', conn)
for city, group in df_all.groupby('city'):
    cname = str(city) if not pd.isna(city) and str(city).strip() else 'unknown'
    safe = cname.replace('/', '_').replace('\\', '_').replace(':', '_')
    d = os.path.join(HDFS_DIR, f'city={safe}')
    os.makedirs(d, exist_ok=True)
    group.to_csv(os.path.join(d, 'part-00000.csv'), index=False, encoding='utf-8-sig')

with open(os.path.join(HDFS_DIR, '_SUCCESS'), 'w') as f:
    f.write('')

conn.close()
print('Done!')
