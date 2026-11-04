"""
数据合并与质量检查脚本
1. 合并真实爬取数据 + 生成增强数据
2. 去重
3. 质量检查
4. 输出最终数据集
"""
import pandas as pd
import os
import sys

# 统一表头
EXPECTED_COLUMNS = [
    'job_name', 'job_place', 'job_company', 'job_scale', 'job_salary',
    'job_education', 'job_experience', 'job_label', 'job_skill', 'job_welfare',
    'city', 'type', 'industry_category', 'industry_sub', 'data_source'
]

CLEAN_COLUMNS = [
    'name', 'region', 'company', 'scale',
    'min_salary', 'max_salary', 'avg_salary', 'education',
    'experience', 'label', 'skill', 'welfare', 'city', 'type',
    'industry_category', 'industry_sub', 'data_source'
]


def load_csv(path, label='unknown'):
    """安全加载CSV，兼容列数不一致的文件"""
    if not os.path.exists(path):
        print(f'  [SKIP] 文件不存在: {path}')
        return None
    try:
        # 尝试标准读取
        df = pd.read_csv(path, encoding='utf-8-sig')
        print(f'  [LOAD] {path}: {len(df)} 条 ({label}), {len(df.columns)} 列')
        return df
    except Exception as e:
        # 列数不一致时，只读需要的列
        try:
            df = pd.read_csv(path, encoding='utf-8-sig', on_bad_lines='skip')
            print(f'  [LOAD] {path}: {len(df)} 条 ({label}), {len(df.columns)} 列 (跳过了问题行)')
            return df
        except Exception as e2:
            print(f'  [ERROR] 读取 {path}: {e2}')
            return None


def normalize_columns(df):
    """统一列名：确保所有来源的列名一致"""
    # 如果列名已经是标准的 CSV_HEADERS 格式，保持不变
    std_cols = EXPECTED_COLUMNS
    if list(df.columns) == std_cols:
        return df
    # 如果有缺失列，补充为空
    for col in std_cols:
        if col not in df.columns:
            df[col] = ''
    return df[std_cols]


def deduplicate(df):
    """去重：按 name+company+city 联合去重"""
    before = len(df)
    # 基于岗位名+公司名+城市去重
    dedup_cols = ['job_name', 'job_company', 'city']
    available = [c for c in dedup_cols if c in df.columns]
    if len(available) >= 2:
        df = df.drop_duplicates(subset=available, keep='first')
    after = len(df)
    print(f'  去重: {before} -> {after} (移除 {before - after} 条重复)')
    return df


def merge_all():
    """合并所有数据源"""
    print('=' * 60)
    print('  数据合并')
    print('=' * 60)

    dfs = []

    # 1. 增强生成数据（2400 条）
    gen = load_csv('generated_multi_industry.csv', '增强生成')
    if gen is not None:
        dfs.append(('generated', gen))

    # 2. BOSS直聘真实数据（旧格式可能没有 industry 字段）
    boss = load_csv('job_data.csv', 'BOSS直聘真实')
    if boss is not None and len(boss.columns) < 15:
        print(f'    旧格式数据({len(boss.columns)}列)，自动补充缺失列')
        for col in EXPECTED_COLUMNS:
            if col not in boss.columns:
                boss[col] = ''
        boss['data_source'] = 'BOSS直聘'
        dfs.append(('boss', boss[EXPECTED_COLUMNS]))
    elif boss is not None:
        dfs.append(('boss', boss))

    # 3. 全量历史数据
    full = load_csv('job_data_full.csv', '全量历史')
    if full is not None and len(full.columns) < 15:
        print(f'    旧格式数据({len(full.columns)}列)，自动补充缺失列')
        for col in EXPECTED_COLUMNS:
            if col not in full.columns:
                full[col] = ''
        full['data_source'] = 'BOSS直聘'
        dfs.append(('full_real', full[EXPECTED_COLUMNS]))
    elif full is not None:
        if 'data_source' in full.columns:
            full = full[full['data_source'] != '综合生成']
        dfs.append(('full_real', full))

    if not dfs:
        print('没有可合并的数据!')
        return None

    # 统一列名并合并
    all_dfs = []
    for label, df in dfs:
        df = normalize_columns(df)
        df['_source'] = label
        all_dfs.append(df)

    merged = pd.concat(all_dfs, ignore_index=True)
    print(f'\n  合并总计: {len(merged)} 条')

    # 去重
    merged = deduplicate(merged)

    # 去掉辅助列
    merged = merged.drop(columns=['_source'], errors='ignore')

    return merged


