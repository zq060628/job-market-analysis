"""
PySpark SQL 多维度分析 — 增强版
支持从 MySQL JDBC 或本地 HDFS 模拟目录读取数据
"""
import os
import sys
import json
import pandas as pd
from collections import Counter

try:
    from .config import get_spark_session, read_from_hdfs, read_from_mysql, get_db_config
except ImportError:
    from config import get_spark_session, read_from_hdfs, read_from_mysql, get_db_config


# 行业关键词映射
INDUSTRY_KEYWORDS = {
    '互联网/IT': ['互联网', 'IT', '软件', '信息技术', '网络', '移动', 'O2O'],
    '人工智能': ['AI', '人工智能', '机器学习', '深度学习', 'NLP', 'CV', '大模型', 'LLM'],
    '大数据': ['大数据', '数据服务', '数据平台'],
    '电子商务': ['电商', '电子商务'],
    '游戏': ['游戏', '手游', '网游'],
    '金融': ['金融', '银行', '证券', '保险', '投资'],
    '智能硬件': ['智能硬件', '硬件', '电子', '芯片', 'IoT', '物联网'],
    '教育': ['教育', '培训', '在线教育'],
    '医疗': ['医疗', '医院', '医药'],
    '汽车': ['汽车', '自动驾驶', '新能源'],
}


def _load_data(spark, source='auto'):
    """
    加载数据到 Spark

    Args:
        spark: SparkSession
        source: 数据源 'mysql', 'hdfs', 'auto' (自动尝试)
    """
    if source == 'hdfs':
        # 从 HDFS 模拟目录读取
        df = read_from_hdfs(spark)
        if df is None or df.count() == 0:
            print("HDFS 目录为空，回退到 MySQL...")
            return _load_from_mysql_fallback(spark)
        return df

    elif source == 'mysql':
        return _load_from_mysql_fallback(spark)

    else:  # auto
        # 先尝试 HDFS
        try:
            hdfs_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)), 'data', 'hdfs', 'recruitment'
            )
            if os.path.exists(hdfs_path) and os.listdir(hdfs_path):
                print("检测到 HDFS 模拟数据，从 HDFS 读取...")
                return read_from_hdfs(spark)
        except Exception as e:
            print(f"HDFS 读取失败: {e}")

        # 回退到 MySQL
        return _load_from_mysql_fallback(spark)


def _load_from_mysql_fallback(spark):
    """从 MySQL 加载，失败则用 pandas 桥接"""
    try:
        return read_from_mysql(spark)
    except Exception as e:
        print(f"JDBC 读取失败: {e}")
        print("使用 pandas 桥接方式...")
        import pymysql
        cfg = get_db_config()
        conn = pymysql.connect(
            host=cfg['host'], user=cfg['user'], password=cfg['password'],
            database=cfg['database'], charset='utf8mb4'
        )
        pdf = pd.read_sql("SELECT * FROM employment", conn)
        conn.close()
        df = spark.createDataFrame(pdf)
        df.createOrReplaceTempView("employment")
        print(f"Pandas 桥接: {df.count()} 条记录")
        return df


