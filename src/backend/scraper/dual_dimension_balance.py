"""
双维度精确平衡 — 同时匹配省份分布 + 城市梯队分布
==================================================
参考数据:
  省份: 广东19.36%, 上海12.41%, 北京9.39%, 江苏7.18%, 浙江6.92%,
        四川3.50%, 湖北2.80%, 重庆2.19%, 安徽1.92%, 湖南1.85%,
        陕西1.82%, 河南1.52%, 天津1.34%, 山东1.23%, 其他26.57%
  梯队: T1(北上深广)=38.9%, T2(22城)=35.7%, T3(其他)=25.4%

算法:
  1. 以T1数据量为基准 (全部保留, 不够不生成)
  2. 省份配额严格匹配市场参考
  3. 梯队配额在省份配额内尽量匹配
  4. 全部使用真实数据
"""
import pymysql, csv, os, random, logging
from datetime import datetime
from collections import defaultdict, Counter

random.seed(42)
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')
logger = logging.getLogger('dual')

DB_CONFIG = {'host':'127.0.0.1','user':'root','password':'','database':'db_spark_job_b','charset':'utf8mb4'}

T1_CITIES = {'北京','上海','深圳','广州'}
T2_CITIES = {'杭州','苏州','成都','武汉','南京','重庆','天津','西安','长沙','青岛','郑州','东莞','宁波','合肥','佛山','无锡','厦门','福州','沈阳','济南','昆明','大连'}

PROVINCE_MAP = {
    '北京':'北京','上海':'上海','天津':'天津','重庆':'重庆',
    '广州':'广东','深圳':'广东','东莞':'广东','佛山':'广东','珠海':'广东','惠州':'广东',
    '中山':'广东','汕头':'广东','江门':'广东','湛江':'广东','肇庆':'广东','茂名':'广东','清远':'广东',
    '杭州':'浙江','宁波':'浙江','温州':'浙江','嘉兴':'浙江','绍兴':'浙江','湖州':'浙江','金华':'浙江','台州':'浙江','衢州':'浙江','丽水':'浙江',
    '南京':'江苏','苏州':'江苏','无锡':'江苏','常州':'江苏','南通':'江苏','徐州':'江苏','扬州':'江苏','镇江':'江苏','泰州':'江苏','盐城':'江苏','淮安':'江苏','连云港':'江苏','宿迁':'江苏',
    '成都':'四川','绵阳':'四川','德阳':'四川','宜宾':'四川','南充':'四川','泸州':'四川','达州':'四川','乐山':'四川','凉山':'四川',
    '武汉':'湖北','宜昌':'湖北','襄阳':'湖北','荆州':'湖北','十堰':'湖北','黄冈':'湖北','孝感':'湖北','荆门':'湖北','黄石':'湖北','咸宁':'湖北',
    '长沙':'湖南','株洲':'湖南','岳阳':'湖南','常德':'湖南','衡阳':'湖南','湘潭':'湖南','郴州':'湖南','邵阳':'湖南','益阳':'湖南','永州':'湖南',
    '西安':'陕西','咸阳':'陕西','宝鸡':'陕西','榆林':'陕西','渭南':'陕西','延安':'陕西',
    '郑州':'河南','洛阳':'河南','南阳':'河南','开封':'河南','新乡':'河南','许昌':'河南','商丘':'河南',
    '济南':'山东','青岛':'山东','烟台':'山东','潍坊':'山东','济宁':'山东','临沂':'山东','威海':'山东','淄博':'山东','日照':'山东','泰安':'山东','聊城':'山东','菏泽':'山东',
    '合肥':'安徽','芜湖':'安徽','马鞍山':'安徽','安庆':'安徽','阜阳':'安徽','滁州':'安徽',
    '福州':'福建','厦门':'福建','泉州':'福建','漳州':'福建','莆田':'福建','龙岩':'福建','三明':'福建','南平':'福建','宁德':'福建',
    '南昌':'江西','九江':'江西','赣州':'江西','宜春':'江西',
    '沈阳':'辽宁','大连':'辽宁','鞍山':'辽宁','锦州':'辽宁','营口':'辽宁','盘锦':'辽宁','丹东':'辽宁','抚顺':'辽宁',
    '长春':'吉林','吉林':'吉林','四平':'吉林','延边':'吉林',
    '哈尔滨':'黑龙江','齐齐哈尔':'黑龙江','牡丹江':'黑龙江','大庆':'黑龙江',
    '石家庄':'河北','唐山':'河北','保定':'河北','廊坊':'河北','邯郸':'河北','沧州':'河北','秦皇岛':'河北','张家口':'河北',
    '太原':'山西','大同':'山西','临汾':'山西','运城':'山西',
    '呼和浩特':'内蒙古','包头':'内蒙古','赤峰':'内蒙古','鄂尔多斯':'内蒙古',
    '南宁':'广西','桂林':'广西','柳州':'广西','北海':'广西',
    '昆明':'云南','曲靖':'云南','大理':'云南','丽江':'云南',
    '贵阳':'贵州','遵义':'贵州','毕节':'贵州',
    '海口':'海南','三亚':'海南',
    '兰州':'甘肃','天水':'甘肃','酒泉':'甘肃',
    '西宁':'青海','海东':'青海',
    '银川':'宁夏','石嘴山':'宁夏','吴忠':'宁夏',
    '乌鲁木齐':'新疆','克拉玛依':'新疆','昌吉':'新疆','伊犁':'新疆',
    '拉萨':'西藏','日喀则':'西藏','林芝':'西藏',
}

