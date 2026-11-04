"""
数据清洗 + 入库脚本
将 real_jobs_5000.csv 清洗后增量导入 MySQL employment 表
"""
import os
import sys
import pandas as pd
import numpy as np
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SPIDER_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SPIDER_DIR)

INPUT_CSV = os.path.join(SPIDER_DIR, 'real_jobs_5000.csv')
CLEAN_CSV = os.path.join(SPIDER_DIR, 'real_jobs_5000_clean.csv')


def parse_salary(salary_series):
    """解析各种薪资格式 → (min_salary, max_salary, avg_salary)"""
    s = salary_series.astype(str).str.strip()
    min_sal = pd.Series(np.nan, index=s.index)
    max_sal = pd.Series(np.nan, index=s.index)
    done = pd.Series(False, index=s.index)

    # 1. xxK-xxK·xx薪 或 xxK-xxK
    k_mask = s.str.match(r'\d+-\d+K', na=False) & ~done
    if k_mask.any():
        kk = s[k_mask].str.extract(r'(\d+)-(\d+)K')
        min_sal[k_mask] = kk[0].astype(float) * 1000
        max_sal[k_mask] = kk[1].astype(float) * 1000
        done |= k_mask
        logger.info(f'  K格式: {k_mask.sum()} 条')

    # 2. xx-xx元/天（按21.75天/月折算）
    day_mask = s.str.contains(r'元/天', na=False) & ~done
    if day_mask.any():
        ds = s[day_mask].str.extract(r'(\d+)-(\d+)元/天')
        min_sal[day_mask] = ds[0].astype(float) * 21.75
        max_sal[day_mask] = ds[1].astype(float) * 21.75
        done |= day_mask
        logger.info(f'  元/天格式: {day_mask.sum()} 条')

    # 3. xx-xx万/月
    wm_mask = s.str.contains(r'万/月', na=False) & ~done
    if wm_mask.any():
        ws = s[wm_mask].str.extract(r'(\d+\.?\d*)-(\d+\.?\d*)万/月')
        min_sal[wm_mask] = ws[0].astype(float) * 10000
        max_sal[wm_mask] = ws[1].astype(float) * 10000
        done |= wm_mask
        logger.info(f'  万/月格式: {wm_mask.sum()} 条')

    # 4. xx-xx万/年
    wy_mask = s.str.contains(r'万/年', na=False) & ~done
    if wy_mask.any():
        ws2 = s[wy_mask].str.extract(r'(\d+\.?\d*)-(\d+\.?\d*)万/年')
        min_sal[wy_mask] = ws2[0].astype(float) * 10000 / 12
        max_sal[wy_mask] = ws2[1].astype(float) * 10000 / 12
        done |= wy_mask
        logger.info(f'  万/年格式: {wy_mask.sum()} 条')

    # 5. xxxx-xxxx元/月
    ym_mask = s.str.contains(r'元/月', na=False) & ~done
    if ym_mask.any():
        ys = s[ym_mask].str.extract(r'(\d+)-(\d+)元/月')
        min_sal[ym_mask] = ys[0].astype(float)
        max_sal[ym_mask] = ys[1].astype(float)
        done |= ym_mask
        logger.info(f'  元/月格式: {ym_mask.sum()} 条')

    # 6. xx-xx元/时
    hour_mask = s.str.contains(r'元/时', na=False) & ~done
    if hour_mask.any():
        hs = s[hour_mask].str.extract(r'(\d+)-(\d+)元/时')
        min_sal[hour_mask] = hs[0].astype(float) * 8 * 21.75
        max_sal[hour_mask] = hs[1].astype(float) * 8 * 21.75
        done |= hour_mask
        logger.info(f'  元/时格式: {hour_mask.sum()} 条')

    # 7. 面议 / 薪资面议 / 无薪资 → NaN
    negotiable = s.str.contains(r'面议|薪资面议|见详情', na=False) & ~done
    done |= negotiable
    logger.info(f'  面议: {negotiable.sum()} 条')

    avg_sal = (min_sal + max_sal) / 2
    return min_sal, max_sal, avg_sal


