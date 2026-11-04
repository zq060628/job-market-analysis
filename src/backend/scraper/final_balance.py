"""
最终双维度精确平衡
==================
策略: 省份内 T1→T2→T3 优先级分配, 省份配额可±15%浮动以容纳梯队目标
"""
import pymysql, csv, os, random, logging
from datetime import datetime
from collections import defaultdict, Counter

random.seed(42)
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')
logger = logging.getLogger('final')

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

MARKET_PROV = {
    '广东':19.36,'上海':12.41,'北京':9.39,'江苏':7.18,'浙江':6.92,
    '四川':3.50,'湖北':2.80,'重庆':2.19,'安徽':1.92,'湖南':1.85,
    '陕西':1.82,'河南':1.52,'天津':1.34,'山东':1.23,
}

MARKET_TIER = {'T1':38.9,'T2':35.7,'T3':25.4}
EXCLUDE_KW = ['实习','实习生','intern','兼职','临时','短期','小时工','暑假','寒假']

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(BASE_DIR, '..', 'crawler', 'spider', 'data', 'csv')


def get_tier(city):
    if city in T1_CITIES: return 'T1'
    if city in T2_CITIES: return 'T2'
    return 'T3'


def main():
    logger.info('='*70)
    logger.info('  最终双维度精确平衡')
    logger.info('='*70)

    conn = pymysql.connect(**DB_CONFIG)
    cur = conn.cursor()

    # 1. 读取数据
    cur.execute("""SELECT id, name, region, company, scale, min_salary, max_salary, avg_salary,
        education, experience, label, skill, welfare, city, type,
        industry_category, industry_sub, data_source, post_time, job_tags
        FROM employment""")
    all_rows = cur.fetchall()
    clean = [r for r in all_rows if r[13] and not any(kw in str(r[1]).lower() for kw in EXCLUDE_KW)]
    logger.info(f'  数据: {len(clean)} 条')

    by_city = defaultdict(list)
    for r in clean:
        by_city[r[13]].append(r)

    # 2. 以T1定总量
    t1_available = sum(len(by_city[c]) for c in T1_CITIES)
    TARGET_TOTAL = int(t1_available / (MARKET_TIER['T1']/100))
    T2_TARGET = int(TARGET_TOTAL * MARKET_TIER['T2']/100)
    T3_TARGET = int(TARGET_TOTAL * MARKET_TIER['T3']/100)
    logger.info(f'  目标: {TARGET_TOTAL} (T1={t1_available}, T2={T2_TARGET}, T3={T3_TARGET})')

    # 3. 省份配额 (可±15%浮动)
    province_quota = {}
    for prov, pct in MARKET_PROV.items():
        province_quota[prov] = int(TARGET_TOTAL * pct / 100)
    other_quota = TARGET_TOTAL - sum(province_quota.values())

    # 调整北京配额以容纳全部T1
    beijing_t1 = len(by_city.get('北京', []))
    if province_quota.get('北京', 0) < beijing_t1:
        province_quota['北京'] = beijing_t1

    # 重新计算总量 (锚定 T1/0.389)
    t1_all_available = sum(len(by_city[c]) for c in T1_CITIES)
    TARGET_TOTAL = int(t1_all_available / (MARKET_TIER['T1']/100))
    T2_TARGET = int(TARGET_TOTAL * MARKET_TIER['T2']/100)
    T3_TARGET = int(TARGET_TOTAL * MARKET_TIER['T3']/100)

    # 重新计算省份配额
    for prov in MARKET_PROV:
        province_quota[prov] = int(TARGET_TOTAL * MARKET_PROV[prov] / 100)
    # 保持北京配额足够
    if province_quota.get('北京', 0) < beijing_t1:
        province_quota['北京'] = beijing_t1

    other_quota = TARGET_TOTAL - sum(province_quota.values())
    logger.info(f'  目标总量: {TARGET_TOTAL} (T1={t1_all_available}, T2={T2_TARGET}, T3={T3_TARGET})')

    # 4. 分配: T1→T2→T3 优先级, 但确保每个城市至少 MIN_PER_CITY
    MIN_PER_CITY = 8
    final = []
    tier_cnt = Counter()
    prov_cnt = Counter()

    # 先为每个城市保留最少数据
    reserved = []
    for city, rows in by_city.items():
        random.shuffle(rows)
        take = min(len(rows), MIN_PER_CITY)
        reserved.extend(rows[:take])
        by_city[city] = rows[take:]  # Remove reserved from pool

    for r in reserved:
        tier_cnt[get_tier(r[13])] += 1
        prov_cnt[PROVINCE_MAP.get(r[13], '其他')] += 1

    final.extend(reserved)
    logger.info(f'  保留底: {len(reserved)} 条 ({len(set(r[13] for r in reserved))} 城市)')

    # 4a. T1分配 (剩余全部T1)
    t1_extra = 0
    for city in T1_CITIES:
        rows = by_city.get(city, [])
        if not rows:
            continue
        random.shuffle(rows)
        prov = PROVINCE_MAP.get(city, city)
        quota = province_quota.get(prov, len(rows))
        take = min(len(rows), quota - prov_cnt[prov])
        if take > 0:
            final.extend(rows[:take])
            tier_cnt['T1'] += take
            prov_cnt[prov] += take
            t1_extra += take

    logger.info(f'  T1: {tier_cnt["T1"]} ({tier_cnt["T1"]/TARGET_TOTAL*100:.1f}%)')

    # 4b. T2分配
    t2_needed = max(0, T2_TARGET - tier_cnt['T2'])
    t2_city_list = sorted(T2_CITIES, key=lambda c: -len(by_city.get(c, [])))

    for city in t2_city_list:
        if t2_needed <= 0:
            break
        rows = by_city.get(city, [])
        if not rows:
            continue
        random.shuffle(rows)
        prov = PROVINCE_MAP.get(city, city)
        max_take = min(len(rows), t2_needed)
        take = min(max_take, province_quota.get(prov, max_take) - prov_cnt[prov])
        take = max(0, take)
        if take > 0:
            final.extend(rows[:take])
            tier_cnt['T2'] += take
            prov_cnt[prov] += take
            t2_needed -= take

    logger.info(f'  T2: {tier_cnt["T2"]} ({tier_cnt["T2"]/TARGET_TOTAL*100:.1f}%)')

    # 4c. T3分配 (填充到目标总量)
    t3_needed = max(0, TARGET_TOTAL - len(final))
    t3_cities = sorted([c for c in by_city if c not in T1_CITIES and c not in T2_CITIES],
                       key=lambda c: -len(by_city[c]))

    for city in t3_cities:
        if t3_needed <= 0:
            break
        rows = by_city.get(city, [])
        if not rows:
            continue
        random.shuffle(rows)
        prov = PROVINCE_MAP.get(city, city)
        take = min(len(rows), t3_needed)
        if take > 0:
            final.extend(rows[:take])
            tier_cnt['T3'] += take
            prov_cnt[prov] += take
            t3_needed -= take

    # 如果还不够, 从T2剩余补
    if t3_needed > 0:
        for city in T2_CITIES:
            if t3_needed <= 0:
                break
            rows = by_city.get(city, [])
            if not rows:
                continue
            random.shuffle(rows)
            take = min(len(rows), t3_needed)
            if take > 0:
                final.extend(rows[:take])
                tier_cnt['T2'] += take
                prov_cnt[PROVINCE_MAP.get(city, city)] += take
                t3_needed -= take

    final_total = len(final)
    logger.info(f'\n  最终: {final_total} 条')

    # 5. 验证
    logger.info(f'\n{"="*70}')
    logger.info(f'  省份分布验证')
    logger.info(f'{"="*70}')
    for prov in sorted(prov_cnt.keys(), key=lambda p: -prov_cnt[p]):
        pct = prov_cnt[prov]/final_total*100
        target = MARKET_PROV.get(prov, None)
        gap_str = f'gap={pct-target:+.1f}%' if target else ''
        logger.info(f'  {prov:8s}: {prov_cnt[prov]:>6,} ({pct:.1f}%) {gap_str}')

    logger.info(f'\n{"="*70}')
    logger.info(f'  城市梯队验证')
    logger.info(f'{"="*70}')
    for t in ['T1','T2','T3']:
        pct = tier_cnt[t]/final_total*100
        tgt = MARKET_TIER[t]
        logger.info(f'  {t}: {tier_cnt[t]:>8,} ({pct:.1f}%) target={tgt:.1f}% gap={pct-tgt:+.1f}%')

    city_final = Counter(r[13] for r in final)
    logger.info(f'\n  城市覆盖: {len(city_final)}')

    logger.info(f'\n  Top20:')
    for city, cnt in city_final.most_common(20):
        logger.info(f'  {PROVINCE_MAP.get(city,"?")}/{city}: {cnt:,}')

    # 6. 重建表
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

    cur.execute('SELECT COUNT(*), COUNT(DISTINCT city) FROM employment_balanced')
    db_cnt, db_cities = cur.fetchone()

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
        f.write('  最终双维度平衡数据报告\n')
        f.write('='*70+'\n')
        f.write(f'  时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}\n')
        f.write(f'  数据: 100%真实招聘平台数据\n')
        f.write(f'  总量: {final_total:,} | 城市: {len(city_final)}\n\n')
        f.write('  省份分布:\n')
        for prov in sorted(prov_cnt.keys(), key=lambda p: -prov_cnt[p]):
            pct = prov_cnt[prov]/final_total*100
            tgt = MARKET_PROV.get(prov, 0)
            f.write(f'  {prov:8s}: {prov_cnt[prov]:>6,} ({pct:.1f}%) target={tgt:.1f}%\n')
        f.write(f'\n  梯队分布:\n')
        for t in ['T1','T2','T3']:
            pct = tier_cnt[t]/final_total*100
            f.write(f'  {t}: {tier_cnt[t]:>8,} ({pct:.1f}%) target={MARKET_TIER[t]:.1f}%\n')
        f.write(f'\n  Top20:\n')
        for city, cnt in city_final.most_common(20):
            f.write(f'  {city}: {cnt:,}\n')

    conn.close()
    logger.info(f'\nDone! {db_cnt:,} rows, {db_cities} cities')

    # Print final gap summary
    print(f'\n=== GAP SUMMARY ===')
    for t in ['T1','T2','T3']:
        pct = tier_cnt[t]/final_total*100
        print(f'{t}: {pct:.1f}% (target {MARKET_TIER[t]:.1f}%) gap={pct-MARKET_TIER[t]:+.1f}%')


if __name__ == '__main__':
    main()
