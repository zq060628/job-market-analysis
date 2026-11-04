"""
全国岗位数据全面合规审查
"""
import pymysql
from collections import defaultdict

conn = pymysql.connect(host='127.0.0.1', user='root', password='', database='db_spark_job_b', charset='utf8mb4')
cur = conn.cursor()

# Province mapping
city_to_province = {
    '北京': '北京', '上海': '上海', '天津': '天津', '重庆': '重庆',
    '石家庄': '河北', '唐山': '河北', '保定': '河北', '廊坊': '河北', '邯郸': '河北', '沧州': '河北', '秦皇岛': '河北', '张家口': '河北',
    '太原': '山西', '大同': '山西', '临汾': '山西', '运城': '山西',
    '呼和浩特': '内蒙古', '包头': '内蒙古', '赤峰': '内蒙古', '鄂尔多斯': '内蒙古',
    '沈阳': '辽宁', '大连': '辽宁', '鞍山': '辽宁', '锦州': '辽宁', '营口': '辽宁',
    '长春': '吉林', '吉林': '吉林', '四平': '吉林', '延边': '吉林',
    '哈尔滨': '黑龙江', '齐齐哈尔': '黑龙江', '牡丹江': '黑龙江', '大庆': '黑龙江',
    '南京': '江苏', '苏州': '江苏', '无锡': '江苏', '常州': '江苏', '南通': '江苏', '徐州': '江苏', '扬州': '江苏', '镇江': '江苏', '泰州': '江苏', '盐城': '江苏', '淮安': '江苏', '连云港': '江苏',
    '杭州': '浙江', '宁波': '浙江', '温州': '浙江', '嘉兴': '浙江', '绍兴': '浙江', '湖州': '浙江', '金华': '浙江', '台州': '浙江', '衢州': '浙江', '丽水': '浙江',
    '合肥': '安徽', '芜湖': '安徽', '马鞍山': '安徽', '安庆': '安徽', '阜阳': '安徽', '滁州': '安徽',
    '福州': '福建', '厦门': '福建', '泉州': '福建', '漳州': '福建', '莆田': '福建', '龙岩': '福建',
    '南昌': '江西', '九江': '江西', '赣州': '江西', '宜春': '江西',
    '济南': '山东', '青岛': '山东', '潍坊': '山东', '济宁': '山东', '临沂': '山东', '威海': '山东', '淄博': '山东', '日照': '山东', '泰安': '山东', '聊城': '山东', '菏泽': '山东', '烟台': '山东',
    '郑州': '河南', '洛阳': '河南', '南阳': '河南', '开封': '河南', '新乡': '河南', '许昌': '河南', '商丘': '河南',
    '武汉': '湖北', '宜昌': '湖北', '襄阳': '湖北', '荆州': '湖北', '十堰': '湖北', '黄冈': '湖北',
    '长沙': '湖南', '株洲': '湖南', '岳阳': '湖南', '常德': '湖南', '衡阳': '湖南', '湘潭': '湖南',
    '广州': '广东', '深圳': '广东', '东莞': '广东', '佛山': '广东', '惠州': '广东', '珠海': '广东', '中山': '广东', '汕头': '广东', '江门': '广东', '湛江': '广东', '肇庆': '广东', '茂名': '广东', '清远': '广东',
    '南宁': '广西', '桂林': '广西', '柳州': '广西', '北海': '广西',
    '海口': '海南', '三亚': '海南',
    '成都': '四川', '绵阳': '四川', '德阳': '四川', '宜宾': '四川', '南充': '四川', '泸州': '四川',
    '贵阳': '贵州', '遵义': '贵州', '毕节': '贵州',
    '昆明': '云南', '曲靖': '云南', '大理': '云南', '丽江': '云南',
    '拉萨': '西藏', '日喀则': '西藏', '林芝': '西藏',
    '西安': '陕西', '咸阳': '陕西', '宝鸡': '陕西', '榆林': '陕西',
    '兰州': '甘肃', '天水': '甘肃', '酒泉': '甘肃',
    '西宁': '青海', '海东': '青海',
    '银川': '宁夏', '石嘴山': '宁夏', '吴忠': '宁夏',
    '乌鲁木齐': '新疆', '克拉玛依': '新疆', '昌吉': '新疆', '伊犁': '新疆',
}

