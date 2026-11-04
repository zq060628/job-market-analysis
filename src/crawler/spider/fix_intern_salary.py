"""
Fix intern/part-time records: parse daily rates to monthly, mark as 实习
"""
import csv, re, pymysql, os, shutil, pandas as pd
from datetime import datetime

HDFS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../data/hdfs/recruitment')
WORK_DAYS = 22  # Monthly working days

def parse_daily_rate(text):
    """Parse '150-200元/天' to monthly salary"""
    if not text or not isinstance(text, str):
        return None, None, None
    text = str(text).strip()
    m = re.match(r'(\d+\.?\d*)\s*-\s*(\d+\.?\d*)\s*元?\s*/\s*[天日]', text)
    if m:
        lo = float(m.group(1)) * WORK_DAYS
        hi = float(m.group(2)) * WORK_DAYS
        return lo, hi, (lo + hi) / 2
    # Single value: "100元/天"
    m = re.match(r'(\d+\.?\d*)\s*元?\s*/\s*[天日]', text)
    if m:
        v = float(m.group(1)) * WORK_DAYS
        return v, v, v
    return None, None, None

# Test
tests = ['150-200元/天', '100-150元/天', '80-120元/天', '200-500元/天', '100元/天']
print('Parser test:')
for t in tests:
    lo, hi, avg = parse_daily_rate(t)
    print(f'  \"{t}\" -> min={lo}, max={hi}, avg={avg}')

# Load spider CSVs and build name+company -> salary map
print('\nBuilding daily rate lookup from spider CSVs...')
daily_map = {}  # (normalized name, company, city) -> (min, max, avg)
for fname in ['urgent_jobs_batch1.csv', 'medium_jobs_batch1.csv']:
    fpath = os.path.join(os.path.dirname(__file__), 'data', 'csv', fname)
    with open(fpath, 'r', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            sal_text = row.get('job_salary', '')
            if '天' in str(sal_text) and '元' in str(sal_text):
                lo, hi, avg = parse_daily_rate(sal_text)
                if avg and avg >= 500:  # Reasonable monthly salary
                    key = (row['job_name'].strip(), row['job_company'].strip(), row['city'].strip())
                    daily_map[key] = (lo, hi, avg)

print(f'Valid daily rate records: {len(daily_map)}')

# Now update MySQL
conn = pymysql.connect(host='127.0.0.1', user='root', password=os.environ.get('DB_PASSWORD', ''),
                       database='db_spark_job_b', charset='utf8mb4')
cur = conn.cursor()

# Find NULL salary records that might match
cur.execute('SELECT id, name, company, city, experience FROM employment WHERE avg_salary IS NULL')
null_records = cur.fetchall()

updated = 0
for rid, name, company, city, exp in null_records:
    key = (str(name).strip(), str(company).strip(), str(city).strip())
    if key in daily_map:
        lo, hi, avg = daily_map[key]
        # Mark as intern if not already
        new_exp = str(exp) if exp else ''
        if '实习' not in new_exp and '兼职' not in new_exp and '应届' not in new_exp:
            new_exp = '实习/兼职'
        cur.execute('''UPDATE employment SET min_salary=%s, max_salary=%s, avg_salary=%s, experience=%s
                      WHERE id=%s''', (lo, hi, avg, new_exp, rid))
        updated += 1

conn.commit()
print(f'Fixed: {updated} records')

# Also check: records with salary set to NULL but not in spider CSVs
# (these are from old HDFS data - no daily rates there)

# Now also mark all remaining NULL-salary records that are clearly interns via name/exp
cur.execute('''SELECT id, name, experience FROM employment WHERE avg_salary IS NULL''')
remaining = cur.fetchall()
extra_marked = 0
for rid, name, exp in remaining:
    name_str = str(name or '')
    exp_str = str(exp or '')
    is_intern = ('实习' in name_str or '兼职' in name_str or '实习' in exp_str or '应届' in exp_str)
    if is_intern and ('实习' not in exp_str or '兼职' not in exp_str):
        new_exp = exp_str if exp_str and exp_str != 'None' and exp_str != '' else '经验不限'
        if '实习' in name_str or '实习' in new_exp:
            new_exp = '实习'
        elif '兼职' in name_str:
            new_exp = '兼职'
        elif '应届' in name_str or '应届' in new_exp:
            new_exp = '在校/应届'
        else:
            new_exp = '实习/兼职'
        cur.execute('UPDATE employment SET experience=%s WHERE id=%s', (new_exp, rid))
        extra_marked += 1

conn.commit()
print(f'Extra experience marked: {extra_marked}')

# Verify
cur.execute('''SELECT COUNT(*), AVG(avg_salary) FROM employment
    WHERE (experience LIKE '%实习%' OR experience LIKE '%兼职%') AND avg_salary IS NOT NULL''')
r = cur.fetchone()
print(f'\nIntern records with salary now: {r[0]}, avg salary: {r[1]:.0f}' if r[0] else '\nNo intern salary records')

cur.execute('''SELECT experience, name, avg_salary FROM employment
    WHERE experience LIKE '%实习%' AND avg_salary IS NOT NULL LIMIT 10''')
print('Sample fixed interns:')
for r in cur.fetchall():
    print(f'  {r[0]:15s} | {r[1][:25]:25s} | {r[2]:.0f}')

cur.execute('SELECT COUNT(*) FROM employment WHERE avg_salary IS NULL')
print(f'\nStill NULL salary: {cur.fetchone()[0]}')

conn.close()

# Sync to HDFS
print('\nSyncing to HDFS...')
conn2 = pymysql.connect(host='127.0.0.1', user='root', password=os.environ.get('DB_PASSWORD', ''),
                       database='db_spark_job_b', charset='utf8mb4')
backup = HDFS_DIR + '_preintern_' + datetime.now().strftime('%Y%m%d_%H%M%S')
if os.path.exists(HDFS_DIR):
    shutil.move(HDFS_DIR, backup)
os.makedirs(HDFS_DIR, exist_ok=True)

df = pd.read_sql('SELECT * FROM employment', conn2)
for city, group in df.groupby('city'):
    cname = str(city) if not pd.isna(city) and str(city).strip() else 'unknown'
    safe = cname.replace(chr(47), chr(95)).replace(chr(92), chr(95)).replace(chr(58), chr(95))
    d = os.path.join(HDFS_DIR, 'city=' + safe)
    os.makedirs(d, exist_ok=True)
    group.to_csv(os.path.join(d, 'part-00000.csv'), index=False, encoding='utf-8-sig')

with open(os.path.join(HDFS_DIR, '_SUCCESS'), 'w') as f:
    f.write('')

conn2.close()
print('Done!')