def quality_check(df):
    """多维度质量检查"""
    print(f'\n{"="*60}')
    print('  数据质量检查')
    print(f'{"="*60}')
    total = len(df)
    checks_passed = 0
    checks_total = 0

    # 1. 完整性检查
    checks_total += 1
    completeness = {}
    for col in EXPECTED_COLUMNS:
        non_null = df[col].notna().sum()
        rate = non_null / total if total > 0 else 0
        completeness[col] = round(rate, 4)
    avg_comp = sum(completeness.values()) / len(completeness)
    ok = avg_comp >= 0.8
    status = 'PASS' if ok else 'FAIL'
    print(f'  [{status}] 完整性: {avg_comp:.1%}')
    if ok:
        checks_passed += 1
    # 显示低完整性字段
    low = {k: v for k, v in completeness.items() if v < 0.5}
    if low:
        print(f'         低完整性字段: {low}')

    # 2. 学历覆盖检查
    checks_total += 1
    if 'job_education' in df.columns:
        edu_vals = df['job_education'].dropna().unique()
        expected_edu = {'博士', '硕士', '本科', '大专', '学历不限'}
        covered = expected_edu & set(edu_vals)
        edu_cov = len(covered) / len(expected_edu)
        ok = edu_cov >= 0.8
        status = 'PASS' if ok else 'FAIL'
        print(f'  [{status}] 学历覆盖: {len(covered)}/{len(expected_edu)} = {edu_cov:.0%}')
        print(f'         覆盖: {sorted(covered)}')
        if ok:
            checks_passed += 1

    # 3. 经验覆盖检查
    checks_total += 1
    if 'job_experience' in df.columns:
        exp_vals = df['job_experience'].dropna().unique()
        expected_exp = {'在校/应届', '1年以内', '1-3年', '3-5年', '5-10年', '10年以上'}
        covered = expected_exp & set(exp_vals)
        exp_cov = len(covered) / len(expected_exp)
        ok = exp_cov >= 0.8
        status = 'PASS' if ok else 'FAIL'
        print(f'  [{status}] 经验覆盖: {len(covered)}/{len(expected_exp)} = {exp_cov:.0%}')
        print(f'         覆盖: {sorted(covered)}')
        if ok:
            checks_passed += 1

    # 4. 行业覆盖检查
    checks_total += 1
    if 'industry_category' in df.columns:
        ind_vals = df['industry_category'].dropna()
        ind_vals = ind_vals[ind_vals != '']
        industry_count = ind_vals.nunique()
        ok = industry_count >= 10
        status = 'PASS' if ok else 'FAIL'
        print(f'  [{status}] 行业覆盖: {industry_count} 个行业')
        if ok:
            checks_passed += 1

    # 5. 城市覆盖检查
    checks_total += 1
    if 'city' in df.columns:
        city_count = df['city'].dropna().nunique()
        ok = city_count >= 20
        status = 'PASS' if ok else 'FAIL'
        print(f'  [{status}] 城市覆盖: {city_count} 个城市')
        if ok:
            checks_passed += 1

    # 6. 薪资合理性检查
    checks_total += 1
    if 'job_salary' in df.columns:
        non_empty = df['job_salary'].dropna()
        non_empty = non_empty[non_empty != '']
        salary_rate = len(non_empty) / total if total > 0 else 0
        ok = salary_rate >= 0.9
        status = 'PASS' if ok else 'FAIL'
        print(f'  [{status}] 薪资非空率: {salary_rate:.1%} ({len(non_empty)}/{total})')
        if ok:
            checks_passed += 1

    # 综合评分
    score = checks_passed / checks_total * 100
    print(f'\n  综合评分: {score:.0f}% ({checks_passed}/{checks_total} 通过)')
    print(f'{"="*60}')

    return score