all_31 = ['北京','上海','天津','重庆','河北','山西','内蒙古','辽宁','吉林','黑龙江','江苏','浙江','安徽','福建','江西','山东','河南','湖北','湖南','广东','广西','海南','四川','贵州','云南','西藏','陕西','甘肃','青海','宁夏','新疆']

sep = "=" * 70

print(sep)
print("  全国岗位数据合规审查报告")
print(sep)

# ===================== 1. 基础完整性 =====================
print("\n[1] 基础完整性检查")

cur.execute("SELECT COUNT(*) FROM employment WHERE is_active=1")
total = cur.fetchone()[0]
print(f"  总活跃岗位: {total:,}")

cur.execute("SELECT COUNT(DISTINCT city) FROM employment WHERE is_active=1")
print(f"  城市数: {cur.fetchone()[0]}")

cur.execute("SELECT COUNT(DISTINCT company) FROM employment WHERE is_active=1")
print(f"  企业数: {cur.fetchone()[0]:,}")

# NULL检查
checks = {
    'min_salary': 0, 'max_salary': 0, 'avg_salary': 0, 'name': 0,
    'company': 0, 'city': 0, 'education': 0, 'experience': 0, 'industry_category': 0,
}
issues_found = 0
for field in checks:
    cur.execute(f"SELECT COUNT(*) FROM employment WHERE is_active=1 AND ({field} IS NULL OR {field} = '')")
    cnt = cur.fetchone()[0]
    checks[field] = cnt
    if cnt > 0:
        print(f"  [ISSUE] {field}: {cnt} NULL/empty")
        issues_found += 1

if issues_found == 0:
    print("  [PASS] 所有必填字段完整")
else:
    print(f"  [WARN] {issues_found} 个字段存在问题")

# 排除关键词
# 排除关键词 — 精确LIKE匹配
# "小时工" 不应匹配 "X小时工作制"
# 使用多个条件组合实现精确匹配
exclude_checks = [
    ('实习', "name LIKE '%实习%'"),
    ('intern', "name LIKE '%intern%' OR name LIKE '%Intern%'"),
    ('兼职', "name LIKE '%兼职%'"),
    ('临时工', "name LIKE '%临时工%'"),
    ('钟点工', "name LIKE '%钟点工%'"),
    ('志愿者', "name LIKE '%志愿者%'"),
    ('义工', "name LIKE '%义工%'"),
    ('勤工俭学', "name LIKE '%勤工俭学%'"),
    # 短期只在特定上下文中
    ('短期项目', "name LIKE '%短期项目%'"),
    ('短期工', "name LIKE '%短期工%' AND name NOT LIKE '%短期工资%'"),
    # 小时工排除"X小时工作制"
    ('小时工', "name LIKE '%小时工%' AND name NOT LIKE '%小时工作%' AND name NOT LIKE '%小时工时%'"),
]

kw_found = 0
for label, condition in exclude_checks:
    cur.execute(f"SELECT COUNT(*) FROM employment WHERE is_active=1 AND ({condition})")
    cnt = cur.fetchone()[0]
    if cnt > 0:
        cur.execute(f"SELECT id, name FROM employment WHERE is_active=1 AND ({condition}) LIMIT 3")
        samples = cur.fetchall()
        print(f"  [FLAG] '{label}': {cnt} 条")
        for s in samples:
            print(f"    #{s[0]} {s[1][:60]}")
        kw_found += cnt

if kw_found == 0:
    print("  [PASS] 无兼职/实习岗位")
else:
    print(f"  [FAIL] 发现 {kw_found} 条排除关键词岗位")

# 薪资合理性
cur.execute("SELECT COUNT(*) FROM employment WHERE is_active=1 AND min_salary < 2000")
low = cur.fetchone()[0]
print(f"  {'[PASS]' if low == 0 else '[ISSUE]'} min_salary<2000: {low}")

cur.execute("SELECT COUNT(*) FROM employment WHERE is_active=1 AND max_salary < min_salary")
inv = cur.fetchone()[0]
print(f"  {'[PASS]' if inv == 0 else '[ISSUE]'} max<min: {inv}")

