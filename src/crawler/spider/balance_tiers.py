"""
城市梯队数据平衡器 v2
======================
目标分布（市场真实）：
  T1（一线4城）: 38.9% → 保持全部 2,111 条
  T2（新一线22城）: 35.7% → 智能采样至 ~1,940 条
  T3（其他城市）: 25.4% → 每城最多 60 条
"""
import csv, os, logging, random
from collections import Counter, defaultdict

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

T1_CITIES = {'北京', '上海', '深圳', '广州'}
T2_CITIES = {
    '杭州', '苏州', '成都', '武汉', '南京', '重庆', '天津',
    '西安', '长沙', '青岛', '郑州', '东莞', '宁波', '合肥',
    '佛山', '无锡', '厦门', '福州', '沈阳', '济南', '昆明', '大连',
}

CSV_HEADERS = ['job_name','job_place','job_company','job_scale','job_salary',
    'job_education','job_experience','job_label','job_skill','job_welfare',
    'city','type','industry_category','industry_sub','data_source']

INPUT = os.path.join(SCRIPT_DIR, 'data', 'csv', 'merged_all.csv')
OUTPUT = os.path.join(SCRIPT_DIR, 'data', 'csv', 'balanced_data.csv')

# Target distribution
TARGET_T1 = 0.389
TARGET_T2 = 0.357
TARGET_T3 = 0.254
T3_CAP_PER_CITY = 80  # Slightly higher to bring T3 closer to 25.4%


def get_tier(city):
    if city in T1_CITIES: return 'T1'
    if city in T2_CITIES: return 'T2'
    return 'T3'


def main():
    random.seed(42)  # Reproducible sampling

    # Read
    rows = []
    with open(INPUT, 'r', encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            rows.append(r)
    logger.info(f'Input: {len(rows)} records')

    # Split by tier
    t1_rows, t2_rows, t3_rows = [], [], []
    for r in rows:
        tier = get_tier(r.get('city', '').strip())
        if tier == 'T1': t1_rows.append(r)
        elif tier == 'T2': t2_rows.append(r)
        else: t3_rows.append(r)

    # Keep ALL T1, sample T2/T3 to match market proportions
    t1_count = len(t1_rows)
    total_target = int(t1_count / TARGET_T1)  # Scale from T1
    t2_target = int(total_target * TARGET_T2)
    t3_target = int(total_target * TARGET_T3)

    logger.info(f'T1: {t1_count} (keep all)')
    logger.info(f'T2: {len(t2_rows)} → {t2_target} (intelligent sample)')
    logger.info(f'T3: {len(t3_rows)} → {t3_target} (per-city cap {T3_CAP_PER_CITY})')
    logger.info(f'Target total: {total_target}')

    # T2: sample to match target proportion
    if len(t2_rows) > t2_target:
        t2_by_city = defaultdict(list)
        for r in t2_rows:
            t2_by_city[r.get('city', '').strip()].append(r)
        t2_sampled = []
        per_city = max(30, t2_target // len(t2_by_city))
        for city, city_rows in t2_by_city.items():
            seen = set()
            city_sample = []
            for r in city_rows:
                key = (r.get('job_company', ''), r.get('type', ''))
                if key not in seen:
                    seen.add(key)
                    city_sample.append(r)
                if len(city_sample) >= per_city:
                    break
            t2_sampled.extend(city_sample[:per_city])
        if len(t2_sampled) > t2_target:
            t2_sampled = random.sample(t2_sampled, t2_target)
        t2_rows = t2_sampled

    # T3: per-city cap with diversity
    t3_by_city = defaultdict(list)
    for r in t3_rows:
        t3_by_city[r.get('city', '').strip()].append(r)

    t3_sampled = []
    for city, city_rows in t3_by_city.items():
        seen = set()
        city_sample = []
        for r in city_rows:
            key = (r.get('job_company', ''), r.get('type', ''))
            if key not in seen:
                seen.add(key)
                city_sample.append(r)
            if len(city_sample) >= T3_CAP_PER_CITY:
                break
        t3_sampled.extend(city_sample)

    # If T3 still over target, trim
    if len(t3_sampled) > t3_target:
        t3_sampled = random.sample(t3_sampled, t3_target)

    # Combine
    balanced = t1_rows + t2_rows + t3_sampled
    total = len(balanced)
    t1_final = len(t1_rows)
    t2_final = len(t2_rows)
    t3_final = len(t3_sampled)

    logger.info(f'\n{"="*60}')
    logger.info(f'  平衡后数据分布')
    logger.info(f'{"="*60}')
    logger.info(f'  {"梯队":<15} {"数量":>8} {"占比":>8} {"市场目标":>8} {"状态":>8}')
    logger.info(f'  {"-"*50}')

    for tier, count, target in [('T1', t1_final, 38.9),
                                  ('T2', t2_final, 35.7),
                                  ('T3', t3_final, 25.4)]:
        pct = count / total * 100
        status = '[OK]' if abs(pct - target) < 3 else ('△' if abs(pct - target) < 8 else '[ERR]')
        logger.info(f'  {tier:<15} {count:>8,} {pct:>7.1f}% {target:>7.1f}% {status:>8}')

    # Save
    with open(OUTPUT, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        writer.writeheader()
        writer.writerows(balanced)
    logger.info(f'\n  已保存: {OUTPUT} ({total:,} 条)')
    logger.info(f'  原始 → 平衡: {len(rows):,} → {total:,} 条')

    # City details
    city_count = Counter(r.get('city', '') for r in balanced)
    logger.info(f'\n  T1 城市详情:')
    for c in sorted(T1_CITIES):
        logger.info(f'    {c}: {city_count.get(c, 0)}')
    logger.info(f'  T2 城市详情:')
    for c, n in sorted(city_count.items(), key=lambda x: -x[1]):
        if c in T2_CITIES:
            logger.info(f'    {c}: {n}')

    return balanced


if __name__ == '__main__':
    main()
