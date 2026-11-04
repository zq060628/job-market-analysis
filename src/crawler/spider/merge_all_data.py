"""
全量数据合并 & 城市梯队分析
===========================
合并所有采集数据源 → 去重 → 质量检查 → 城市梯队分布

数据源:
  1. t1_listener_jobs.csv - T1 监听采集
  2. t2_full_jobs.csv - T2 扩展采集
  3. t1_jobs.csv - 早期采集数据
  4. job_data.csv - 早期原始采集
  5. targeted_jobs.csv 系列 - 定向采集

输出:
  merged_all.csv - 合并去重后的完整数据
  city_tier_report.txt - 城市梯队分布报告
"""
import csv, os, json, logging
from collections import Counter

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# 城市梯队定义
T1_CITIES = {'北京', '上海', '深圳', '广州'}
T2_CITIES = {
    '杭州', '苏州', '成都', '武汉', '南京', '重庆', '天津',
    '西安', '长沙', '青岛', '郑州', '东莞', '宁波', '合肥',
    '佛山', '无锡', '厦门', '福州', '沈阳', '济南', '昆明', '大连',
}

CSV_HEADERS = [
    'job_name', 'job_place', 'job_company', 'job_scale', 'job_salary',
    'job_education', 'job_experience', 'job_label', 'job_skill', 'job_welfare',
    'city', 'type', 'industry_category', 'industry_sub', 'data_source'
]


def read_csv_safe(filepath):
    """安全读取 CSV"""
    if not os.path.isfile(filepath):
        return []
    rows = []
    try:
        with open(filepath, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # 标准化字段名
                clean_row = {}
                for k in CSV_HEADERS:
                    clean_row[k] = row.get(k, '')
                rows.append(clean_row)
    except Exception as e:
        logger.warning(f'Error reading {filepath}: {e}')
        # Try with different encoding
        try:
            with open(filepath, 'r', encoding='gbk') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    clean_row = {}
                    for k in CSV_HEADERS:
                        clean_row[k] = row.get(k, '')
                    rows.append(clean_row)
        except:
            pass
    return rows


def get_city_tier(city_name):
    """判断城市梯队"""
    if city_name in T1_CITIES:
        return 'T1-一线'
    elif city_name in T2_CITIES:
        return 'T2-新一线'
    else:
        return 'T3-其他'


def main():
    # 所有数据源
    sources = [
        't1_listener_jobs.csv',
        't1_full_jobs.csv',
        't2_full_jobs.csv',
        't1_jobs.csv',
        'job_data.csv',
        'targeted_jobs.csv',
        'targeted_hybrid_jobs.csv',
        '51job_jobs.csv',
        '51job_dom_jobs.csv',
        'urgent_jobs_batch1.csv',
        'medium_jobs_batch1.csv',
        'batch3_cities.csv',
        'real_jobs_5000.csv',
        'test_hybrid.csv',
    ]

    all_rows = []
    source_stats = {}

    for src in sources:
        path = os.path.join(SCRIPT_DIR, src)
        if not os.path.isfile(path):
            path = os.path.join(SCRIPT_DIR, 'data', 'csv', src)
        rows = read_csv_safe(path)
        if rows:
            all_rows.extend(rows)
            source_stats[src] = len(rows)
            logger.info(f'{src}: {len(rows)} rows')

    logger.info(f'Total raw: {len(all_rows)} from {len(source_stats)} sources')

    # 去重: job_name + job_company + city
    seen = set()
    unique_rows = []
    dup_count = 0

    for row in all_rows:
        name = row.get('job_name', '').strip()
        company = row.get('job_company', '').strip()
        city = row.get('city', '').strip()

        if not name or not company or not city:
            continue

        key = (name, company, city)
        if key not in seen:
            seen.add(key)
            unique_rows.append(row)
        else:
            dup_count += 1

    logger.info(f'After dedup: {len(unique_rows)} unique (removed {dup_count} duplicates)')
    logger.info(f'Dedup rate: {len(unique_rows)/len(all_rows)*100:.1f}%')

    # 城市梯队统计
    tier_stats = Counter()
    city_stats = Counter()
    for row in unique_rows:
        city = row.get('city', '').strip()
        tier = get_city_tier(city)
        tier_stats[tier] += 1
        city_stats[city] += 1

    total = len(unique_rows)

    print(f'\n{"="*60}')
    print(f'  城市梯队分布报告')
    print(f'{"="*60}')
    print(f'  总计: {total:,} 条去重数据')
    print(f'')
    print(f'  {"城市梯队":<20s} {"数量":>8s} {"占比":>8s} {"市场真实":>8s} {"差距":>8s}')
    print(f'  {"-"*52}')

    # 市场真实参考值
    market_ref = {'T1-一线': 38.9, 'T2-新一线': 35.7, 'T3-其他': 25.4}

    for tier in ['T1-一线', 'T2-新一线', 'T3-其他']:
        count = tier_stats.get(tier, 0)
        pct = count / total * 100
        market_pct = market_ref.get(tier, 0)
        gap = market_pct - pct
        gap_str = f'{gap:+.1f}%'
        print(f'  {tier:<20s} {count:>8,} {pct:>7.1f}% {market_pct:>7.1f}% {gap_str:>8s}')

    print(f'{"="*60}')
    print(f'')
    print(f'  T1 城市详情:')
    for city in sorted(T1_CITIES):
        count = city_stats.get(city, 0)
        print(f'    {city}: {count:,} 条')

    print(f'')
    print(f'  T2 城市详情 (TOP 22):')
    t2_in_data = {c: n for c, n in city_stats.items() if c in T2_CITIES}
    for city, count in sorted(t2_in_data.items(), key=lambda x: -x[1])[:22]:
        print(f'    {city}: {count:,} 条')

    print(f'')
    print(f'  T3 其他城市 (TOP 15):')
    t3_in_data = {c: n for c, n in city_stats.items()
                  if c not in T1_CITIES and c not in T2_CITIES}
    for city, count in sorted(t3_in_data.items(), key=lambda x: -x[1])[:15]:
        print(f'    {city}: {count:,} 条')

    # 保存合并后的数据
    output = os.path.join(SCRIPT_DIR, 'merged_all.csv')
    with open(output, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        writer.writeheader()
        writer.writerows(unique_rows)
    logger.info(f'\nMerged data saved to {output} ({len(unique_rows):,} rows)')

    # 保存报告
    report = os.path.join(SCRIPT_DIR, 'city_tier_report.txt')
    with open(report, 'w', encoding='utf-8') as f:
        f.write(f'城市梯队分布报告\n')
        f.write(f'{"="*60}\n')
        f.write(f'总计: {total:,} 条\n\n')
        f.write(f'{"城市梯队":<20s} {"数量":>8s} {"占比":>8s} {"市场真实":>8s}\n')
        for tier in ['T1-一线', 'T2-新一线', 'T3-其他']:
            count = tier_stats.get(tier, 0)
            pct = count / total * 100
            f.write(f'{tier:<20s} {count:>8,} {pct:>7.1f}% {market_ref.get(tier,0):>7.1f}%\n')

    logger.info(f'Report saved to {report}')

    # 行业分布
    industry_stats = Counter(r.get('industry_category', '') for r in unique_rows if r.get('industry_category'))
    if industry_stats:
        logger.info(f'\nTop industries:')
        for ind, cnt in industry_stats.most_common(10):
            logger.info(f'  {ind}: {cnt}')

    return unique_rows


if __name__ == '__main__':
    main()
