import os
import sys
import pandas as pd
import numpy as np

# 读取原始数据（支持命令行参数或默认文件）
input_file = sys.argv[1] if len(sys.argv) > 1 else 'final_job_data.csv'
if not os.path.exists(input_file):
    input_file = 'job_data.csv'  # 回退到旧文件
print(f'读取文件: {input_file}')
df = pd.read_csv(input_file)

print(f"原始数据: {len(df)} 条记录")
print(f"薪资格式样例: {df['job_salary'].dropna().head(10).tolist()}")


def parse_salary(salary_series):
    """解析薪资格式，返回 (min_salary, max_salary, avg_salary) 三个 Series"""
    min_sal = pd.Series(np.nan, index=salary_series.index)
    max_sal = pd.Series(np.nan, index=salary_series.index)

    # 1. xxK-xxK 格式（最常见）
    k_mask = salary_series.str.match(r'\d+-\d+K', na=False)
    if k_mask.any():
        k_split = salary_series[k_mask].str.extract(r'(\d+)-(\d+)K')
        min_sal[k_mask] = k_split[0].astype(float) * 1000
        max_sal[k_mask] = k_split[1].astype(float) * 1000

    # 2. xx-xx元/天 格式
    day_mask = salary_series.str.contains(r'元/天', na=False) & ~k_mask
    if day_mask.any():
        day_split = salary_series[day_mask].str.extract(r'(\d+)-(\d+)元/天')
        min_sal[day_mask] = day_split[0].astype(float) * 21.75
        max_sal[day_mask] = day_split[1].astype(float) * 21.75

    # 3. xx-xx万/月 格式
    w_month_mask = salary_series.str.contains(r'万/月', na=False) & ~k_mask & ~day_mask
    if w_month_mask.any():
        wm_split = salary_series[w_month_mask].str.extract(r'(\d+\.?\d*)-(\d+\.?\d*)万/月')
        min_sal[w_month_mask] = wm_split[0].astype(float) * 10000
        max_sal[w_month_mask] = wm_split[1].astype(float) * 10000

    # 4. xx-xx万/年 格式（需除以12转为月薪）
    w_year_mask = salary_series.str.contains(r'万/年', na=False) & ~k_mask & ~day_mask & ~w_month_mask
    if w_year_mask.any():
        wy_split = salary_series[w_year_mask].str.extract(r'(\d+\.?\d*)-(\d+\.?\d*)万/年')
        min_sal[w_year_mask] = wy_split[0].astype(float) * 10000 / 12
        max_sal[w_year_mask] = wy_split[1].astype(float) * 10000 / 12

    # 5. xxxx-xxxx元/月 格式（纯数字月薪）
    yuan_month_mask = salary_series.str.contains(r'元/月', na=False) & ~k_mask & ~day_mask & ~w_month_mask & ~w_year_mask
    if yuan_month_mask.any():
        ym_split = salary_series[yuan_month_mask].str.extract(r'(\d+)-(\d+)元/月')
        min_sal[yuan_month_mask] = ym_split[0].astype(float)
        max_sal[yuan_month_mask] = ym_split[1].astype(float)

    # 6. xx-xx元/时 格式（按每天8小时、每月21.75天估算）
    hour_mask = salary_series.str.contains(r'元/时', na=False) & ~k_mask & ~day_mask & ~w_month_mask & ~w_year_mask & ~yuan_month_mask
    if hour_mask.any():
        h_split = salary_series[hour_mask].str.extract(r'(\d+)-(\d+)元/时')
        min_sal[hour_mask] = h_split[0].astype(float) * 8 * 21.75
        max_sal[hour_mask] = h_split[1].astype(float) * 8 * 21.75

    avg_sal = (min_sal + max_sal) / 2
    return min_sal, max_sal, avg_sal


def clean_data(df):
    total = len(df)

    # 解析薪资
    min_sal, max_sal, avg_sal = parse_salary(df['job_salary'])
    df['min_salary'] = min_sal
    df['max_salary'] = max_sal
    df['avg_salary'] = avg_sal

    # 统计解析结果
    parsed = df['avg_salary'].notna().sum()
    failed = total - parsed
    print(f"薪资解析成功: {parsed}/{total} ({parsed/total*100:.1f}%)")
    if failed > 0:
        print(f"  解析失败 {failed} 条，样例: {df.loc[df['avg_salary'].isna(), 'job_salary'].head(5).tolist()}")

    # 过滤异常薪资（月薪 > 20万 或 < 500 视为异常）
    abnormal = (df['avg_salary'] > 200000) | (df['avg_salary'] < 500)
    if abnormal.any():
        print(f"  异常薪资 {abnormal.sum()} 条（<500 或 >200000）")
        df.loc[abnormal, ['min_salary', 'max_salary', 'avg_salary']] = np.nan

    # 提取公司规模
    df['scale'] = df['job_scale'].str.extract(r'(\d+-\d+人|\d+人以上)')
    df['scale'] = df['scale'].str.replace('人', '').str.replace('以上', '+')
    scale_parsed = df['scale'].notna().sum()
    print(f"规模解析成功: {scale_parsed}/{total}")

    # 重命名列
    df = df.rename(columns={
        'job_name': 'name',
        'job_place': 'region',
        'job_company': 'company',
        'job_education': 'education',
        'job_experience': 'experience',
        'job_label': 'label',
        'job_skill': 'skill',
        'job_welfare': 'welfare',
        'city': 'city',
        'type': 'type',
    })

    # 选择需要的列（包含全行业拓展字段）
    base_cols = ['name', 'region', 'company', 'scale',
                 'min_salary', 'max_salary', 'avg_salary', 'education',
                 'experience', 'label', 'skill', 'welfare', 'city', 'type']
    extra_cols = ['industry_category', 'industry_sub', 'data_source']
    avail = [c for c in base_cols + extra_cols if c in df.columns]
    result = df[avail]

    # 基本统计
    print(f"\n数据概况:")
    print(f"  城市数: {result['city'].nunique()}")
    print(f"  公司数: {result['company'].nunique()}")
    print(f"  平均薪资: {result['avg_salary'].mean():.0f} 元")
    print(f"  薪资中位数: {result['avg_salary'].median():.0f} 元")
    print(f"  学历分布: {dict(result['education'].value_counts().head(5))}")

    return result


# 应用清洗函数
cleaned_df = clean_data(df)

# 显示结果
print(f"\n前5条示例:")
print(cleaned_df.head().to_string())

# 保存到CSV
output_file = sys.argv[2] if len(sys.argv) > 2 else 'cleaned_jobs.csv'
cleaned_df.to_csv(output_file, index=False)
print(f"\n已保存 {output_file}，共 {len(cleaned_df)} 条记录")