def run_all_analyses(source='auto'):
    """运行全部10个维度的分析，返回 JSON 格式结果"""
    spark = get_spark_session()
    results = {}

    try:
        df = _load_data(spark, source)
        print(f"数据加载完成: {df.count()} 条记录\n")
    except Exception as e:
        print(f"数据加载失败: {e}")
        spark.stop()
        return {'error': str(e)}

    # ===== 1. 总体统计 =====
    print("1. 总体统计")
    stats = spark.sql("""
        SELECT COUNT(*) AS total_jobs, COUNT(DISTINCT city) AS total_cities,
               COUNT(DISTINCT company) AS total_companies,
               ROUND(AVG(avg_salary), 0) AS avg_salary,
               ROUND(MAX(avg_salary), 0) AS max_salary,
               ROUND(MIN(avg_salary), 0) AS min_salary
        FROM employment
    """).toPandas().to_dict('records')[0]
    results['stats'] = stats
    print(f"   岗位: {stats['total_jobs']}, 城市: {stats['total_cities']}, 均薪: {stats['avg_salary']}")

    # ===== 2. 招聘最热城市 TOP20 =====
    print("2. 招聘最热城市 TOP20")
    results['hot_cities'] = spark.sql("""
        SELECT city AS name, COUNT(*) AS value
        FROM employment WHERE city IS NOT NULL AND city != ''
        GROUP BY city ORDER BY value DESC LIMIT 20
    """).toPandas().to_dict('records')

    # ===== 3. 平均薪资最高城市 TOP10 =====
    print("3. 平均薪资最高城市 TOP10")
    results['salary_by_city'] = spark.sql("""
        SELECT city, COUNT(*) AS count, ROUND(AVG(avg_salary), 0) AS avg_salary
        FROM employment WHERE avg_salary IS NOT NULL AND city != ''
        GROUP BY city HAVING COUNT(*) >= 3
        ORDER BY avg_salary DESC LIMIT 10
    """).toPandas().to_dict('records')

    # ===== 4. 不同岗位平均薪资（漏斗图） =====
    print("4. 不同岗位平均薪资")
    results['salary_by_job'] = spark.sql("""
        SELECT type AS name, COUNT(*) AS count, ROUND(AVG(avg_salary), 0) AS value
        FROM employment WHERE avg_salary IS NOT NULL AND type != ''
        GROUP BY type ORDER BY value DESC
    """).toPandas().to_dict('records')

    # ===== 5. 不同岗位数量 =====
    print("5. 不同岗位数量")
    results['job_count_by_type'] = spark.sql("""
        SELECT type AS name, COUNT(*) AS value, ROUND(AVG(avg_salary), 0) AS avg_salary
        FROM employment WHERE type != ''
        GROUP BY type ORDER BY value DESC
    """).toPandas().to_dict('records')

    # ===== 6. 学历 vs 薪资 =====
    print("6. 学历 vs 薪资")
    results['salary_by_education'] = spark.sql("""
        SELECT education, COUNT(*) AS count, ROUND(AVG(avg_salary), 0) AS avg_salary
        FROM employment WHERE avg_salary IS NOT NULL AND education != ''
        GROUP BY education ORDER BY avg_salary DESC
    """).toPandas().to_dict('records')

    # ===== 7. 经验 vs 薪资 =====
    print("7. 经验 vs 薪资")
    results['salary_by_experience'] = spark.sql("""
        SELECT experience, COUNT(*) AS count, ROUND(AVG(avg_salary), 0) AS avg_salary
        FROM employment WHERE avg_salary IS NOT NULL AND experience != ''
        GROUP BY experience ORDER BY avg_salary DESC
    """).toPandas().to_dict('records')

    # ===== 8. 公司规模分布 =====
    print("8. 公司规模分布")
    results['company_scale'] = spark.sql("""
        SELECT scale, COUNT(*) AS count, ROUND(AVG(avg_salary), 0) AS avg_salary
        FROM employment WHERE avg_salary IS NOT NULL AND scale != ''
        GROUP BY scale
        ORDER BY CASE scale
            WHEN '0-20' THEN 1 WHEN '20-99' THEN 2
            WHEN '100-499' THEN 3 WHEN '500-999' THEN 4
            WHEN '1000-9999' THEN 5 WHEN '10000+' THEN 6 ELSE 7 END
    """).toPandas().to_dict('records')

    # ===== 9. 技能词云 =====
    print("9. 技能词云")
    pdf = df.select("skill").toPandas()
    skill_counter = Counter()
    for _, row in pdf.iterrows():
        if row['skill'] and str(row['skill']) != 'None':
            for s in str(row['skill']).split(','):
                s = s.strip()
                if s and len(s) < 50:
                    skill_counter[s] += 1
    results['skill_wordcloud'] = [
        {'name': k, 'value': v} for k, v in skill_counter.most_common(100)
    ]

    # ===== 10. 热门行业 TOP10 =====
    print("10. 热门行业 TOP10")
    pdf_all = df.select("type", "label", "name", "company", "avg_salary").toPandas()
    industry_stats = {}
    for _, row in pdf_all.iterrows():
        text = ' '.join(str(v) for v in [
            row.get('type', ''), row.get('label', ''),
            row.get('name', ''), row.get('company', '')
        ] if v)
        # 每个岗位只匹配第一个（优先级最高）的行业，避免重复计数
        matched = '其他'
        for ind, kws in INDUSTRY_KEYWORDS.items():
            if any(kw.lower() in text.lower() for kw in kws):
                matched = ind
                break
        if matched not in industry_stats:
            industry_stats[matched] = {'count': 0, 'total_salary': 0}
        industry_stats[matched]['count'] += 1
        industry_stats[matched]['total_salary'] += float(row['avg_salary'] or 0)

    results['hot_industries'] = sorted(
        [{'industry': k, 'count': v['count'],
          'avg_salary': round(v['total_salary'] / v['count'], 0) if v['count'] else 0}
         for k, v in industry_stats.items()],
        key=lambda x: x['count'], reverse=True
    )[:10]

    # ===== 11. 福利词云 =====
    print("11. 福利词云")
    pdf_welfare = df.select("welfare").toPandas()
    welfare_counter = Counter()
    for _, row in pdf_welfare.iterrows():
        if row['welfare'] and str(row['welfare']) != 'None':
            for w in str(row['welfare']).split(','):
                w = w.strip()
                if w and len(w) < 20:
                    welfare_counter[w] += 1
    results['welfare_wordcloud'] = [
        {'name': k, 'value': v} for k, v in welfare_counter.most_common(50)
    ]

    spark.stop()
    print(f"\n分析完成: {len(results)} 个维度")
    return results


def run_and_save(source='auto'):
    """运行分析并保存结果到 JSON 文件"""
    results = run_all_analyses(source)

    output_dir = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), 'data', 'output'
    )
    os.makedirs(output_dir, exist_ok=True)

    output_file = os.path.join(output_dir, 'analysis_results.json')
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)

    print(f"结果保存至 {output_file}")
    return results


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Spark 招聘数据分析')
    parser.add_argument('--source', type=str, choices=['mysql', 'hdfs', 'auto'],
                        default='auto', help='数据源 (默认: auto)')
    args = parser.parse_args()
    run_and_save(args.source)