def print_distribution(df):
    """打印关键分布统计"""
    print(f'\n{"="*60}')
    print('  数据分布概览')
    print(f'{"="*60}')

    if 'industry_category' in df.columns:
        ind_dist = df['industry_category'].value_counts()
        print(f'\n行业分布 ({len(ind_dist)} 个):')
        for k, v in ind_dist.items():
            pct = v / len(df) * 100
            bar = '#' * int(pct)
            print(f'  {k:20s} {v:6d} ({pct:5.1f}%) {bar}')

    if 'job_education' in df.columns:
        edu_dist = df['job_education'].value_counts()
        print(f'\n学历分布:')
        for k, v in edu_dist.items():
            pct = v / len(df) * 100
            print(f'  {k:10s} {v:6d} ({pct:5.1f}%)')

    if 'job_experience' in df.columns:
        exp_dist = df['job_experience'].value_counts()
        print(f'\n经验分布:')
        for k, v in exp_dist.items():
            pct = v / len(df) * 100
            print(f'  {k:10s} {v:6d} ({pct:5.1f}%)')

    if 'city' in df.columns:
        city_dist = df['city'].value_counts()
        print(f'\n城市分布 TOP10 ({city_dist.nunique()} 个城市):')
        for k, v in city_dist.head(10).items():
            pct = v / len(df) * 100
            print(f'  {k:10s} {v:6d} ({pct:5.1f}%)')

    if 'data_source' in df.columns:
        src_dist = df['data_source'].value_counts()
        print(f'\n数据来源:')
        for k, v in src_dist.items():
            print(f'  {k}: {v}')

    # 薪资格式多样性
    if 'job_salary' in df.columns:
        salaries = df['job_salary'].dropna()
        k_count = salaries.str.contains('K', na=False).sum()
        wan_count = salaries.str.contains('万', na=False).sum()
        yuan_count = salaries.str.contains('元/', na=False).sum()
        print(f'\n薪资格式分布:')
        print(f'  K/月格式: {k_count}')
        print(f'  万格式: {wan_count}')
        print(f'  元格式: {yuan_count}')

    print(f'{"="*60}')


