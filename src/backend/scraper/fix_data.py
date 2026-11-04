"""
数据修复：精确过滤 + 去重
"""
import pymysql

conn = pymysql.connect(host='127.0.0.1', user='root', password='', database='db_spark_job_b', charset='utf8mb4')
cur = conn.cursor()

print("=" * 60)
print("  数据修复: 精确过滤 + 去重")
print("=" * 60)

# ==================== 1. 精确删除真正的问题岗位 ====================
# 这些是真正的兼职/实习/临时工
true_exclude = [
    ('实习', "name LIKE '%实习%'"),
    ('intern', "name LIKE '%intern%' OR name LIKE '%Intern%'"),
    ('兼职', "name LIKE '%兼职%'"),
    ('临时工', "name LIKE '%临时工%'"),
    ('钟点工', "name LIKE '%钟点工%'"),
    ('志愿者', "name LIKE '%志愿者%'"),
    ('义工', "name LIKE '%义工%'"),
    ('勤工俭学', "name LIKE '%勤工俭学%'"),
]

total_deleted = 0
for label, condition in true_exclude:
    cur.execute(f"SELECT COUNT(*) FROM employment WHERE is_active=1 AND ({condition})")
    cnt = cur.fetchone()[0]
    if cnt > 0:
        # 先看样本
        cur.execute(f"SELECT id, name FROM employment WHERE is_active=1 AND ({condition}) LIMIT 5")
        samples = cur.fetchall()
        print(f"\n[{label}] {cnt} 条待删除")
        for s in samples:
            print(f"  #{s[0]} {s[1][:50]}")

        cur.execute(f"DELETE FROM employment WHERE is_active=1 AND ({condition})")
        conn.commit()
        total_deleted += cnt
        print(f"  已删除 {cnt} 条")

# '短期' 更精确匹配: 短期工/短期项目/短期合同
cur.execute("SELECT COUNT(*) FROM employment WHERE is_active=1 AND name LIKE '%短期%'")
short_cnt = cur.fetchone()[0]
if short_cnt > 0:
    cur.execute("SELECT id, name, company FROM employment WHERE is_active=1 AND name LIKE '%短期%' LIMIT 10")
    print(f"\n[短期] {short_cnt} 条待审查:")
    for r in cur.fetchall():
        print(f"  #{r[0]} {r[1][:50]} | {r[2][:15]}")

    # 只删除明确是短期工作/项目的
    cur.execute("""DELETE FROM employment WHERE is_active=1 AND (
        name LIKE '%短期工%' OR name LIKE '%短期项目%' OR
        name LIKE '%短期合同%' OR name LIKE '%短期实习%' OR
        name LIKE '%短期兼%' OR name LIKE '%短期的%'
    )""")
    conn.commit()
    deleted_short = cur.rowcount
    if deleted_short > 0:
        print(f"  已删除 {deleted_short} 条 (保留非工作性质的'短期')")
        total_deleted += deleted_short

# '小时工' — 排除"X小时工作制"这种误匹配
cur.execute("SELECT COUNT(*) FROM employment WHERE is_active=1 AND name LIKE '%小时工%'")
hourly_cnt = cur.fetchone()[0]
if hourly_cnt > 0:
    cur.execute("SELECT id, name FROM employment WHERE is_active=1 AND name LIKE '%小时工%' LIMIT 10")
    print(f"\n[小时工] {hourly_cnt} 条待审查:")
    for r in cur.fetchall():
        print(f"  #{r[0]} {r[1][:60]}")

    # 只删除真正的"小时工"，不删"X小时工作制"等
    cur.execute("""DELETE FROM employment WHERE is_active=1 AND
        name LIKE '%小时工%' AND
        name NOT LIKE '%小时工作%' AND
        name NOT LIKE '%小时工时%'
    """)
    conn.commit()
    deleted_hourly = cur.rowcount
    if deleted_hourly > 0:
        print(f"  已删除 {deleted_hourly} 条 (保留'X小时工作制'等非小时工)")
        total_deleted += deleted_hourly

# '暑假'和'寒假' — 大多数是"寒暑假工资"等福利描述，不删
cur.execute("SELECT COUNT(*) FROM employment WHERE is_active=1 AND name LIKE '%暑假%'")
print(f"\n[暑假] {cur.fetchone()[0]} 条 (福利描述，保留)")
cur.execute("SELECT COUNT(*) FROM employment WHERE is_active=1 AND name LIKE '%寒假%'")
print(f"[寒假] {cur.fetchone()[0]} 条 (福利描述，保留)")

print(f"\n总计删除: {total_deleted} 条")

# ==================== 2. 去重 ====================
print(f"\n[去重] 查找重复(name, company, city)...")
cur.execute("""
    SELECT MIN(id) as keep_id, name, company, city, COUNT(*) as cnt
    FROM employment WHERE is_active=1
    GROUP BY name, company, city
    HAVING cnt > 1
""")
dups = cur.fetchall()
print(f"  重复组: {len(dups)} 组")

dup_deleted = 0
for dup in dups:
    keep_id, name, company, city, cnt = dup
    cur.execute("""DELETE FROM employment WHERE is_active=1
        AND name=%s AND company=%s AND city=%s AND id != %s""",
        (name, company, city, keep_id))
    dup_deleted += cur.rowcount

conn.commit()
print(f"  去重删除: {dup_deleted} 条 (每组保留1条)")

# ==================== 3. 验证 ====================
print(f"\n[验证]")
cur.execute("SELECT COUNT(*) FROM employment WHERE is_active=1")
final_count = cur.fetchone()[0]
print(f"  最终岗位数: {final_count:,}")

# 再次检查排除关键词
exclude_kw = ['实习', '实习生', 'intern', 'Intern', '兼职', '临时工', '钟点工', '志愿者', '义工']
for kw in exclude_kw:
    cur.execute(f"SELECT COUNT(*) FROM employment WHERE is_active=1 AND name LIKE '%{kw}%'")
    cnt = cur.fetchone()[0]
    if cnt > 0:
        print(f"  [剩余] '{kw}': {cnt} 条")

# 再次检查重复
cur.execute("SELECT COUNT(*) FROM (SELECT name,company,city,COUNT(*) c FROM employment WHERE is_active=1 GROUP BY name,company,city HAVING c>1) t")
dup_after = cur.fetchone()[0]
print(f"  剩余重复组: {dup_after}")

# 岗位类型
cur.execute("SELECT COUNT(DISTINCT type) FROM employment WHERE is_active=1")
print(f"  岗位类型数: {cur.fetchone()[0]}")

print(f"\n修复完成!")
conn.close()