# 重复检查
cur.execute("SELECT COUNT(*) as dup FROM (SELECT name, company, city, COUNT(*) c FROM employment WHERE is_active=1 GROUP BY name, company, city HAVING c > 1) t")
dup_cnt = cur.fetchone()[0]
print(f"  {'[PASS]' if dup_cnt == 0 else '[ISSUE]'} 重复(name,company,city): {dup_cnt} 组")

# 学历检查
cur.execute("SELECT DISTINCT education FROM employment WHERE is_active=1")
edu_vals = set(r[0] for r in cur.fetchall())
valid_edu = {'学历不限', '初中及以下', '中专/中技', '高中', '大专', '本科', '硕士', '博士'}
invalid_edu = edu_vals - valid_edu
if invalid_edu:
    print(f"  [ISSUE] 无效学历值: {invalid_edu}")
else:
    print(f"  [PASS] 学历值全部有效 ({len(edu_vals)} 种)")

# ===================== 2. 省份覆盖 =====================
print(f"\n[2] 省份覆盖检查")

cur.execute("SELECT DISTINCT city FROM employment WHERE is_active=1")
db_cities = [r[0] for r in cur.fetchall()]

province_cities = defaultdict(list)
unmapped_cities = []
for c in db_cities:
    p = city_to_province.get(c)
    if p:
        province_cities[p].append(c)
    else:
        unmapped_cities.append(c)

covered = set(province_cities.keys())
missing = [p for p in all_31 if p not in covered]

if unmapped_cities:
    print(f"  [WARN] 未映射城市: {unmapped_cities}")

print(f"  覆盖省份: {len(covered)}/31")
for p in all_31:
    status = "OK" if p in covered else ">> MISSING <<"
    cities_in_prov = province_cities.get(p, [])
    print(f"    {p:6s}: {len(cities_in_prov):2d}城 {status}  {', '.join(cities_in_prov[:6])}")

if missing:
    print(f"\n  [FAIL] 缺省份: {missing}")
else:
    print(f"\n  [PASS] 31个省份全部覆盖!")

# ===================== 3. 岗位类型多样性 =====================
print(f"\n[3] 岗位类型多样性")

cur.execute("SELECT COUNT(DISTINCT type) FROM employment WHERE is_active=1")
type_count = cur.fetchone()[0]
print(f"  岗位类型数: {type_count}")
print(f"  {'[PASS]' if type_count >= 50 else '[WARN]'} (目标50+)" )

