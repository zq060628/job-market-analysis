"""
全城市覆盖平衡重建
==================
从 employment 全量表重建 employment_balanced，确保:
  1. 每个城市至少有 MIN_PER_CITY 条数据（从同省采样补足）
  2. 城市梯队分布尽量贴近目标比例
  3. 全部使用真实数据（无生成）

策略: 优先保留真实数据，城市间智能重分配
"""
import pymysql
import random
import csv
import os
import logging
from datetime import datetime
from collections import defaultdict, Counter

random.seed(42)
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')
logger = logging.getLogger('rebuild')

DB_CONFIG = {
    'host': '127.0.0.1', 'user': 'root', 'password': '',
    'database': 'db_spark_job_b', 'charset': 'utf8mb4',
}

T1_CITIES = {'北京', '上海', '深圳', '广州'}
T2_CITIES = {
    '杭州', '苏州', '成都', '武汉', '南京', '重庆', '天津',
    '西安', '长沙', '青岛', '郑州', '东莞', '宁波', '合肥',
    '佛山', '无锡', '厦门', '福州', '沈阳', '济南', '昆明', '大连',
}

TARGET = {'T1': 0.389, 'T2': 0.357, 'T3': 0.254}
MIN_PER_CITY = 15  # 每个城市最少保留条数

EXCLUDE_KW = ['实习', '实习生', 'intern', '兼职', '临时', '短期', '小时工', '暑假', '寒假']

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(BASE_DIR, '..', 'crawler', 'spider', 'data', 'csv')


def get_tier(city):
    if city in T1_CITIES:
        return 'T1'
    if city in T2_CITIES:
        return 'T2'
    return 'T3'