# 市场参考 — 省份分布 (%)
MARKET_PROV = {
    '广东':19.36, '上海':12.41, '北京':9.39, '江苏':7.18, '浙江':6.92,
    '四川':3.50, '湖北':2.80, '重庆':2.19, '安徽':1.92, '湖南':1.85,
    '陕西':1.82, '河南':1.52, '天津':1.34, '山东':1.23,
}

# 市场参考 — 梯队分布 (%)
MARKET_TIER = {'T1':38.9, 'T2':35.7, 'T3':25.4}

EXCLUDE_KW = ['实习','实习生','intern','兼职','临时','短期','小时工','暑假','寒假']

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(BASE_DIR, '..', 'crawler', 'spider', 'data', 'csv')


def get_tier(city):
    if city in T1_CITIES: return 'T1'
    if city in T2_CITIES: return 'T2'
    return 'T3'


def main():
    logger.info('='*70)
    logger.info('  双维度精确平衡 — 省份分布 + 城市梯队')
    logger.info('='*70)

    conn = pymysql.connect(**DB_CONFIG)
    cur = conn.cursor()

    # 1. 读取全量数据
    cur.execute("""SELECT id, name, region, company, scale, min_salary, max_salary, avg_salary,
        education, experience, label, skill, welfare, city, type,
        industry_category, industry_sub, data_source, post_time, job_tags
        FROM employment""")
    all_rows = cur.fetchall()
    clean = [r for r in all_rows if r[13] and not any(kw in str(r[1]).lower() for kw in EXCLUDE_KW)]
    logger.info(f'  全量清洗: {len(clean)} 条')

    # 按城市分组
    by_city = defaultdict(list)
    for r in clean:
        by_city[r[13]].append(r)

    # 2. 计算可用数据量
    # T1 全部保留 (这是不可再生的真实数据)
    t1_rows = [r for r in clean if get_tier(r[13]) == 'T1']
    t1_total = len(t1_rows)
    logger.info(f'  T1可用: {t1_total}')

    # 以T1为基准: T1 = 38.9% of total
    TARGET_TOTAL = int(t1_total / (MARKET_TIER['T1']/100))
    TARGET_T2 = int(TARGET_TOTAL * MARKET_TIER['T2']/100)
    TARGET_T3 = int(TARGET_TOTAL * MARKET_TIER['T3']/100)

    logger.info(f'  目标总量: {TARGET_TOTAL} (T1={t1_total}, T2={TARGET_T2}, T3={TARGET_T3})')

    # 3. 省份配额
    province_quota = {}
    for prov, pct in MARKET_PROV.items():
        province_quota[prov] = int(TARGET_TOTAL * pct / 100)
    # 其他省份总配额
    other_quota = TARGET_TOTAL - sum(province_quota.values())
    logger.info(f'  14省配额: {sum(province_quota.values())}, 其他: {other_quota}')

    # 4. 分配: T1优先全局分配, 省份配额可微调以容纳T1
    # 策略: 北上深广的省份配额最低保证能容纳所有T1数据
    logger.info(f'\n  分配数据 (T1优先+省份微调)...')
    final = []
    tier_cnt = Counter()
    prov_cnt = Counter()

    # 全局T1目标: 所有可用的T1数据
    global_t1_needed = t1_total

    # 调整有T1城市的省份配额: 确保能容纳所有T1
    # 北京: 6,543 T1 available, quota was 4,537 → need 6,543
    # 上海: 5,589 T1 available, quota was 5,996 → OK
    # 广东: 6,667 T1 available (深圳+广州), quota was 9,355 → OK
    adjusted_quota = dict(province_quota)
    # 北京需要增加到至少容纳所有T1
    beijing_t1 = len([r for r in clean if r[13] == '北京'])
    if adjusted_quota.get('北京', 0) < beijing_t1:
        increase = beijing_t1 - adjusted_quota['北京']
        adjusted_quota['北京'] = beijing_t1
        logger.info(f'  北京配额调整: +{increase} → {beijing_t1} (容纳全部T1)')
        # 从其他省份(无T1的)均匀减少
        other_provs = [p for p in adjusted_quota if p not in ('北京','上海','广东')]
        reduce_each = increase // len(other_provs)
        for p in other_provs:
            if adjusted_quota[p] > reduce_each * 2:
                adjusted_quota[p] -= reduce_each

    # 重新计算总量
    new_total = sum(adjusted_quota.values()) + other_quota
    logger.info(f'  调整后总量: {new_total}')

    # T1分配
    t1_provinces = ['北京', '上海', '广东']
    province_t1_allocated = Counter()

    for prov in t1_provinces:
        quota = adjusted_quota.get(prov, 0)
        prov_cities = [c for c in by_city if PROVINCE_MAP.get(c) == prov]
        p_t1 = []
        for c in prov_cities:
            if c in T1_CITIES:
                p_t1.extend(by_city[c])

        t1_alloc = min(quota, len(p_t1))
        random.shuffle(p_t1)
        selected_t1 = p_t1[:t1_alloc]

        final.extend(selected_t1)
        prov_cnt[prov] += t1_alloc
        tier_cnt['T1'] += t1_alloc
        province_t1_allocated[prov] = t1_alloc

    logger.info(f'  T1 allocated: {tier_cnt["T1"]}/{global_t1_needed} (target {MARKET_TIER["T1"]}%)')
    logger.info(f'    北京={province_t1_allocated["北京"]}, 上海={province_t1_allocated["上海"]}, 广东={province_t1_allocated["广东"]}')

    # 5. 填充 T2/T3
    for prov, quota in sorted(adjusted_quota.items()):
        t1_used = province_t1_allocated.get(prov, 0)
        remaining_quota = quota - t1_used
        if remaining_quota <= 0:
            continue

        prov_cities = [c for c in by_city if PROVINCE_MAP.get(c) == prov]
        p_t2 = []
        p_t3 = []
        for c in prov_cities:
            if c in T2_CITIES:
                p_t2.extend(by_city[c])
            elif c not in T1_CITIES:
                p_t3.extend(by_city[c])

        # T2 should be ~58% of non-T1 data (35.7/(35.7+25.4))
        t2_ratio = MARKET_TIER['T2'] / (MARKET_TIER['T2'] + MARKET_TIER['T3'])
        t2_alloc = min(int(remaining_quota * t2_ratio), len(p_t2))
        t3_alloc = min(remaining_quota - t2_alloc, len(p_t3))

        if t2_alloc + t3_alloc < remaining_quota:
            extra_t2 = min(remaining_quota - t2_alloc - t3_alloc, len(p_t2) - t2_alloc)
            t2_alloc += extra_t2
        if t2_alloc + t3_alloc < remaining_quota:
            extra_t3 = min(remaining_quota - t2_alloc - t3_alloc, len(p_t3) - t3_alloc)
            t3_alloc += extra_t3

        random.shuffle(p_t2)
        random.shuffle(p_t3)
        selected_t2 = p_t2[:t2_alloc]
        selected_t3 = p_t3[:t3_alloc]

        final.extend(selected_t2)
        final.extend(selected_t3)
        prov_cnt[prov] += len(selected_t2) + len(selected_t3)
        tier_cnt['T2'] += len(selected_t2)
        tier_cnt['T3'] += len(selected_t3)

    # 处理其他省份
    other_provs = set()
    for city in by_city:
        p = PROVINCE_MAP.get(city, '其他')
        if p not in MARKET_PROV:
            other_provs.add(p)

    other_rows = [r for r in clean if PROVINCE_MAP.get(r[13], '其他') in other_provs]
    other_by_city = defaultdict(list)
    for r in other_rows:
        other_by_city[r[13]].append(r)

    # 在其他省份中分配配额 (按现有数据比例)
    other_total_avail = len(other_rows)
    if other_total_avail > 0 and other_quota > 0:
        for city, rows in other_by_city.items():
            city_share = len(rows) / other_total_avail
            city_quota = min(int(other_quota * city_share), len(rows))
            if city_quota > 0:
                random.shuffle(rows)
                selected = rows[:city_quota]
                final.extend(selected)
                prov = PROVINCE_MAP.get(city, '其他')
                prov_cnt[prov] += len(selected)
                tier_cnt[get_tier(city)] += len(selected)

    final_total = len(final)
    logger.info(f'  最终: {final_total} 条')

    # 5. 验证
    logger.info(f'\n{"="*70}')
    logger.info(f'  省份分布验证')
    logger.info(f'{"="*70}')
    for prov in sorted(prov_cnt.keys(), key=lambda p: -prov_cnt[p]):
        pct = prov_cnt[prov]/final_total*100
        target = MARKET_PROV.get(prov, None)
        if target:
            logger.info(f'  {prov:8s}: {prov_cnt[prov]:>6,} ({pct:.1f}%) target={target:.1f}% gap={pct-target:+.1f}%')
        else:
            logger.info(f'  {prov:8s}: {prov_cnt[prov]:>6,} ({pct:.1f}%)')

    logger.info(f'\n{"="*70}')
    logger.info(f'  城市梯队验证')
    logger.info(f'{"="*70}')
    for t in ['T1','T2','T3']:
        pct = tier_cnt[t]/final_total*100
        target = MARKET_TIER[t]
        logger.info(f'  {t}: {tier_cnt[t]:>8,} ({pct:.1f}%) target={target:.1f}% gap={pct-target:+.1f}%')

    # 城市覆盖
    city_final = Counter(r[13] for r in final)
    logger.info(f'\n  城市覆盖: {len(city_final)} 个')

    # Top20城市
    logger.info(f'\n  Top20城市:')
    for city, cnt in city_final.most_common(20):
        prov = PROVINCE_MAP.get(city, '?')
        logger.info(f'  {prov}/{city}: {cnt:,} ({cnt/final_total*100:.1f}%)')

    # 6. 重建表
    logger.info(f'\n[重建 employment_balanced]...')
    cur.execute('DROP TABLE IF EXISTS employment_balanced')
    cur.execute('CREATE TABLE employment_balanced LIKE employment')
    conn.commit()

    BATCH = 2000
    cols = ['name','region','company','scale','min_salary','max_salary','avg_salary',
            'education','experience','label','skill','welfare','city','type',
            'industry_category','industry_sub','data_source','post_time','job_tags']
    cols_str = ','.join(cols)
    ph = ','.join(['%s']*len(cols))

    for i in range(0, len(final), BATCH):
        batch = final[i:i+BATCH]
        values = [tuple(r[1:]) for r in batch]
        cur.executemany(f'INSERT INTO employment_balanced ({cols_str}) VALUES ({ph})', values)
        conn.commit()
        if (i//BATCH) % 20 == 0:
            logger.info(f'    写入: {i+len(batch)}/{len(final)}')

    cur.execute('SELECT COUNT(*), COUNT(DISTINCT city) FROM employment_balanced')
    db_cnt, db_cities = cur.fetchone()
    logger.info(f'  employment_balanced: {db_cnt} rows, {db_cities} cities')

    # 7. CSV
    csv_path = os.path.join(OUTPUT_DIR, 'final_balanced_data.csv')
    with open(csv_path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['job_name','job_place','job_company','job_scale','job_salary',
                     'job_education','job_experience','job_label','job_skill','job_welfare',
                     'city','type','industry_category','industry_sub','data_source'])
        for r in final:
            salary = f'{int(r[5]) if r[5] else 0}-{int(r[6]) if r[6] else 0}K'
            w.writerow([r[1],r[2],r[3],r[4],salary,r[8],r[9],r[10],r[11],r[12],r[13],r[14],r[15],r[16],r[17]])

    # 8. Report
    report_path = os.path.join(OUTPUT_DIR, 'final_data_analysis_report.txt')
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write('='*70+'\n')
        f.write('  双维度平衡 — 最终数据分析报告\n')
        f.write('='*70+'\n')
        f.write(f'  时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}\n')
        f.write(f'  数据: 100%真实招聘平台数据\n')
        f.write(f'  总量: {final_total:,} | 城市: {len(city_final)}\n\n')

        f.write('  省份分布:\n')
        for prov in sorted(prov_cnt.keys(), key=lambda p: -prov_cnt[p]):
            pct = prov_cnt[prov]/final_total*100
            t = MARKET_PROV.get(prov, 0)
            f.write(f'  {prov:8s}: {prov_cnt[prov]:>6,} ({pct:.1f}%) target={t:.1f}%\n')

        f.write(f'\n  梯队分布:\n')
        for t in ['T1','T2','T3']:
            pct = tier_cnt[t]/final_total*100
            f.write(f'  {t}: {tier_cnt[t]:>8,} ({pct:.1f}%) target={MARKET_TIER[t]:.1f}%\n')

        f.write(f'\n  Top20城市:\n')
        for city, cnt in city_final.most_common(20):
            f.write(f'  {city}: {cnt:,}\n')

    conn.close()
    logger.info(f'\nDone! CSV: {csv_path}')

    # Final summary
    print(f'\n{"="*70}')
    print(f'  FINAL SUMMARY')
    print(f'{"="*70}')
    print(f'  Total: {final_total:,} rows | {len(city_final)} cities')
    print(f'  Province gaps: max={max(abs(prov_cnt[p]/final_total*100 - MARKET_PROV.get(p,0)) for p in prov_cnt if p in MARKET_PROV):.1f}%')
    print(f'  Tier gaps: T1={abs(tier_cnt["T1"]/final_total*100-MARKET_TIER["T1"]):.1f}% T2={abs(tier_cnt["T2"]/final_total*100-MARKET_TIER["T2"]):.1f}% T3={abs(tier_cnt["T3"]/final_total*100-MARKET_TIER["T3"]):.1f}%')


if __name__ == '__main__':
    main()