cur.execute("SELECT type, COUNT(*) c FROM employment WHERE is_active=1 GROUP BY type ORDER BY c DESC")
types = cur.fetchall()
print(f"  Top 30 岗位类型:")
for i, r in enumerate(types[:30]):
    bar = '#' * max(1, r[1] // 200)
    print(f"  {i+1:2d}. {r[0][:38]:38s} {r[1]:5d} {bar}")

# ===================== 4. 薪资交叉验证 =====================
print(f"\n[4] 薪资分布验证")

cur.execute("SELECT MIN(avg_salary), AVG(avg_salary), MAX(avg_salary) FROM employment WHERE is_active=1")
mins, avgs, maxs = cur.fetchone()
print(f"  avg_salary: min={mins:.0f} mean={avgs:.0f} max={maxs:.0f}")

# 百分位
# 分位数 — 用ORDER BY + LIMIT + OFFSET
def get_percentile(cur, pct):
    cur.execute(f"SELECT COUNT(*) FROM employment WHERE is_active=1 AND avg_salary > 0")
    total = cur.fetchone()[0]
    offset = int(total * pct / 100)
    cur.execute(f"SELECT avg_salary FROM employment WHERE is_active=1 AND avg_salary > 0 ORDER BY avg_salary LIMIT 1 OFFSET {offset}")
    r = cur.fetchone()
    return float(r[0]) if r else 0

p10 = get_percentile(cur, 10)
p25 = get_percentile(cur, 25)
p50 = get_percentile(cur, 50)
p75 = get_percentile(cur, 75)
p90 = get_percentile(cur, 90)
print(f"  分位数: P10={p10:.0f} P25={p25:.0f} P50={p50:.0f} P75={p75:.0f} P90={p90:.0f}")

# 学历-薪资梯度
cur.execute("SELECT education, AVG(avg_salary) a, COUNT(*) c FROM employment WHERE is_active=1 GROUP BY education ORDER BY a DESC")
edu_prev = float('inf')
edu_ok = True
print(f"\n  学历-薪资梯度:")
for r in cur.fetchall():
    cur_sal = float(r[1])
    flag = ''
    if cur_sal > edu_prev:
        flag = ' [ANOMALY]'
        edu_ok = False
    print(f"    {r[0]:12s}: avg={cur_sal:.0f} n={r[2]}{flag}")
    edu_prev = cur_sal
print(f"  {'[PASS]' if edu_ok else '[WARN]'} 学历-薪资单调性")

# 经验-薪资梯度
cur.execute("SELECT experience, AVG(avg_salary) a, COUNT(*) c FROM employment WHERE is_active=1 GROUP BY experience ORDER BY a DESC")
print(f"\n  经验-薪资梯度:")
for r in cur.fetchall():
    print(f"    {r[0]:12s}: avg={float(r[1]):.0f} n={r[2]}")

# ===================== 5. 行业-城市交叉 =====================
print(f"\n[5] 行业集群验证")

# IT集群
for city in ['北京', '深圳', '杭州', '上海']:
    cur.execute(f"SELECT COUNT(*) FROM employment WHERE is_active=1 AND city='{city}' AND industry_category='信息传输/软件/IT'")
    it_cnt = cur.fetchone()[0]
    cur.execute(f"SELECT COUNT(*) FROM employment WHERE is_active=1 AND city='{city}'")
    total_city = cur.fetchone()[0]
    pct = it_cnt / total_city * 100 if total_city > 0 else 0
    print(f"  IT在{city}: {it_cnt}/{total_city} ({pct:.1f}%)")

# 制造业集群
for city in ['东莞', '佛山', '苏州', '无锡']:
    cur.execute(f"SELECT COUNT(*) FROM employment WHERE is_active=1 AND city='{city}' AND industry_category='制造业'")
    mfg_cnt = cur.fetchone()[0]
    cur.execute(f"SELECT COUNT(*) FROM employment WHERE is_active=1 AND city='{city}'")
    total_city = cur.fetchone()[0]
    pct = mfg_cnt / total_city * 100 if total_city > 0 else 0
    print(f"  制造在{city}: {mfg_cnt}/{total_city} ({pct:.1f}%)")

# ===================== 6. 总体评分 =====================
print(f"\n[6] 合规评分")

score = 100
deductions = []

if missing:
    score -= len(missing) * 5
    deductions.append(f"缺省份: {missing}")

if kw_found > 0:
    score -= min(30, kw_found)
    deductions.append(f"含排除关键词: {kw_found}条")

if low > 0:
    score -= min(10, low // 100)
    deductions.append(f"薪资过低: {low}条")

if inv > 0:
    score -= min(10, inv)
    deductions.append(f"薪资倒挂: {inv}条")

if dup_cnt > 0:
    score -= min(5, dup_cnt)
    deductions.append(f"重复: {dup_cnt}组")

if type_count < 50:
    score -= (50 - type_count)
    deductions.append(f"岗位类型不足: {type_count}/50")

if issues_found > 0:
    score -= issues_found * 2
    deductions.append(f"完整性: {issues_found}个问题")

score = max(0, min(100, score))

print(f"  总分: {score}/100")
if score >= 90:
    print(f"  等级: A (优秀)")
elif score >= 80:
    print(f"  等级: B (良好)")
elif score >= 70:
    print(f"  等级: C (合格)")
else:
    print(f"  等级: D (需改进)")

if deductions:
    print(f"\n  扣分项:")
    for d in deductions:
        print(f"    - {d}")

print(f"\n{sep}")
print(f"  审查完成")
print(f"  数据库: db_spark_job_b.employment")
print(f"  CSV备份: src/data/hdfs/recruitment/")
print(f"{sep}")

conn.close()
