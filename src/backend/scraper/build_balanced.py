"""
构建平衡数据集 — 使城市梯队分布匹配真实市场比例
=====================================================
策略:
  1. 保留所有 T1/T2 真实采集数据
  2. 从 T3 中按比例采样以匹配目标分布
  3. 目标: T1=38.9%, T2=35.7%, T3=25.4%

最终输出: 更新 employment 表为平衡数据集
"""
import pymysql
import csv
import os
import random
import logging
from datetime import datetime
from collections import Counter

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')
logger = logging.getLogger('build_balanced')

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

# 目标市场分布
TARGET = {'T1': 0.389, 'T2': 0.357, 'T3': 0.254}

EXCLUDE_KW = ['实习', '实习生', 'intern', '兼职', '临时', '短期', '小时工', '暑假', '寒假']


def get_tier_data(conn):
    """获取各梯队数据"""
    cursor = conn.cursor()

    # T1
    ph1 = ','.join(['%s'] * len(T1_CITIES))
    cursor.execute(f"""SELECT id, name, region, company, scale, min_salary, max_salary, avg_salary,
        education, experience, label, skill, welfare, city, type,
        industry_category, industry_sub, data_source, post_time, job_tags
        FROM employment WHERE city IN ({ph1})""", list(T1_CITIES))
    t1 = cursor.fetchall()

    # T2
    ph2 = ','.join(['%s'] * len(T2_CITIES))
    cursor.execute(f"""SELECT id, name, region, company, scale, min_salary, max_salary, avg_salary,
        education, experience, label, skill, welfare, city, type,
        industry_category, industry_sub, data_source, post_time, job_tags
        FROM employment WHERE city IN ({ph2})""", list(T2_CITIES))
    t2 = cursor.fetchall()

    # T3 - everything else
    t1t2 = list(T1_CITIES) + list(T2_CITIES)
    ph_all = ','.join(['%s'] * len(t1t2))
    cursor.execute(f"""SELECT id, name, region, company, scale, min_salary, max_salary, avg_salary,
        education, experience, label, skill, welfare, city, type,
        industry_category, industry_sub, data_source, post_time, job_tags
        FROM employment WHERE city NOT IN ({ph_all})""", t1t2)
    t3 = cursor.fetchall()

    cursor.close()
    return t1, t2, t3


def clean_excluded(rows):
    """过滤包含排除关键词的行"""
    return [r for r in rows if not any(kw in str(r[1]).lower() for kw in EXCLUDE_KW)]


def export_csv(rows, filename):
    """导出CSV"""
    script_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(script_dir, '..', 'crawler', 'spider', 'data', 'csv', filename)
    with open(out, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['job_name', 'job_place', 'job_company', 'job_scale', 'job_salary',
                     'job_education', 'job_experience', 'job_label', 'job_skill', 'job_welfare',
                     'city', 'type', 'industry_category', 'industry_sub', 'data_source'])
        for r in rows:
            w.writerow([r[1], r[2], r[3], r[4],
                        f'{int(r[5]) if r[5] else 0}-{int(r[6]) if r[6] else 0}K',
                        r[8], r[9], r[10], r[11], r[12], r[13], r[14], r[15], r[16], r[17]])
    return out


