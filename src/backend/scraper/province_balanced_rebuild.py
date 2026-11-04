"""
省份分布 + 城市梯队 双维度平衡重建
==================================
目标:
  1. 省份分布匹配用户提供的市场参考数据
  2. 城市梯队分布: T1=38.9%, T2=35.7%, T3=25.4%
  3. 全真实数据, 最大化城市覆盖

市场参考 (Top14省份):
  广东19.36%, 上海12.41%, 北京9.39%, 江苏7.18%, 浙江6.92%,
  四川3.50%, 湖北2.80%, 重庆2.19%, 安徽1.92%, 湖南1.85%,
  陕西1.82%, 河南1.52%, 天津1.34%, 山东1.23%
  其他26.57%
"""
import pymysql
import csv
import os
import random
import logging
from datetime import datetime
from collections import defaultdict, Counter

random.seed(42)
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')
logger = logging.getLogger('province_balance')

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

# 省份映射
PROVINCE_MAP = {
    '北京':'北京','上海':'上海','天津':'天津','重庆':'重庆',
    '广州':'广东','深圳':'广东','东莞':'广东','佛山':'广东','珠海':'广东','惠州':'广东',
    '中山':'广东','汕头':'广东','江门':'广东','湛江':'广东','肇庆':'广东','茂名':'广东','清远':'广东',
    '杭州':'浙江','宁波':'浙江','温州':'浙江','嘉兴':'浙江','绍兴':'浙江','湖州':'浙江','金华':'浙江','台州':'浙江','衢州':'浙江','丽水':'浙江',
    '南京':'江苏','苏州':'江苏','无锡':'江苏','常州':'江苏','南通':'江苏','徐州':'江苏','扬州':'江苏','镇江':'江苏','泰州':'江苏','盐城':'江苏','淮安':'江苏','连云港':'江苏',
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

# 市场参考 — 省份分布
MARKET_PROVINCE = {
    '广东': 19.36, '上海': 12.41, '北京': 9.39, '江苏': 7.18, '浙江': 6.92,
    '四川': 3.50, '湖北': 2.80, '重庆': 2.19, '安徽': 1.92, '湖南': 1.85,
    '陕西': 1.82, '河南': 1.52, '天津': 1.34, '山东': 1.23,
}
# 剩余百分比给其他所有省份
OTHER_PROVINCES_PCT = 100 - sum(MARKET_PROVINCE.values())

MARKET_TIER = {'T1': 0.389, 'T2': 0.357, 'T3': 0.254}

EXCLUDE_KW = ['实习', '实习生', 'intern', '兼职', '临时', '短期', '小时工', '暑假', '寒假']

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(BASE_DIR, '..', 'crawler', 'spider', 'data', 'csv')


def get_tier(city):
    if city in T1_CITIES: return 'T1'
    if city in T2_CITIES: return 'T2'
    return 'T3'


def get_province(city):
    return PROVINCE_MAP.get(city, '其他')


def main():
    logger.info('=' * 70)
    logger.info('  省份+梯队 双维度平衡重建')
    logger.info('=' * 70)

    conn = pymysql.connect(**DB_CONFIG)
    cur = conn.cursor()

    # 1. 读取全量数据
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

    # 2. 按省份和梯队分组
    by_province = defaultdict(list)
    for r in clean_rows:
        prov = get_province(r[13])
        by_province[prov].append(r)

    logger.info(f'  覆盖省份: {len(by_province)}')

    # 3. 计算目标数量
    # 我们先定目标总量为 50,000 (可根据数据量调整)
    TARGET_TOTAL = 50000

    province_targets = {}
    for prov, pct in MARKET_PROVINCE.items():
        province_targets[prov] = int(TARGET_TOTAL * pct / 100)
    # 其他省份
    other_provinces = [p for p in by_province if p not in MARKET_PROVINCE]
    other_total = int(TARGET_TOTAL * OTHER_PROVINCES_PCT / 100)
    # 将其他省份按现有数据比例分配
    other_existing = {p: len(by_province[p]) for p in other_provinces}
    other_sum = sum(other_existing.values())
    for p in other_provinces:
        if other_sum > 0:
            province_targets[p] = max(10, int(other_total * other_existing[p] / other_sum))

    logger.info(f'\n[2] 省份目标 ({TARGET_TOTAL:,} total):')
    for prov in sorted(province_targets.keys(), key=lambda p: -province_targets[p]):
        available = len(by_province.get(prov, []))
        logger.info(f'  {prov:8s}: target={province_targets[prov]:>6,} available={available:>6,}')

    # 4. 为每个省份选择数据, 同时保持梯队比例
    logger.info(f'\n[3] 双维度采样...')
    final_data = []
    tier_final = Counter()

    for prov, target in sorted(province_targets.items()):
        prov_rows = by_province.get(prov, [])
        if not prov_rows:
            continue

        # 按梯队分组
        t1_rows = [r for r in prov_rows if get_tier(r[13]) == 'T1']
        t2_rows = [r for r in prov_rows if get_tier(r[13]) == 'T2']
        t3_rows = [r for r in prov_rows if get_tier(r[13]) == 'T3']

        # 目标梯队数量
        target_t1 = min(len(t1_rows), int(target * MARKET_TIER['T1']))
        target_t2 = min(len(t2_rows), int(target * MARKET_TIER['T2']))
        target_t3 = target - target_t1 - target_t2
        target_t3 = min(target_t3, len(t3_rows))

        # 如果数据不够, 调整
        if target_t1 + target_t2 + target_t3 < target:
            # 从有剩余的梯队中补充
            extra_t1 = len(t1_rows) - target_t1
            extra_t2 = len(t2_rows) - target_t2
            extra_t3 = len(t3_rows) - target_t3
            shortage = target - target_t1 - target_t2 - target_t3
            # 优先补充到目标
            if extra_t1 > 0 and shortage > 0:
                add = min(extra_t1, shortage)
                target_t1 += add; shortage -= add
            if extra_t2 > 0 and shortage > 0:
                add = min(extra_t2, shortage)
                target_t2 += add; shortage -= add
            if extra_t3 > 0 and shortage > 0:
                add = min(extra_t3, shortage)
                target_t3 += add; shortage -= add

        # 采样
        if target_t1 > 0:
            random.shuffle(t1_rows)
            selected_t1 = t1_rows[:target_t1]
            # 确保城市多样性
            city_t1 = defaultdict(list)
            for r in selected_t1:
                city_t1[r[13]].append(r)
            # 最少每个城市保留一些
            final_data.extend(selected_t1)
            tier_final['T1'] += len(selected_t1)

        if target_t2 > 0:
            random.shuffle(t2_rows)
            # 确保每个T2城市最少有数据
            city_t2 = defaultdict(list)
            for r in t2_rows:
                city_t2[r[13]].append(r)
            selected_t2 = []
            min_per_city = max(1, target_t2 // max(1, len(city_t2)))
            for city, rows in city_t2.items():
                selected_t2.extend(rows[:min_per_city])
            # 如果还不够, 随机补充
            if len(selected_t2) < target_t2:
                remaining = [r for r in t2_rows if r not in selected_t2]
                random.shuffle(remaining)
                selected_t2.extend(remaining[:target_t2 - len(selected_t2)])
            selected_t2 = selected_t2[:target_t2]
            final_data.extend(selected_t2)
            tier_final['T2'] += len(selected_t2)

        if target_t3 > 0:
            random.shuffle(t3_rows)
            selected_t3 = t3_rows[:target_t3]
            final_data.extend(selected_t3)
            tier_final['T3'] += len(selected_t3)

    final_total = len(final_data)
    logger.info(f'\n  最终: {final_total:,} 条')

    # 5. 验证
    prov_final = Counter()
    city_final = Counter()
    for r in final_data:
        prov_final[get_province(r[13])] += 1
        city_final[r[13]] += 1

    logger.info(f'\n[4] 省份分布验证:')
    for prov in sorted(prov_final.keys(), key=lambda p: -prov_final[p]):
        pct = prov_final[prov] / final_total * 100
        target_pct = MARKET_PROVINCE.get(prov, 0)
        gap = pct - target_pct if target_pct else 0
        logger.info(f'  {prov:8s}: {prov_final[prov]:>6,} ({pct:.1f}%) target={target_pct:.1f}% gap={gap:+.1f}%')

    t1_final = sum(1 for r in final_data if get_tier(r[13]) == 'T1')
    t2_final = sum(1 for r in final_data if get_tier(r[13]) == 'T2')
    t3_final = sum(1 for r in final_data if get_tier(r[13]) == 'T3')
    logger.info(f'\n[5] 梯队分布验证:')
    logger.info(f'  T1: {t1_final:,} ({t1_final/final_total*100:.1f}%) target={MARKET_TIER["T1"]*100:.1f}%')
    logger.info(f'  T2: {t2_final:,} ({t2_final/final_total*100:.1f}%) target={MARKET_TIER["T2"]*100:.1f}%')
    logger.info(f'  T3: {t3_final:,} ({t3_final/final_total*100:.1f}%) target={MARKET_TIER["T3"]*100:.1f}%')

    # 6. 城市覆盖
    logger.info(f'\n[6] 城市覆盖: {len(city_final)} 个')

    # 7. 重建 employment_balanced
    logger.info(f'\n[7] 重建 employment_balanced...')
    cur.execute('DROP TABLE IF EXISTS employment_balanced')
    cur.execute('CREATE TABLE employment_balanced LIKE employment')
    conn.commit()

    BATCH = 2000
    cols = ['name','region','company','scale','min_salary','max_salary','avg_salary',
            'education','experience','label','skill','welfare','city','type',
            'industry_category','industry_sub','data_source','post_time','job_tags']
    cols_str = ','.join(cols)
    ph = ','.join(['%s']*len(cols))

    for i in range(0, len(final_data), BATCH):
        batch = final_data[i:i+BATCH]
        values = [tuple(r[1:]) for r in batch]
        cur.executemany(f'INSERT INTO employment_balanced ({cols_str}) VALUES ({ph})', values)
        conn.commit()
        if (i//BATCH) % 20 == 0:
            logger.info(f'    写入: {i+len(batch)}/{len(final_data)}')

    cur.execute('SELECT COUNT(*), COUNT(DISTINCT city) FROM employment_balanced')
    db_cnt, db_cities = cur.fetchone()
    logger.info(f'  employment_balanced: {db_cnt:,} rows, {db_cities} cities')

    # 8. 导出CSV
    logger.info(f'\n[8] 导出CSV...')
    csv_path = os.path.join(OUTPUT_DIR, 'final_balanced_data.csv')
    with open(csv_path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['job_name','job_place','job_company','job_scale','job_salary',
                     'job_education','job_experience','job_label','job_skill','job_welfare',
                     'city','type','industry_category','industry_sub','data_source'])
        for r in final_data:
            salary = f'{int(r[5]) if r[5] else 0}-{int(r[6]) if r[6] else 0}K'
            w.writerow([r[1],r[2],r[3],r[4],salary,r[8],r[9],r[10],r[11],r[12],r[13],r[14],r[15],r[16],r[17]])

    # 9. 生成报告
    report_path = os.path.join(OUTPUT_DIR, 'final_data_analysis_report.txt')
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write('=' * 70 + '\n')
        f.write('  省份+梯队 双维度平衡 — 最终数据报告\n')
        f.write('=' * 70 + '\n')
        f.write(f'  生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}\n')
        f.write(f'  数据来源: 100%真实招聘平台数据\n')
        f.write(f'  总数据量: {final_total:,} 条\n')
        f.write(f'  覆盖城市: {len(city_final)} 个\n\n')

        f.write('  省份分布:\n')
        for prov in sorted(prov_final.keys(), key=lambda p: -prov_final[p]):
            pct = prov_final[prov] / final_total * 100
            target = MARKET_PROVINCE.get(prov, 0)
            gap = pct - target if target else 0
            f.write(f'  {prov:8s}: {prov_final[prov]:>6,} ({pct:.1f}%) target={target:.1f}% gap={gap:+.1f}%\n')

        f.write(f'\n  城市梯队分布:\n')
        f.write(f'  T1-一线: {t1_final:>8,} ({t1_final/final_total*100:.1f}%) target={MARKET_TIER["T1"]*100:.1f}%\n')
        f.write(f'  T2-新一线: {t2_final:>8,} ({t2_final/final_total*100:.1f}%) target={MARKET_TIER["T2"]*100:.1f}%\n')
        f.write(f'  T3-其他: {t3_final:>8,} ({t3_final/final_total*100:.1f}%) target={MARKET_TIER["T3"]*100:.1f}%\n')

        f.write(f'\n  Top20 城市:\n')
        for city, cnt in city_final.most_common(20):
            f.write(f'  {city}: {cnt:,}\n')

    conn.close()
    logger.info(f'\nDone!')
    logger.info(f'  CSV: {csv_path}')
    logger.info(f'  Report: {report_path}')


if __name__ == '__main__':
    main()