def main():
    # ===== Step 1: 读取原始数据 =====
    logger.info(f'读取原始数据: {INPUT_CSV}')
    df = pd.read_csv(INPUT_CSV, encoding='utf-8-sig')
    logger.info(f'原始: {len(df)} 条, {len(df.columns)} 列')

    # ===== Step 2: 解析薪资 =====
    logger.info('解析薪资...')
    min_sal, max_sal, avg_sal = parse_salary(df['job_salary'])
    df['min_salary'] = min_sal
    df['max_salary'] = max_sal
    df['avg_salary'] = avg_sal

    parsed = df['avg_salary'].notna().sum()
    logger.info(f'薪资解析成功: {parsed}/{len(df)} ({parsed/len(df)*100:.1f}%)')

    # ===== Step 3: 列名映射 =====
    column_map = {
        'job_name': 'name', 'job_place': 'region', 'job_company': 'company',
        'job_scale': 'scale', 'job_education': 'education',
        'job_experience': 'experience', 'job_label': 'label',
        'job_skill': 'skill', 'job_welfare': 'welfare',
    }
    for old, new in column_map.items():
        if old in df.columns:
            df = df.rename(columns={old: new})

    # ===== Step 4: 过滤异常薪资 =====
    abnormal_high = df['avg_salary'] > 200000
    abnormal_low = df['avg_salary'] < 500
    abnormal = abnormal_high | abnormal_low
    df.loc[abnormal, ['min_salary', 'max_salary', 'avg_salary']] = np.nan
    logger.info(f'过滤异常薪资: {abnormal.sum()} 条')

    # ===== Step 5: 去重 =====
    before = len(df)
    df = df.drop_duplicates(subset=['name', 'company', 'city'], keep='first')
    logger.info(f'去重: {before} → {len(df)} (-{before - len(df)})')

    # ===== Step 6: 补全字段 =====
    for col in ['industry_category', 'industry_sub']:
        if col not in df.columns:
            df[col] = ''
    df['data_source'] = df.get('data_source', 'BOSS直聘')
    df['data_source'] = df['data_source'].fillna('BOSS直聘')

    # ===== Step 7: 保存清洗后CSV =====
    clean_cols = [
        'name', 'region', 'company', 'scale',
        'min_salary', 'max_salary', 'avg_salary', 'job_salary',
        'education', 'experience', 'label', 'skill', 'welfare',
        'city', 'type', 'industry_category', 'industry_sub', 'data_source',
    ]
    # 只保留存在的列
    clean_cols = [c for c in clean_cols if c in df.columns]
    df_clean = df[clean_cols]
    df_clean.to_csv(CLEAN_CSV, index=False, encoding='utf-8-sig')
    logger.info(f'清洗后数据: {len(df_clean)} 条 → {CLEAN_CSV}')

    # ===== Step 8: 入库 =====
    logger.info('=' * 60)
    logger.info('开始增量入库...')

    from upsert_manager import UpsertManager
    mgr = UpsertManager()
    result = mgr.upsert(CLEAN_CSV, dry_run=False, version='real_crawl_20260709')

    logger.info('=' * 60)
    logger.info(f'入库完成!')
    logger.info(f'  输入:       {result.get("total_input", 0):,} 条')
    logger.info(f'  新增:       +{result.get("inserted", 0):,} 条')
    logger.info(f'  更新:       ~{result.get("updated", 0):,} 条')
    logger.info(f'  跳过(未变): -{result.get("skipped", 0):,} 条')
    logger.info(f'  失败:       x{result.get("errors", 0)} 条')

    # 最终DB统计
    db_stats = mgr.get_db_stats()
    logger.info(f'  DB总记录:   {db_stats["total"]:,} 条')
    logger.info(f'  DB城市数:   {db_stats["cities"]}')
    logger.info(f'  DB公司数:   {db_stats["companies"]:,}')

    return result


if __name__ == '__main__':
    main()