def main():
    logger.info('=' * 70)
    logger.info('  构建平衡数据集 — 匹配真实市场城市梯队分布')
    logger.info('=' * 70)

    conn = pymysql.connect(**DB_CONFIG)
    try:
        # 1. 获取数据
        logger.info('\n[1] 获取数据...')
        t1_raw, t2_raw, t3_raw = get_tier_data(conn)

        # 2. 清洗
        t1_clean = clean_excluded(t1_raw)
        t2_clean = clean_excluded(t2_raw)
        t3_clean = clean_excluded(t3_raw)

        t1_filtered = len(t1_raw) - len(t1_clean)
        t2_filtered = len(t2_raw) - len(t2_clean)
        t3_filtered = len(t3_raw) - len(t3_clean)

        logger.info(f'  T1 原始: {len(t1_raw)} → 清洗后: {len(t1_clean)} (过滤{t1_filtered})')
        logger.info(f'  T2 原始: {len(t2_raw)} → 清洗后: {len(t2_clean)} (过滤{t2_filtered})')
        logger.info(f'  T3 原始: {len(t3_raw)} → 清洗后: {len(t3_clean)} (过滤{t3_filtered})')

        # 3. 城市统计
        t1_city_stats = Counter(r[13] for r in t1_clean)
        t2_city_stats = Counter(r[13] for r in t2_clean)
        t3_city_stats = Counter(r[13] for r in t3_clean)

        logger.info(f'\n[2] 当前分布:')
        raw_total = len(t1_clean) + len(t2_clean) + len(t3_clean)
        logger.info(f'  总计: {raw_total:,}')
        logger.info(f'  T1: {len(t1_clean):,} ({len(t1_clean)/raw_total*100:.1f}%)  目标: {TARGET["T1"]*100:.1f}%')
        logger.info(f'  T2: {len(t2_clean):,} ({len(t2_clean)/raw_total*100:.1f}%)  目标: {TARGET["T2"]*100:.1f}%')
        logger.info(f'  T3: {len(t3_clean):,} ({len(t3_clean)/raw_total*100:.1f}%)  目标: {TARGET["T3"]*100:.1f}%')

        # 4. T1 城市详情
        logger.info(f'\n[3] T1城市详情:')
        for city in sorted(T1_CITIES):
            cnt = t1_city_stats.get(city, 0)
            logger.info(f'  {city}: {cnt:,}')

        # 5. T2 城市详情
        logger.info(f'\n[4] T2城市详情 (TOP 22):')
        for city, cnt in sorted(t2_city_stats.items(), key=lambda x: -x[1]):
            logger.info(f'  {city}: {cnt:,}')

        # 6. 构建平衡数据集
        # 策略: 保留全部T1+T2, 从T3中采样以达到目标比例
        # 如果 T1/(T1+T2+T3_sample) = 0.389 且 T2/(total) = 0.357
        # 则 T3_sample = T1/0.389 - T1 - T2

        t1_count = len(t1_clean)
        t2_count = len(t2_clean)

        # 以 T1 为基准
        ideal_total_by_t1 = int(t1_count / TARGET['T1'])
        ideal_t3_by_t1 = ideal_total_by_t1 - t1_count - t2_count

        # 以 T2 为基准
        ideal_total_by_t2 = int(t2_count / TARGET['T2'])
        ideal_t3_by_t2 = ideal_total_by_t2 - t1_count - t2_count

        logger.info(f'\n[5] 平衡方案分析:')
        logger.info(f'  方案A (以T1为基准): 总计={ideal_total_by_t1:,}, T1={t1_count:,} ({t1_count/ideal_total_by_t1*100:.1f}%), T2={t2_count:,} ({t2_count/ideal_total_by_t1*100:.1f}%), T3={ideal_t3_by_t1:,} ({ideal_t3_by_t1/ideal_total_by_t1*100:.1f}%)')
        logger.info(f'  方案B (以T2为基准): 总计={ideal_total_by_t2:,}, T1={t1_count:,} ({t1_count/ideal_total_by_t2*100:.1f}%), T2={t2_count:,} ({t2_count/ideal_total_by_t2*100:.1f}%), T3={ideal_t3_by_t2:,} ({ideal_t3_by_t2/ideal_total_by_t2*100:.1f}%)')

        # 选择更好的方案
        # 如果 ideal_t3_by_t1 < 0 (T3不够), 使用方案B
        # 如果 ideal_t3_by_t2 < 0, 使用方案A
        # 如果两者都负, 以更多保留数据的方案为准

        if ideal_t3_by_t1 > 0 and ideal_t3_by_t1 <= len(t3_clean):
            # 方案A: 有足够T3数据
            plan = 'A'
            final_t3_count = ideal_t3_by_t1
            final_total = ideal_total_by_t1
        elif ideal_t3_by_t2 > 0 and ideal_t3_by_t2 <= len(t3_clean):
            # 方案B: 有足够T3数据
            plan = 'B'
            final_t3_count = ideal_t3_by_t2
            final_total = ideal_total_by_t2
        else:
            # 两个方案都有问题, 使用全部可用数据
            plan = 'C (全部数据)'
            final_t3_count = len(t3_clean)
            final_total = t1_count + t2_count + final_t3_count

        logger.info(f'\n  采用方案: {plan}')
        logger.info(f'  最终总计: {final_total:,}')
        logger.info(f'  T1: {t1_count:,} ({t1_count/final_total*100:.1f}%)')
        logger.info(f'  T2: {t2_count:,} ({t2_count/final_total*100:.1f}%)')
        logger.info(f'  T3: {final_t3_count:,} ({final_t3_count/final_total*100:.1f}%)')

        # 7. 从T3中采样
        if final_t3_count < len(t3_clean):
            random.seed(42)
            t3_sample = random.sample(t3_clean, final_t3_count)
            logger.info(f'  T3采样: {len(t3_clean):,} → {final_t3_count:,}')
        else:
            t3_sample = t3_clean
            logger.info(f'  T3全部保留: {final_t3_count:,}')

        # 8. 构建最终数据集
        final_data = t1_clean + t2_clean + t3_sample
        logger.info(f'\n  最终数据集: {len(final_data):,} 条')

        # 验证比例
        final_t1 = sum(1 for r in final_data if r[13] in T1_CITIES)
        final_t2 = sum(1 for r in final_data if r[13] in T2_CITIES)
        final_t3 = sum(1 for r in final_data if r[13] not in T1_CITIES and r[13] not in T2_CITIES)
        logger.info(f'  验证: T1={final_t1} ({final_t1/len(final_data)*100:.1f}%), T2={final_t2} ({final_t2/len(final_data)*100:.1f}%), T3={final_t3} ({final_t3/len(final_data)*100:.1f}%)')

        # 9. 导出最终数据集CSV
        output_path = export_csv(final_data, 'final_balanced_data.csv')
        logger.info(f'\n[6] 导出CSV: {output_path}')

        # 10. 城市详细分布报告
        report = []
        report.append('=' * 70)
        report.append('  最终城市梯队分布报告')
        report.append('=' * 70)
        report.append(f'  生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
        report.append(f'  数据集总计: {len(final_data):,} 条')
        report.append('')
        report.append(f'  城市梯队         数量       占比     市场真实')
        report.append(f'  {"-"*50}')
        report.append(f'  T1-一线        {final_t1:>8,}   {final_t1/len(final_data)*100:>5.1f}%   {TARGET["T1"]*100:>5.1f}%')
        report.append(f'  T2-新一线      {final_t2:>8,}   {final_t2/len(final_data)*100:>5.1f}%   {TARGET["T2"]*100:>5.1f}%')
        report.append(f'  T3-其他        {final_t3:>8,}   {final_t3/len(final_data)*100:>5.1f}%   {TARGET["T3"]*100:>5.1f}%')
        report.append('')

        # T1详情
        report.append('  T1城市详情:')
        for city in sorted(T1_CITIES):
            cnt = sum(1 for r in final_data if r[13] == city)
            report.append(f'    {city}: {cnt:,}')

        report.append('')
        report.append('  T2城市详情:')
        t2_in_final = Counter(r[13] for r in final_data if r[13] in T2_CITIES)
        for city, cnt in sorted(t2_in_final.items(), key=lambda x: -x[1]):
            report.append(f'    {city}: {cnt:,}')

        report.append('')
        report.append('  T3城市 TOP 20:')
        t3_in_final = Counter(r[13] for r in final_data if r[13] not in T1_CITIES and r[13] not in T2_CITIES)
        for city, cnt in sorted(t3_in_final.items(), key=lambda x: -x[1])[:20]:
            report.append(f'    {city}: {cnt:,}')

        report.append('')
        report.append('=' * 70)
        report.append('  数据来源分布:')
        source_stats = Counter(r[17] for r in final_data)
        for src, cnt in source_stats.most_common(10):
            report.append(f'    {src}: {cnt:,}')

        # 行业分布
        report.append('')
        report.append('  行业分布 TOP 15:')
        industry_stats = Counter(r[15] for r in final_data if r[15])
        for ind, cnt in industry_stats.most_common(15):
            report.append(f'    {ind}: {cnt:,}')

        report_text = '\n'.join(report)
        logger.info(report_text)

        # 保存报告
        report_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '..', 'crawler', 'spider', 'data', 'final_city_tier_report.txt')
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(report_text)
        logger.info(f'\n  报告已保存: {report_path}')

        # 11. 更新 MySQL — 替换为平衡数据集
        cursor = conn.cursor()

        # 收集要保留的 IDs
        keep_ids = [r[0] for r in final_data]
        logger.info(f'\n[7] 更新MySQL...')
        logger.info(f'  保留: {len(keep_ids):,} 条')

        # 安全策略: 创建新表 → 插入筛选后的数据 → 重命名
        logger.info('  创建平衡表 employment_balanced...')
        cursor.execute('DROP TABLE IF EXISTS employment_balanced')
        cursor.execute('''CREATE TABLE employment_balanced LIKE employment''')
        conn.commit()
        logger.info('  新表已创建')

        # 分批将保留的数据插入新表
        BATCH = 2000
        cols = '''name, region, company, scale, min_salary, max_salary, avg_salary,
                  education, experience, label, skill, welfare, city, type,
                  industry_category, industry_sub, data_source, post_time, job_tags'''
        for i in range(0, len(keep_ids), BATCH):
            batch = keep_ids[i:i + BATCH]
            ph = ','.join(['%s'] * len(batch))
            sql = f'INSERT INTO employment_balanced ({cols}) SELECT {cols} FROM employment WHERE id IN ({ph})'
            cursor.execute(sql, batch)
            conn.commit()
            if (i // BATCH) % 10 == 0:
                logger.info(f'  复制中: {i+len(batch)}/{len(keep_ids)}')

        cursor.execute('SELECT COUNT(*) FROM employment_balanced')
        balanced_count = cursor.fetchone()[0]
        logger.info(f'  新表数据: {balanced_count:,} 条')

        # 重命名: 旧表 → employment_backup, 新表 → employment
        cursor.execute('DROP TABLE IF EXISTS employment_backup')
        cursor.execute('RENAME TABLE employment TO employment_backup, employment_balanced TO employment')
        conn.commit()
        logger.info('  已替换: employment_backup (旧) + employment (新平衡)')

        # 保留备份，用户可以手动删除
        old_count = cursor.execute('SELECT COUNT(*) FROM employment_backup')
        logger.info(f'  旧表已备份为 employment_backup ({cursor.fetchone()[0]:,}条)，确认后可手动删除')

        # 最终验证
        cursor.execute('SELECT COUNT(*) FROM employment')
        final_db_count = cursor.fetchone()[0]
        logger.info(f'\n[8] MySQL最终状态: {final_db_count:,} 条')

        for tier_name, city_set in [('T1-一线', T1_CITIES), ('T2-新一线', T2_CITIES)]:
            ph = ','.join(['%s'] * len(city_set))
            cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city IN ({ph})', list(city_set))
            cnt = cursor.fetchone()[0]
            logger.info(f'  {tier_name}: {cnt} ({cnt/final_db_count*100:.1f}%)')

        t1t2 = list(T1_CITIES) + list(T2_CITIES)
        ph = ','.join(['%s'] * len(t1t2))
        cursor.execute(f'SELECT COUNT(*) FROM employment WHERE city NOT IN ({ph})', t1t2)
        t3_cnt = cursor.fetchone()[0]
        logger.info(f'  T3-其他: {t3_cnt} ({t3_cnt/final_db_count*100:.1f}%)')

        cursor.close()

    except Exception as e:
        logger.error(f'错误: {e}', exc_info=True)
        conn.rollback()
    finally:
        conn.close()

    logger.info('\nDone! 平衡数据集构建完成。')
    return final_data if 'final_data' in dir() else []


if __name__ == '__main__':
    main()
