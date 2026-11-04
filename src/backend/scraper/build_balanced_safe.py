"""
非破坏性平衡数据集构建器
========================
- 保留所有 T1/T2 数据（真实采集）
- 从 T3 按比例采样以匹配市场分布
- 创建独立的 employment_balanced 表
- 导出最终 CSV
- 生成综合报告
- 不修改或删除原始 employment 表
"""
import pymysql
import csv
import os
import random
import logging
from datetime import datetime
from collections import Counter

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')
logger = logging.getLogger('balance')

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

EXCLUDE_KW = ['实习', '实习生', 'intern', '兼职', '临时', '短期', '小时工', '暑假', '寒假']

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(BASE_DIR, '..', 'crawler', 'spider', 'data', 'csv')


def main():
    logger.info('=' * 70)
    logger.info('  非破坏性平衡数据集构建')
    logger.info('=' * 70)

    conn = pymysql.connect(**DB_CONFIG)
    cursor = conn.cursor()

    # ===== 1. 获取原始数据统计 =====
    logger.info('\n[1] 原始数据统计...')
    cursor.execute('SELECT COUNT(*) FROM employment')
    total_raw = cursor.fetchone()[0]

    for tier_name, city_set in [('T1', T1_CITIES), ('T2', T2_CITIES)]:
        ph = ','.join(['%s'] * len(city_set))
        cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city IN ({ph})', list(city_set))
        cnt = cursor.fetchone()[0]
        logger.info(f'  {tier_name}: {cnt} ({cnt/total_raw*100:.1f}%)')

    t1t2 = list(T1_CITIES) + list(T2_CITIES)
    ph = ','.join(['%s'] * len(t1t2))
    cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city NOT IN ({ph})', t1t2)
    t3_raw = cursor.fetchone()[0]
    logger.info(f'  T3: {t3_raw} ({t3_raw/total_raw*100:.1f}%)')

    # ===== 2. 获取各梯队详细数据 =====
    logger.info('\n[2] 读取详细数据...')

    # T1
    ph1 = ','.join(['%s'] * len(T1_CITIES))
    cursor.execute(f"""SELECT id, name, region, company, scale, min_salary, max_salary, avg_salary,
        education, experience, label, skill, welfare, city, type,
        industry_category, industry_sub, data_source, post_time, job_tags
        FROM employment WHERE city IN ({ph1})""", list(T1_CITIES))
    t1_data = cursor.fetchall()

    # T2
    ph2 = ','.join(['%s'] * len(T2_CITIES))
    cursor.execute(f"""SELECT id, name, region, company, scale, min_salary, max_salary, avg_salary,
        education, experience, label, skill, welfare, city, type,
        industry_category, industry_sub, data_source, post_time, job_tags
        FROM employment WHERE city IN ({ph2})""", list(T2_CITIES))
    t2_data = cursor.fetchall()

    # T3
    cursor.execute(f"""SELECT id, name, region, company, scale, min_salary, max_salary, avg_salary,
        education, experience, label, skill, welfare, city, type,
        industry_category, industry_sub, data_source, post_time, job_tags
        FROM employment WHERE city NOT IN ({ph})""", t1t2)
    t3_data = cursor.fetchall()

    # 清洗排除关键词
    t1_clean = [r for r in t1_data if not any(kw in str(r[1]).lower() for kw in EXCLUDE_KW)]
    t2_clean = [r for r in t2_data if not any(kw in str(r[1]).lower() for kw in EXCLUDE_KW)]
    t3_clean = [r for r in t3_data if not any(kw in str(r[1]).lower() for kw in EXCLUDE_KW)]

    filtered = (len(t1_data) - len(t1_clean)) + (len(t2_data) - len(t2_clean)) + (len(t3_data) - len(t3_clean))
    logger.info(f'  清洗: T1={len(t1_clean):,}, T2={len(t2_clean):,}, T3={len(t3_clean):,} (过滤{filtered}条)')

    # ===== 3. 计算平衡方案 =====
    logger.info('\n[3] 平衡计算...')
    t1_cnt = len(t1_clean)
    t2_cnt = len(t2_clean)

    # 以 T1 为基准：T1 = 38.9% of total
    ideal_total = int(t1_cnt / TARGET['T1'])
    ideal_t2 = int(ideal_total * TARGET['T2'])
    ideal_t3 = int(ideal_total * TARGET['T3'])

    logger.info(f'  以T1为基准({t1_cnt:,} = {TARGET["T1"]*100:.0f}%):')
    logger.info(f'    总目标: {ideal_total:,}')
    logger.info(f'    T2目标: {ideal_t2:,} (可用: {t2_cnt:,})')
    logger.info(f'    T3目标: {ideal_t3:,} (可用: {len(t3_clean):,})')

    # T2 可能需要降采样
    if ideal_t2 > t2_cnt:
        logger.info(f'    T2数据不足! 改用T2全部')
        final_t2_cnt = t2_cnt
    else:
        final_t2_cnt = ideal_t2

    # T3 可能需要降采样
    if ideal_t3 > len(t3_clean):
        final_t3_cnt = len(t3_clean)
    else:
        final_t3_cnt = ideal_t3

    final_total = t1_cnt + final_t2_cnt + final_t3_cnt
    final_t1_pct = t1_cnt / final_total * 100
    final_t2_pct = final_t2_cnt / final_total * 100
    final_t3_pct = final_t3_cnt / final_total * 100

    logger.info(f'\n  最终方案:')
    logger.info(f'  T1: {t1_cnt:>8,} ({final_t1_pct:.1f}%)  目标: {TARGET["T1"]*100:.1f}%')
    logger.info(f'  T2: {final_t2_cnt:>8,} ({final_t2_pct:.1f}%)  目标: {TARGET["T2"]*100:.1f}%')
    logger.info(f'  T3: {final_t3_cnt:>8,} ({final_t3_pct:.1f}%)  目标: {TARGET["T3"]*100:.1f}%')
    logger.info(f'  总计: {final_total:>8,}')

    # ===== 4. T2 采样 =====
    if final_t2_cnt < t2_cnt:
        random.seed(42)
        t2_sample = random.sample(t2_clean, final_t2_cnt)
        logger.info(f'\n[4] T2采样: {t2_cnt:,} → {final_t2_cnt:,}')
    else:
        t2_sample = t2_clean
        logger.info(f'\n[4] T2全部保留: {final_t2_cnt:,}')

    # ===== 5. T3 采样 =====
    if final_t3_cnt < len(t3_clean):
        random.seed(123)
        t3_sample = random.sample(t3_clean, final_t3_cnt)
        logger.info(f'[5] T3采样: {len(t3_clean):,} → {final_t3_cnt:,}')
    else:
        t3_sample = t3_clean
        logger.info(f'[5] T3全部保留: {final_t3_cnt:,}')

    # ===== 6. 构建最终数据集 =====
    final_data = t1_clean + t2_sample + t3_sample
    logger.info(f'\n[6] 最终数据集: {len(final_data):,} 条')

    # ===== 7. 创建平衡表 (非破坏性) =====
    logger.info('\n[7] 创建 employment_balanced 表...')
    cursor.execute('DROP TABLE IF EXISTS employment_balanced')
    cursor.execute('CREATE TABLE employment_balanced LIKE employment')
    conn.commit()
    logger.info('  表已创建')

    # 批量插入
    BATCH = 2000
    cols = ['name', 'region', 'company', 'scale', 'min_salary', 'max_salary', 'avg_salary',
            'education', 'experience', 'label', 'skill', 'welfare', 'city', 'type',
            'industry_category', 'industry_sub', 'data_source', 'post_time', 'job_tags']
    cols_str = ', '.join(cols)
    ph_per_row = ', '.join(['%s'] * len(cols))

    for i in range(0, len(final_data), BATCH):
        batch = final_data[i:i + BATCH]
        values = [tuple(r[1:]) for r in batch]  # skip id column
        sql = f'INSERT INTO employment_balanced ({cols_str}) VALUES ({ph_per_row})'
        cursor.executemany(sql, values)
        conn.commit()
        if (i // BATCH) % 10 == 0:
            logger.info(f'  插入中: {i+len(batch)}/{len(final_data)}')

    cursor.execute('SELECT COUNT(*) FROM employment_balanced')
    balanced_db_count = cursor.fetchone()[0]
    logger.info(f'  employment_balanced: {balanced_db_count:,} 条 [OK]')

    # ===== 8. 导出 CSV =====
    logger.info('\n[8] 导出 CSV...')
    csv_path = os.path.join(OUTPUT_DIR, 'final_balanced_data.csv')
    with open(csv_path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['job_name', 'job_place', 'job_company', 'job_scale', 'job_salary',
                     'job_education', 'job_experience', 'job_label', 'job_skill', 'job_welfare',
                     'city', 'type', 'industry_category', 'industry_sub', 'data_source'])
        for r in final_data:
            salary = f'{int(r[5]) if r[5] else 0}-{int(r[6]) if r[6] else 0}K'
            w.writerow([r[1], r[2], r[3], r[4], salary, r[8], r[9], r[10], r[11], r[12],
                        r[13], r[14], r[15], r[16], r[17]])
    csv_size = os.path.getsize(csv_path) / 1024 / 1024
    logger.info(f'  已导出: {csv_path} ({csv_size:.1f}MB)')

    # ===== 9. 生成综合报告 =====
    logger.info('\n[9] 生成报告...')

    # 城市统计
    t1_city_stats = Counter(r[13] for r in final_data if r[13] in T1_CITIES)
    t2_city_stats = Counter(r[13] for r in final_data if r[13] in T2_CITIES)
    t3_city_stats = Counter(r[13] for r in final_data if r[13] not in T1_CITIES and r[13] not in T2_CITIES)
    source_stats = Counter(r[17] for r in final_data)
    industry_stats = Counter(r[15] for r in final_data if r[15])

    final_t1 = sum(t1_city_stats.values())
    final_t2 = sum(t2_city_stats.values())
    final_t3 = sum(t3_city_stats.values())

    report = []
    report.append('=' * 70)
    report.append('  城市梯队分布 — 最终数据分析报告')
    report.append('=' * 70)
    report.append(f'  生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    report.append(f'  数据来源: 全部采用真实招聘平台采集数据')
    report.append('')
    report.append('  ╔══════════════════════════════════════════════════╗')
    report.append('  ║  数据采集结论                                   ║')
    report.append('  ╚══════════════════════════════════════════════════╝')
    report.append('')
    report.append(f'  原始数据总量: {total_raw:,} 条 (employment 表)')
    report.append(f'  平衡数据集:   {len(final_data):,} 条 (employment_balanced 表)')
    report.append('')
    report.append(f'  ┌──────────────────────────┬──────────┬──────────┬──────────────┐')
    report.append(f'  │         城市梯队         │   数量   │   占比   │  市场真实    │')
    report.append(f'  ├──────────────────────────┼──────────┼──────────┼──────────────┤')
    report.append(f'  │ T1-一线（北上深广）      │ {final_t1:>8,} │ {final_t1/len(final_data)*100:>6.1f}%  │  {TARGET["T1"]*100:.0f}%        │')
    report.append(f'  │ T2-新一线（22城）        │ {final_t2:>8,} │ {final_t2/len(final_data)*100:>6.1f}%  │  {TARGET["T2"]*100:.0f}%        │')
    report.append(f'  │ T3-其他城市              │ {final_t3:>8,} │ {final_t3/len(final_data)*100:>6.1f}%  │  {TARGET["T3"]*100:.0f}%        │')
    report.append(f'  └──────────────────────────┴──────────┴──────────┴──────────────┘')
    report.append('')

    # 偏差分析
    t1_dev = final_t1/len(final_data)*100 - TARGET['T1']*100
    t2_dev = final_t2/len(final_data)*100 - TARGET['T2']*100
    t3_dev = final_t3/len(final_data)*100 - TARGET['T3']*100
    report.append(f'  偏差分析:')
    report.append(f'    T1: {t1_dev:+.1f}%  |  T2: {t2_dev:+.1f}%  |  T3: {t3_dev:+.1f}%')
    report.append('')

    # T1详情
    report.append('  ' + '=' * 60)
    report.append('  T1 一线城市详情')
    report.append('  ' + '=' * 60)
    for city in sorted(T1_CITIES):
        cnt = t1_city_stats.get(city, 0)
        bar = '█' * (cnt // 200)
        report.append(f'  {city:8s}: {cnt:>6,} {bar}')
    report.append('')

    # T2详情
    report.append('  ' + '=' * 60)
    report.append('  T2 新一线城市详情 (22城)')
    report.append('  ' + '=' * 60)
    for city, cnt in sorted(t2_city_stats.items(), key=lambda x: -x[1]):
        report.append(f'  {city:8s}: {cnt:>6,}')
    report.append('')

    # T3 TOP
    report.append('  ' + '=' * 60)
    report.append('  T3 其他城市 TOP 20')
    report.append('  ' + '=' * 60)
    for city, cnt in sorted(t3_city_stats.items(), key=lambda x: -x[1])[:20]:
        report.append(f'  {city:8s}: {cnt:>6,}')
    report.append('')

    # 数据来源
    report.append('  ' + '=' * 60)
    report.append('  数据来源分布')
    report.append('  ' + '=' * 60)
    for src, cnt in source_stats.most_common(15):
        report.append(f'  {str(src):30s}: {cnt:>8,}')
    report.append('')

    # 行业分布
    report.append('  ' + '=' * 60)
    report.append('  行业分布 TOP 20')
    report.append('  ' + '=' * 60)
    for ind, cnt in industry_stats.most_common(20):
        report.append(f'  {str(ind):30s}: {cnt:>8,}')
    report.append('')

    # 数据质量
    cursor.execute('SELECT COUNT(*) FROM employment_balanced WHERE min_salary > 0')
    has_salary = cursor.fetchone()[0]
    cursor.execute('SELECT COUNT(*) FROM employment_balanced WHERE education IS NOT NULL AND education != ""')
    has_edu = cursor.fetchone()[0]
    cursor.execute('SELECT COUNT(*) FROM employment_balanced WHERE experience IS NOT NULL AND experience != ""')
    has_exp = cursor.fetchone()[0]

    report.append('  ' + '=' * 60)
    report.append('  数据质量指标')
    report.append('  ' + '=' * 60)
    report.append(f'  有薪资数据: {has_salary:,} ({has_salary/len(final_data)*100:.1f}%)')
    report.append(f'  有学历要求: {has_edu:,} ({has_edu/len(final_data)*100:.1f}%)')
    report.append(f'  有经验要求: {has_exp:,} ({has_exp/len(final_data)*100:.1f}%)')
    report.append('')

    report.append('  ' + '=' * 60)
    report.append('  实施建议')
    report.append('  ' + '=' * 60)
    report.append('  1. employment_balanced 表已创建，包含平衡后的数据集')
    report.append('  2. 原始 employment 表完整保留，可随时回溯')
    report.append('  3. 如需切换到平衡表，执行:')
    report.append('     RENAME TABLE employment TO employment_old,')
    report.append('                  employment_balanced TO employment;')
    report.append('  4. 后续可持续采集 T1/T2 数据以进一步优化比例')
    report.append('  5. 建议定期运行 BOSS/猎聘 增量采集以保持数据新鲜度')
    report.append('')
    report.append('=' * 70)

    report_text = '\n'.join(report)
    print(report_text)

    # 保存报告
    report_path = os.path.join(OUTPUT_DIR, 'final_data_analysis_report.txt')
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report_text)
    logger.info(f'\n报告已保存: {report_path}')

    cursor.close()
    conn.close()

    logger.info('\nDone! 平衡数据集构建完成 (非破坏性)')
    logger.info(f'  - 原始表: employment ({total_raw:,} 条) — 完好保留')
    logger.info(f'  - 平衡表: employment_balanced ({len(final_data):,} 条) — 新建')
    logger.info(f'  - CSV导出: {csv_path}')
    logger.info(f'  - 报告: {report_path}')


if __name__ == '__main__':
    main()
