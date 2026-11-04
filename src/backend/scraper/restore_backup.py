"""
从CSV备份恢复原始数据到MySQL
"""
import pymysql, csv, os, glob

conn = pymysql.connect(host='127.0.0.1', user='root', password='', database='db_spark_job_b', charset='utf8mb4')
cur = conn.cursor()

# 清空
cur.execute('DELETE FROM employment')
conn.commit()
print('Cleared')

backup_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../data/hdfs/recruitment_backup')
files = glob.glob(os.path.join(backup_dir, 'city=*/part-00000.csv'))

total = 0
for f in sorted(files):
    city = os.path.basename(os.path.dirname(f)).replace('city=', '')
    with open(f, 'r', encoding='utf-8-sig') as fh:
        reader = csv.DictReader(fh)
        batch = []
        for row in reader:
            pt = row.get('post_time', '').strip()
            batch.append((
                row.get('name', '').strip(),
                row.get('region', '').strip(),
                row.get('company', '').strip(),
                row.get('scale', '').strip(),
                float(row.get('min_salary', 0) or 0),
                float(row.get('max_salary', 0) or 0),
                float(row.get('avg_salary', 0) or 0),
                row.get('education', '').strip() or '学历不限',
                row.get('experience', '').strip() or '经验不限',
                row.get('label', '').strip() or '',
                row.get('skill', '').strip() or '',
                row.get('welfare', '').strip() or '',
                city,
                row.get('type', '').strip() or row.get('name', '').strip(),
                row.get('industry_category', '').strip() or '其他',
                row.get('industry_sub', '').strip() or '',
                row.get('data_source', '').strip() or 'BOSS直聘',
                pt if pt else None,
                row.get('job_tags', '').strip() or '',
            ))
            if len(batch) >= 200:
                cur.executemany('''INSERT INTO employment
                    (name, region, company, scale, min_salary, max_salary, avg_salary,
                     education, experience, label, skill, welfare, city, type,
                     industry_category, industry_sub, data_source, post_time, job_tags)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''', batch)
                conn.commit()
                total += len(batch)
                batch = []
        if batch:
            cur.executemany('''INSERT INTO employment
                (name, region, company, scale, min_salary, max_salary, avg_salary,
                 education, experience, label, skill, welfare, city, type,
                 industry_category, industry_sub, data_source, post_time, job_tags)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''', batch)
            conn.commit()
            total += len(batch)

print(f'Restored: {total} rows')

cur.execute('SELECT COUNT(*), COUNT(DISTINCT city) FROM employment')
r = cur.fetchone()
print(f'DB: {r[0]} rows, {r[1]} cities')

cur.execute('SELECT data_source, COUNT(*) FROM employment GROUP BY data_source')
for r in cur.fetchall():
    print(f'  {r[0]}: {r[1]}')

conn.close()
