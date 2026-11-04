"""
智能导入脚本 — 合并所有CSV数据源 → 去重 → 清洗 → 导入MySQL
================================================================
- 只添加新数据，不删除现有数据
- 优先导入 T1/T2 城市数据
- 自动去重（name + company + city）
- 薪资解析与清洗
"""
import csv, os, re, json, logging, sys
from datetime import datetime
from collections import Counter
import pymysql

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')
logger = logging.getLogger('smart_import')

DB_CONFIG = {
    'host': '127.0.0.1', 'user': 'root', 'password': '',
    'database': 'db_spark_job_b', 'charset': 'utf8mb4',
}

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPIDER_DIR = os.path.join(BASE_DIR, '..', 'crawler', 'spider', 'data', 'csv')

# 城市梯队
T1_CITIES = {'北京', '上海', '深圳', '广州'}
T2_CITIES = {
    '杭州', '苏州', '成都', '武汉', '南京', '重庆', '天津',
    '西安', '长沙', '青岛', '郑州', '东莞', '宁波', '合肥',
    '佛山', '无锡', '厦门', '福州', '沈阳', '济南', '昆明', '大连',
}

# 排除关键词
EXCLUDE_NAMES = ['实习', '实习生', 'intern', '兼职', '临时', '短期', '小时工', '钟点工', '暑假', '寒假', '志愿者', '义工']

# CSV → DB 字段映射
CSV_TO_DB = {
    'job_name': 'name', 'job_place': 'region', 'job_company': 'company',
    'job_scale': 'scale', 'job_salary': 'salary_text',
    'job_education': 'education', 'job_experience': 'experience',
    'job_label': 'label', 'job_skill': 'skill', 'job_welfare': 'welfare',
    'city': 'city', 'type': 'type',
    'industry_category': 'industry_category', 'industry_sub': 'industry_sub',
    'data_source': 'data_source',
}

# 所有数据源
CSV_SOURCES = [
    't1_listener_jobs.csv', 't1_full_jobs.csv', 't2_full_jobs.csv',
    't1_jobs.csv', 'merged_all.csv', 'employment_backup.csv',
    'job_data.csv', 'job_data_full.csv', 'real_jobs_5000.csv',
    'real_jobs_5000_clean.csv', '51job_jobs.csv', '51job_dom_jobs.csv',
    'urgent_jobs_batch1.csv', 'medium_jobs_batch1.csv', 'batch3_cities.csv',
]


def parse_salary(salary_str):
    """解析薪资字符串 → (min, max, avg)"""
    if not salary_str:
        return None, None, None
    s = str(salary_str).strip()
    try:
        nums = re.findall(r'[\d.]+', s)
        if len(nums) >= 2:
            lo, hi = float(nums[0]), float(nums[1])
        elif len(nums) == 1:
            lo = hi = float(nums[0])
        else:
            return None, None, None

        # 单位检测
        if any(kw in s for kw in ['万/年', 'W/年']):
            lo, hi = lo * 10000 / 12, hi * 10000 / 12
        elif any(kw in s for kw in ['万/月', 'W/月']):
            lo, hi = lo * 10000, hi * 10000
        elif any(kw in s for kw in ['元/天', '/天']):
            lo, hi = lo * 22, hi * 22
        elif any(kw in s for kw in ['千/月']):
            lo, hi = lo * 1000, hi * 1000
        elif lo > 200 or hi > 200:
            pass  # 已是原始数值
        elif lo < 5 and hi < 10:
            lo, hi = lo * 10000, hi * 10000  # 万/月
        else:
            lo, hi = lo * 1000, hi * 1000  # K/月

        avg = (lo + hi) / 2
        return int(lo), int(hi), int(avg)
    except Exception:
        return None, None, None


def is_excluded(name):
    """检查是否包含排除关键词"""
    name_lower = name.lower()
    for kw in EXCLUDE_NAMES:
        if kw.lower() in name_lower:
            return True
    return False


