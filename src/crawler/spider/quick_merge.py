"""
Quick merge: combine old HDFS + new urgent + new medium -> HDFS
"""
import pandas as pd
import os, shutil
from datetime import datetime
from collections import Counter

HDFS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../data/hdfs/recruitment')

# Load old
print('Loading HDFS...')
old_dfs = []
for item in os.listdir(HDFS_DIR):
    p = os.path.join(HDFS_DIR, item)
    if os.path.isdir(p) and item.startswith('city='):
        for f in os.listdir(p):
            if f.endswith('.csv'):
                old_dfs.append(pd.read_csv(os.path.join(p, f)))
old = pd.concat(old_dfs, ignore_index=True) if old_dfs else pd.DataFrame()
print(f'Old: {len(old)} records')

# Load new
urgent = pd.read_csv('urgent_jobs_batch1.csv')
medium = pd.read_csv('medium_jobs_batch1.csv')
new = pd.concat([urgent, medium], ignore_index=True)
print(f'New: {len(new)} records')

# Map columns
col_map = {
    'job_name': 'name', 'job_place': 'region', 'job_company': 'company',
    'job_scale': 'scale', 'job_salary': 'avg_salary',
    'job_education': 'education', 'job_experience': 'experience',
    'job_label': 'label', 'job_skill': 'skill', 'job_welfare': 'welfare',
}
new = new.rename(columns=col_map)
for c in old.columns:
    if c not in new.columns:
        new[c] = ''
new = new[old.columns.tolist()]

# Clean new
before = len(new)
new = new.dropna(subset=['name', 'city'])
new = new[new['name'].astype(str).str.len().between(2, 100)]
new['city'] = new['city'].astype(str).str.strip()
new = new[~new['name'].astype(str).str.contains('test|TEST', na=False)]
new = new.drop_duplicates(subset=['name', 'company', 'city'], keep='first')
print(f'New cleaned: {before} -> {len(new)}')

# Merge
combined = pd.concat([old, new], ignore_index=True)
before = len(combined)
combined = combined.drop_duplicates(subset=['name', 'company', 'city'], keep='first')
print(f'Merged: {before} -> {len(combined)} (dedup {before - len(combined)})')

# Backup
backup = HDFS_DIR + '_backup_' + datetime.now().strftime('%Y%m%d_%H%M%S')
shutil.move(HDFS_DIR, backup)
print(f'Backup: {backup}')

# Write
os.makedirs(HDFS_DIR, exist_ok=True)
city_stats = {}
for city, group in combined.groupby('city'):
    cname = str(city) if not pd.isna(city) and str(city).strip() else 'unknown'
    safe = cname.replace('/', '_').replace('\\', '_').replace(':', '_')
    d = os.path.join(HDFS_DIR, f'city={safe}')
    os.makedirs(d, exist_ok=True)
    group.to_csv(os.path.join(d, 'part-00000.csv'), index=False, encoding='utf-8-sig')
    city_stats[cname] = len(group)

with open(os.path.join(HDFS_DIR, '_SUCCESS'), 'w') as f:
    f.write('')

total = sum(city_stats.values())
print(f'\nHDFS: {total} records, {len(city_stats)} cities')

# Report
print(f'\n{"="*60}')
print(f'  FINAL CITY DISTRIBUTION')
print(f'  {total} records | {len(city_stats)} cities')
print(f'{"="*60}')

tiers = {'>=100': [], '50-99': [], '20-49': [], '<20': []}
for city, cnt in sorted(city_stats.items(), key=lambda x: x[1], reverse=True):
    if cnt >= 100:
        tiers['>=100'].append((city, cnt))
    elif cnt >= 50:
        tiers['50-99'].append((city, cnt))
    elif cnt >= 20:
        tiers['20-49'].append((city, cnt))
    else:
        tiers['<20'].append((city, cnt))

for label, items in tiers.items():
    if items:
        print(f'\n[{label}] {len(items)} cities:')
        for c, n in items[:40]:
            bar = '#' * (n // 20)
            print(f'  {c:<12} {n:>5} {bar}')
        if len(items) > 40:
            print(f'  ... and {len(items)-40} more')

print(f'\nDone!')
