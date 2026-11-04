import os
import pandas as pd
import pymysql

# MySQL数据库连接配置
db_config = {
    'host': '127.0.0.1',  # 数据库主机地址
    'user': 'root',  # 数据库用户名
    'password': os.environ.get('DB_PASSWORD', ''),  # 数据库密码
    'database': 'db_spark_job_b',  # 数据库名称
    'charset': 'utf8mb4',  # 字符集
}

# 连接到MySQL数据库
connection = pymysql.connect(**db_config)

# 读取CSV文件（优先使用最终数据集）
import sys
csv_file_path = sys.argv[1] if len(sys.argv) > 1 else 'final_job_data_clean.csv'
if not os.path.exists(csv_file_path):
    csv_file_path = 'cleaned_jobs.csv'
print(f'读取文件: {csv_file_path}')
df = pd.read_csv(csv_file_path)

# 记录处理前记录数
before_drop = len(df)
# 只过滤掉核心字段为空的记录（name, company, city, avg_salary）
core_cols = [c for c in ['name', 'company', 'city', 'avg_salary'] if c in df.columns]
if core_cols:
    df = df.dropna(subset=core_cols)
# 其他字段的空值用空字符串或0填充
str_cols = ['region', 'education', 'experience', 'label', 'skill', 'welfare', 'type',
            'industry_category', 'industry_sub', 'data_source', 'scale']
for col in str_cols:
    if col in df.columns:
        df[col] = df[col].fillna('')
num_cols = ['min_salary', 'max_salary']
for col in num_cols:
    if col in df.columns:
        df[col] = df[col].fillna(0)

after_drop = len(df)
dropped = before_drop - after_drop
if dropped > 0:
    print(f"过滤掉 {dropped} 条核心字段缺失记录 (过滤前 {before_drop}, 过滤后 {after_drop})")
else:
    print(f"记录完整: {after_drop} 条 (无核心字段缺失)")

# 清空旧数据后重新导入
success = False
try:
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM employment")
        print("已清空旧数据")

    with connection.cursor() as cursor:
        # 检测是否有全行业新字段
        has_industry = all(c in df.columns for c in ['industry_category', 'industry_sub', 'data_source'])

        if has_industry:
            insert_query = """
            INSERT INTO employment (name, region, company, scale, min_salary,
            max_salary, avg_salary, education, experience, label, skill, welfare,
            city, type, industry_category, industry_sub, data_source)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
        else:
            insert_query = """
            INSERT INTO employment (name, region, company, scale, min_salary,
            max_salary, avg_salary, education, experience, label, skill, welfare, city, type)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """

        # 构建批量插入数据
        rows = []
        for _, row in df.iterrows():
            base = [
                row['name'], row['region'], row['company'],
                row['scale'], row['min_salary'], row['max_salary'], row['avg_salary'],
                row['education'], row['experience'], row['label'], row['skill'], row['welfare'],
                row['city'], row['type']
            ]
            if has_industry:
                base.extend([
                    row.get('industry_category', ''),
                    row.get('industry_sub', ''),
                    row.get('data_source', 'BOSS直聘'),
                ])
            rows.append(tuple(base))

        # 批量执行插入
        cursor.executemany(insert_query, rows)
        print(f"成功插入 {cursor.rowcount} 条记录")

    # 提交事务
    connection.commit()
    success = True

except Exception as e:
    print(f"Insert error: {e}")

finally:
    connection.close()
    if success:
        print("数据成功导入到MySQL表中。")
    else:
        print("数据导入失败，已回滚。")