def read_csv_safe(filepath):
    """安全读取CSV文件，返回标准化行列表"""
    if not os.path.isfile(filepath):
        return []
    rows = []
    encodings = ['utf-8-sig', 'utf-8', 'gbk', 'gb2312']
    for enc in encodings:
        try:
            with open(filepath, 'r', encoding=enc) as f:
                reader = csv.DictReader(f)
                for row in reader:
                    # 标准化
                    clean = {}
                    for csv_col, db_col in CSV_TO_DB.items():
                        val = row.get(csv_col, '')
                        if val is None:
                            val = ''
                        clean[db_col] = str(val).strip()
                    # 也检查 city 和 job_name 的别名
                    if not clean.get('city'):
                        clean['city'] = str(row.get('job_place', '')).strip()
                    if not clean.get('name'):
                        clean['name'] = str(row.get('jobName', '')).strip()
                    if not clean.get('company'):
                        clean['company'] = str(row.get('brandName', '') or row.get('job_company', '')).strip()
                    rows.append(clean)
            break
        except (UnicodeDecodeError, UnicodeError):
            continue
        except Exception as e:
            logger.debug(f'  Encoding {enc} failed for {os.path.basename(filepath)}: {e}')
            continue
    return rows


def get_existing_keys(conn):
    """获取数据库中已有的 (name, company, city) 集合"""
    cursor = conn.cursor()
    cursor.execute("SELECT name, company, city FROM employment WHERE name != '' AND company != '' AND city != ''")
    existing = set()
    for row in cursor.fetchall():
        existing.add((row[0].strip(), row[1].strip(), row[2].strip()))
    cursor.close()
    return existing