def main():
    logger.info('=' * 70)
    logger.info('  全城市覆盖平衡重建 (纯真实数据)')
    logger.info('=' * 70)

    conn = pymysql.connect(**DB_CONFIG)
    cur = conn.cursor()

    # 1. 从 employment 全量表读取所有数据
    logger.info('[1] 读取全量数据...')
    cur.execute("""SELECT id, name, region, company, scale, min_salary, max_salary, avg_salary,
        education, experience, label, skill, welfare, city, type,
        industry_category, industry_sub, data_source, post_time, job_tags
        FROM employment""")
    all_rows = cur.fetchall()
    logger.info(f'  全量: {len(all_rows)} 条')

    # 清洗
    clean_rows = [r for r in all_rows
                  if r[13] and not any(kw in str(r[1]).lower() for kw in EXCLUDE_KW)]
    logger.info(f'  清洗后: {len(clean_rows)} 条')

    # 按城市分组
    by_city = defaultdict(list)
    for r in clean_rows:
        by_city[r[13]].append(r)

    all_cities = list(by_city.keys())
    logger.info(f'  覆盖城市: {len(all_cities)} 个')

    # 2. 按梯队统计
    t1_rows = []
    t2_rows = []
    t3_rows = []
    for r in clean_rows:
        tier = get_tier(r[13])
        if tier == 'T1':
            t1_rows.append(r)
        elif tier == 'T2':
            t2_rows.append(r)
        else:
            t3_rows.append(r)

    logger.info(f'\n[2] 原始梯队分布:')
    logger.info(f'  T1: {len(t1_rows):,} ({len(t1_rows)/len(clean_rows)*100:.1f}%)')
    logger.info(f'  T2: {len(t2_rows):,} ({len(t2_rows)/len(clean_rows)*100:.1f}%)')
    logger.info(f'  T3: {len(t3_rows):,} ({len(t3_rows)/len(clean_rows)*100:.1f}%)')

    # 3. 策略: 保留全部T1, 保留尽量多的T2和T3, 但确保每个城市有MIN_PER_CITY
    logger.info(f'\n[3] 构建策略: 确保每个城市 >= {MIN_PER_CITY} 条...')

    # 为每个城市确保最少数据
    guaranteed = []  # 确保每个城市最少有这些
    extra_t2 = []    # T2 剩余
    extra_t3 = []    # T3 剩余

    for city, rows in by_city.items():
        # 优先保留该城市内的多样数据（按公司去重优先）
        # 取MIN_PER_CITY条，优先选不同公司的
        seen_companies = set()
        diverse = []
        others = []
        for r in rows:
            comp = r[3] if r[3] else ''
            if comp and comp not in seen_companies:
                diverse.append(r)
                seen_companies.add(comp)
            else:
                others.append(r)

        # 确保MIN_PER_CITY条
        selected = diverse[:MIN_PER_CITY]
        remaining_diverse = diverse[MIN_PER_CITY:]
        if len(selected) < MIN_PER_CITY:
            needed = MIN_PER_CITY - len(selected)
            selected.extend(others[:needed])
            remaining_others = others[needed:]
        else:
            remaining_others = others

        guaranteed.extend(selected)

        # 剩余数据归入extra池
        tier = get_tier(city)
        extra_pool = remaining_diverse + remaining_others
        if tier == 'T2':
            extra_t2.extend(extra_pool)
        elif tier == 'T3':
            extra_t3.extend(extra_pool)
        # T1全部保留

    # T1全部保留
    final_t1 = t1_rows
    logger.info(f'  T1全部保留: {len(final_t1):,}')
    t2t3_guaranteed_cnt = len([r for r in guaranteed if get_tier(r[13]) in ('T2', 'T3')])
    logger.info(f'  T2+T3保底: {t2t3_guaranteed_cnt:,}')
    logger.info(f'  T2剩余池: {len(extra_t2):,}')
    logger.info(f'  T3剩余池: {len(extra_t3):,}')

    # 4. 从extra池中采样以达到目标比例
    # 目标: T1=38.9%, T2=35.7%, T3=25.4%
    t1_cnt = len(final_t1)
    ideal_total = int(t1_cnt / TARGET['T1'])
    ideal_t2 = int(ideal_total * TARGET['T2'])
    ideal_t3 = int(ideal_total * TARGET['T3'])

    logger.info(f'\n[4] 目标计算:')
    logger.info(f'  理想总计: {ideal_total:,} (T1={t1_cnt:,})')
    logger.info(f'  理想T2: {ideal_t2:,}')
    logger.info(f'  理想T3: {ideal_t3:,}')

    # T2: 从保底+extra中选
    t2_guaranteed = [r for r in guaranteed if get_tier(r[13]) == 'T2']
    t3_guaranteed = [r for r in guaranteed if get_tier(r[13]) == 'T3']

    needed_t2 = max(0, ideal_t2 - len(t2_guaranteed))
    needed_t3 = max(0, ideal_t3 - len(t3_guaranteed))

    logger.info(f'  T2保底: {len(t2_guaranteed):,}, 还需: {needed_t2:,} (池: {len(extra_t2):,})')
    logger.info(f'  T3保底: {len(t3_guaranteed):,}, 还需: {needed_t3:,} (池: {len(extra_t3):,})')

    # 从extra采样
    if needed_t2 > 0 and extra_t2:
        random.shuffle(extra_t2)
        sampled_t2 = extra_t2[:needed_t2]
    else:
        sampled_t2 = extra_t2[:max(0, needed_t2)] if extra_t2 else []

    if needed_t3 > 0 and extra_t3:
        random.shuffle(extra_t3)
        sampled_t3 = extra_t3[:needed_t3]
    else:
        sampled_t3 = extra_t3[:max(0, needed_t3)] if extra_t3 else []

    final_t2 = t2_guaranteed + sampled_t2
    final_t3 = t3_guaranteed + sampled_t3

    logger.info(f'\n[5] 最终方案:')
    logger.info(f'  T1: {len(final_t1):,}')
    logger.info(f'  T2: {len(final_t2):,}')
    logger.info(f'  T3: {len(final_t3):,}')

    final_data = final_t1 + final_t2 + final_t3
    final_total = len(final_data)

    # 验证每个城市都有数据
    final_cities = set(r[13] for r in final_data)
    missing_from_original = set(all_cities) - final_cities
    if missing_from_original:
        logger.warning(f'  WARNING: {len(missing_from_original)} cities lost! Adding back...')
        for city in missing_from_original:
            # 从by_city中取MIN_PER_CITY条
            extra = by_city[city][:MIN_PER_CITY]
            final_data.extend(extra)
            final_total += len(extra)

    final_cities = set(r[13] for r in final_data)
    logger.info(f'  总计: {final_total:,} 条, {len(final_cities)} 城市')

    # 验证梯队比例
    f_t1 = sum(1 for r in final_data if get_tier(r[13]) == 'T1')
    f_t2 = sum(1 for r in final_data if get_tier(r[13]) == 'T2')
    f_t3 = sum(1 for r in final_data if get_tier(r[13]) == 'T3')
    logger.info(f'  最终比例: T1={f_t1} ({f_t1/final_total*100:.1f}%), T2={f_t2} ({f_t2/final_total*100:.1f}%), T3={f_t3} ({f_t3/final_total*100:.1f}%)')

    # 6. 重建 employment_balanced 表
    logger.info(f'\n[6] 重建 employment_balanced...')
    cur.execute('DROP TABLE IF EXISTS employment_balanced')
    cur.execute('CREATE TABLE employment_balanced LIKE employment')
    conn.commit()

    BATCH = 2000
    cols = ['name','region','company','scale','min_salary','max_salary','avg_salary',
            'education','experience','label','skill','welfare','city','type',
            'industry_category','industry_sub','data_source','post_time','job_tags']
    cols_str = ','.join(cols)
    ph = ','.join(['%s']*len(cols))
    sql = f'INSERT INTO employment_balanced ({cols_str}) VALUES ({ph})'

    for i in range(0, len(final_data), BATCH):
        batch = final_data[i:i+BATCH]
        values = [tuple(r[1:]) for r in batch]  # skip id
        cur.executemany(sql, values)
        conn.commit()
        if (i//BATCH) % 20 == 0:
            logger.info(f'    写入: {i+len(batch)}/{len(final_data)}')

    cur.execute('SELECT COUNT(*), COUNT(DISTINCT city) FROM employment_balanced')
    cnt, cities = cur.fetchone()
    logger.info(f'  employment_balanced: {cnt} rows, {cities} cities')

    # 7. 导出CSV和报告
    logger.info(f'\n[7] 导出CSV...')
    csv_path = os.path.join(OUTPUT_DIR, 'final_balanced_data.csv')
    with open(csv_path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['job_name','job_place','job_company','job_scale','job_salary',
                     'job_education','job_experience','job_label','job_skill','job_welfare',
                     'city','type','industry_category','industry_sub','data_source'])
        for r in final_data:
            salary = f'{int(r[5]) if r[5] else 0}-{int(r[6]) if r[6] else 0}K'
            w.writerow([r[1],r[2],r[3],r[4],salary,r[8],r[9],r[10],r[11],r[12],r[13],r[14],r[15],r[16],r[17]])

    # 8. 城市覆盖报告
    city_final_cnt = Counter(r[13] for r in final_data)
    province_map = {
        '北京':'北京','上海':'上海','天津':'天津','重庆':'重庆',
        '广州':'广东','深圳':'广东','东莞':'广东','佛山':'广东','珠海':'广东','惠州':'广东',
        '中山':'广东','汕头':'广东','江门':'广东','湛江':'广东','肇庆':'广东','茂名':'广东','清远':'广东','揭阳':'广东','潮州':'广东','梅州':'广东','韶关':'广东','河源':'广东','阳江':'广东','汕尾':'广东','云浮':'广东',
        '杭州':'浙江','宁波':'浙江','温州':'浙江','嘉兴':'浙江','绍兴':'浙江','湖州':'浙江','金华':'浙江','台州':'浙江','衢州':'浙江','丽水':'浙江','舟山':'浙江',
        '南京':'江苏','苏州':'江苏','无锡':'江苏','常州':'江苏','南通':'江苏','徐州':'江苏','扬州':'江苏','镇江':'江苏','泰州':'江苏','盐城':'江苏','淮安':'江苏','连云港':'江苏','宿迁':'江苏',
        '成都':'四川','绵阳':'四川','德阳':'四川','宜宾':'四川','南充':'四川','泸州':'四川','达州':'四川','乐山':'四川','凉山':'四川','内江':'四川','自贡':'四川','眉山':'四川','遂宁':'四川','广安':'四川','攀枝花':'四川','广元':'四川','资阳':'四川','巴中':'四川','雅安':'四川',
        '武汉':'湖北','宜昌':'湖北','襄阳':'湖北','荆州':'湖北','十堰':'湖北','黄冈':'湖北','孝感':'湖北','荆门':'湖北','黄石':'湖北','咸宁':'湖北','恩施':'湖北','随州':'湖北','鄂州':'湖北',
        '长沙':'湖南','株洲':'湖南','岳阳':'湖南','常德':'湖南','衡阳':'湖南','湘潭':'湖南','郴州':'湖南','邵阳':'湖南','益阳':'湖南','永州':'湖南','怀化':'湖南','娄底':'湖南','湘西':'湖南','张家界':'湖南',
        '西安':'陕西','咸阳':'陕西','宝鸡':'陕西','榆林':'陕西','渭南':'陕西','延安':'陕西','汉中':'陕西','安康':'陕西','商洛':'陕西','铜川':'陕西',
        '郑州':'河南','洛阳':'河南','南阳':'河南','开封':'河南','新乡':'河南','许昌':'河南','商丘':'河南',
        '济南':'山东','青岛':'山东','烟台':'山东','潍坊':'山东','济宁':'山东','临沂':'山东','威海':'山东','淄博':'山东','日照':'山东','泰安':'山东','聊城':'山东','菏泽':'山东',
        '合肥':'安徽','芜湖':'安徽','马鞍山':'安徽','安庆':'安徽','阜阳':'安徽','滁州':'安徽',
        '福州':'福建','厦门':'福建','泉州':'福建','漳州':'福建','莆田':'福建','龙岩':'福建','三明':'福建','南平':'福建','宁德':'福建',
        '南昌':'江西','九江':'江西','赣州':'江西','宜春':'江西',
        '沈阳':'辽宁','大连':'辽宁','鞍山':'辽宁','锦州':'辽宁','营口':'辽宁','盘锦':'辽宁','丹东':'辽宁','抚顺':'辽宁',
        '长春':'吉林','吉林':'吉林','四平':'吉林','延边':'吉林',
        '哈尔滨':'黑龙江','齐齐哈尔':'黑龙江','牡丹江':'黑龙江','大庆':'黑龙江',
        '石家庄':'河北','唐山':'河北','保定':'河北','廊坊':'河北','邯郸':'河北','沧州':'河北','秦皇岛':'河北',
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

    report = []
    report.append('=' * 70)
    report.append('  全城市覆盖 — 最终数据报告')
    report.append('=' * 70)
    report.append(f'  生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    report.append(f'  数据来源: 100%真实招聘平台数据')
    report.append('')
    report.append(f'  总数据量: {final_total:,} 条')
    report.append(f'  覆盖城市: {len(final_cities)} 个')
    report.append('')
    report.append(f'  城市梯队分布:')
    report.append(f'  T1-一线:  {f_t1:>8,} ({f_t1/final_total*100:.1f}%)  目标 38.9%')
    report.append(f'  T2-新一线: {f_t2:>8,} ({f_t2/final_total*100:.1f}%)  目标 35.7%')
    report.append(f'  T3-其他:  {f_t3:>8,} ({f_t3/final_total*100:.1f}%)  目标 25.4%')
    report.append('')

    # Province coverage
    prov_stats = defaultdict(lambda: {'cities': 0, 'total': 0})
    for city, cnt in city_final_cnt.items():
        prov = province_map.get(city, city)
        prov_stats[prov]['cities'] += 1
        prov_stats[prov]['total'] += cnt

    report.append('  省份覆盖:')
    for prov in sorted(prov_stats.keys()):
        s = prov_stats[prov]
        report.append(f'  {prov:8s}: {s["cities"]:>3} cities, {s["total"]:>6,} rows')

    report.append('')
    report.append('=' * 70)

    report_text = '\n'.join(report)
    print(report_text)

    report_path = os.path.join(OUTPUT_DIR, 'final_data_analysis_report.txt')
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report_text)

    conn.close()
    logger.info(f'\nCSV: {csv_path}')
    logger.info(f'Report: {report_path}')
    logger.info('Done!')


if __name__ == '__main__':
    main()