def main():
    output_file = 'final_job_data.csv'
    cleaned_output = 'final_job_data_clean.csv'

    # 1. 合并
    merged = merge_all()
    if merged is None:
        print('合并失败!')
        return

    # 2. 质量检查
    score = quality_check(merged)

    # 3. 保存原始合并数据
    merged.to_csv(output_file, index=False, encoding='utf-8-sig')
    print(f'\n[OK] 原始合并数据已保存: {output_file} ({len(merged)} 条)')

    # 4. 分布统计
    print_distribution(merged)

    # 5. 运行清洗
    print(f'\n运行数据清洗...')
    try:
        # 直接在内存中清洗（避免导入执行 top-level 代码的 clean.py）
        import numpy as np

        def parse_salary_col(salary_series):
            min_sal = pd.Series(np.nan, index=salary_series.index)
            max_sal = pd.Series(np.nan, index=salary_series.index)
            # K格式
            k_mask = salary_series.str.match(r'\d+-\d+K', na=False)
            if k_mask.any():
                ks = salary_series[k_mask].str.extract(r'(\d+)-(\d+)K')
                min_sal[k_mask] = ks[0].astype(float) * 1000
                max_sal[k_mask] = ks[1].astype(float) * 1000
            # 万/月
            wm = salary_series.str.contains(r'万/月', na=False) & ~k_mask
            if wm.any():
                ws = salary_series[wm].str.extract(r'(\d+\.?\d*)-(\d+\.?\d*)万/月')
                min_sal[wm] = ws[0].astype(float) * 10000
                max_sal[wm] = ws[1].astype(float) * 10000
            # 万/年
            wy = salary_series.str.contains(r'万/年', na=False) & ~k_mask & ~wm
            if wy.any():
                ws2 = salary_series[wy].str.extract(r'(\d+\.?\d*)-(\d+\.?\d*)万/年')
                min_sal[wy] = ws2[0].astype(float) * 10000 / 12
                max_sal[wy] = ws2[1].astype(float) * 10000 / 12
            # 元/月
            ym = salary_series.str.contains(r'元/月', na=False) & ~k_mask & ~wm & ~wy
            if ym.any():
                ys = salary_series[ym].str.extract(r'(\d+)-(\d+)元/月')
                min_sal[ym] = ys[0].astype(float)
                max_sal[ym] = ys[1].astype(float)
            # 元/天
            yd = salary_series.str.contains(r'元/天', na=False) & ~k_mask & ~wm & ~wy & ~ym
            if yd.any():
                ds = salary_series[yd].str.extract(r'(\d+)-(\d+)元/天')
                min_sal[yd] = ds[0].astype(float) * 21.75
                max_sal[yd] = ds[1].astype(float) * 21.75
            # 元/时
            yh = salary_series.str.contains(r'元/时', na=False) & min_sal.isna()
            if yh.any():
                hs = salary_series[yh].str.extract(r'(\d+)-(\d+)元/时')
                min_sal[yh] = hs[0].astype(float) * 8 * 21.75
                max_sal[yh] = hs[1].astype(float) * 8 * 21.75
            avg_sal = (min_sal + max_sal) / 2
            return min_sal, max_sal, avg_sal

        cleaned = merged.copy()
        min_s, max_s, avg_s = parse_salary_col(cleaned['job_salary'])
        cleaned['min_salary'] = min_s
        cleaned['max_salary'] = max_s
        cleaned['avg_salary'] = avg_s

        # 过滤异常薪资
        abnormal = (cleaned['avg_salary'] > 200000) | (cleaned['avg_salary'] < 500)
        cleaned.loc[abnormal, ['min_salary', 'max_salary', 'avg_salary']] = np.nan

        # 规模标准化
        cleaned['scale'] = cleaned['job_scale'].str.extract(r'(\d+-\d+人|\d+人以上)')
        cleaned['scale'] = cleaned['scale'].str.replace('人', '').str.replace('以上', '+')

        # 重命名
        cleaned = cleaned.rename(columns={
            'job_name': 'name', 'job_place': 'region', 'job_company': 'company',
            'job_education': 'education', 'job_experience': 'experience',
            'job_label': 'label', 'job_skill': 'skill', 'job_welfare': 'welfare',
        })

        final_cols = ['name','region','company','scale','min_salary','max_salary','avg_salary',
                      'education','experience','label','skill','welfare','city','type']
        extra = ['industry_category','industry_sub','data_source']
        avail = [c for c in extra if c in cleaned.columns]
        cleaned = cleaned[final_cols + avail]

        parsed = cleaned['avg_salary'].notna().sum()
        print(f'薪资解析成功: {parsed}/{len(cleaned)} ({parsed/len(cleaned)*100:.1f}%)')
        cleaned.to_csv(cleaned_output, index=False, encoding='utf-8-sig')
        print(f'[OK] 清洗后数据已保存: {cleaned_output} ({len(cleaned)} 条)')
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f'[WARN] 清洗失败: {e}')
        merged.to_csv(cleaned_output, index=False, encoding='utf-8-sig')

    print(f'\n{"="*60}')
    print(f'  最终输出:')
    print(f'    原始合并: {output_file} ({len(merged)} 条)')
    if os.path.exists(cleaned_output):
        print(f'    清洗后:   {cleaned_output}')
    print(f'{"="*60}')

    return merged


if __name__ == '__main__':
    main()