def main():
    logger.info('=' * 60)
    logger.info('  智能导入: 合并CSV → 去重 → 清洗 → MySQL')
    logger.info('=' * 60)

    # 1. 读取所有CSV
    all_rows = []
    source_stats = {}
    for src in CSV_SOURCES:
        path = os.path.join(SPIDER_DIR, src)
        rows = read_csv_safe(path)
        if rows:
            all_rows.extend(rows)
            source_stats[src] = len(rows)
            logger.info(f'  [CSV] {src}: {len(rows)} rows')

    logger.info(f'\n  总计原始数据: {len(all_rows)} 条 ({len(source_stats)} 个文件)')

    # 2. 过滤空数据 + 排除关键词
    valid = []
    excluded_count = 0
    empty_count = 0
    for row in all_rows:
        name = row.get('name', '')
        company = row.get('company', '')
        city = row.get('city', '')
        if not name or not company or not city:
            empty_count += 1
            continue
        if is_excluded(name):
            excluded_count += 1
            continue
        valid.append(row)

    logger.info(f'  过滤后: {len(valid)} 条 (排除{excluded_count}条实习/兼职, 跳过{empty_count}条空数据)')

    # 3. CSV内部去重 (name + company + city)
    seen = set()
    unique = []
    dup_count = 0
    for row in valid:
        key = (row['name'], row['company'], row['city'])
        if key not in seen:
            seen.add(key)
            unique.append(row)
        else:
            dup_count += 1
    logger.info(f'  CSV去重后: {len(unique)} 条 (移除{dup_count}条重复)')

    # 4. 城市梯队统计
    tier_count = Counter()
    for row in unique:
        city = row['city']
        if city in T1_CITIES:
            tier_count['T1'] += 1
        elif city in T2_CITIES:
            tier_count['T2'] += 1
        else:
            tier_count['T3'] += 1
    logger.info(f'  梯队分布: T1={tier_count["T1"]}, T2={tier_count["T2"]}, T3={tier_count["T3"]}')

    # 5. 连接MySQL
    conn = pymysql.connect(**DB_CONFIG)
    try:
        # 获取已有key
        existing_keys = get_existing_keys(conn)
        logger.info(f'\n  DB现有数据: {len(existing_keys)} 条唯一记录')

        # 统计DB中现有梯队
        cursor = conn.cursor()
        for tier_name, city_set in [('T1', T1_CITIES), ('T2', T2_CITIES)]:
            ph = ','.join(['%s'] * len(city_set))
            cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city IN ({ph})', list(city_set))
            cnt = cursor.fetchone()[0]
            logger.info(f'    DB {tier_name}: {cnt}')

        # 6. 筛选新数据
        new_rows = []
        for row in unique:
            key = (row['name'], row['company'], row['city'])
            if key not in existing_keys:
                new_rows.append(row)

        logger.info(f'\n  待导入新数据: {len(new_rows)} 条')

        new_tiers = Counter()
        for row in new_rows:
            city = row['city']
            if city in T1_CITIES:
                new_tiers['T1'] += 1
            elif city in T2_CITIES:
                new_tiers['T2'] += 1
            else:
                new_tiers['T3'] += 1
        logger.info(f'  新增梯队: T1={new_tiers["T1"]}, T2={new_tiers["T2"]}, T3={new_tiers["T3"]}')

        if not new_rows:
            logger.info('  无新数据需要导入!')
            return

        # 7. 批量导入
        BATCH = 500
        inserted = 0
        now = datetime.now().strftime('%Y-%m-%d')

        for i in range(0, len(new_rows), BATCH):
            batch = new_rows[i:i + BATCH]
            values = []
            for row in batch:
                min_s, max_s, avg_s = parse_salary(row.get('salary_text', ''))
                values.append((
                    row.get('name', ''),
                    row.get('region', row.get('city', '')),
                    row.get('company', ''),
                    row.get('scale', ''),
                    min_s or 0, max_s or 0, avg_s or 0,
                    row.get('education', ''),
                    row.get('experience', ''),
                    row.get('label', ''),
                    row.get('skill', ''),
                    row.get('welfare', ''),
                    row.get('city', ''),
                    row.get('type', ''),
                    row.get('industry_category', ''),
                    row.get('industry_sub', ''),
                    row.get('data_source', 'csv_import'),
                    now,
                    row.get('job_tags', ''),
                ))

            sql = """INSERT INTO employment
                (name, region, company, scale, min_salary, max_salary, avg_salary,
                 education, experience, label, skill, welfare, city, type,
                 industry_category, industry_sub, data_source, post_time, job_tags)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"""

            cursor.executemany(sql, values)
            conn.commit()
            inserted += len(values)
            logger.info(f'  已导入: {inserted}/{len(new_rows)} ({inserted*100//len(new_rows)}%)')

        # 8. 最终验证
        cursor.execute('SELECT COUNT(*) FROM employment')
        final_total = cursor.fetchone()[0]
        logger.info(f'\n{"=" * 60}')
        logger.info(f'  导入完成!')
        logger.info(f'  导入前: {len(existing_keys)} → 导入后: {final_total}')
        logger.info(f'  新增: {inserted} 条')
        logger.info(f'')

        for tier_name, city_set in [('T1-一线', T1_CITIES), ('T2-新一线', T2_CITIES)]:
            ph = ','.join(['%s'] * len(city_set))
            cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city IN ({ph})', list(city_set))
            cnt = cursor.fetchone()[0]
            pct = cnt / final_total * 100
            logger.info(f'  {tier_name}: {cnt} ({pct:.1f}%)')

        # T3
        t1t2 = T1_CITIES | T2_CITIES
        ph = ','.join(['%s'] * len(t1t2))
        cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city NOT IN ({ph}) OR city IS NULL', list(t1t2))
        t3_cnt = cursor.fetchone()[0]
        logger.info(f'  T3-其他: {t3_cnt} ({t3_cnt/final_total*100:.1f}%)')

    except Exception as e:
        logger.error(f'导入失败: {e}', exc_info=True)
        conn.rollback()
    finally:
        conn.close()

    logger.info('Done!')


if __name__ == '__main__':
    main()
