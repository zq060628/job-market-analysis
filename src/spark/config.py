"""
PySpark 配置 — Windows 本地模式
支持从 MySQL JDBC 或本地 HDFS 模拟目录读取数据

使用前需配置：
1. 安装 Java 8/11 JDK，设置 JAVA_HOME
2. pip install pyspark
3. （可选）设置 SPARK_HOME 和 HADOOP_HOME

数据库连接配置：
  优先级: 环境变量 > backend/.env 文件 > 默认值（仅开发用）
  环境变量: DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
"""
import os
import findspark

# 自动查找 Spark 安装
try:
    findspark.init()
except Exception:
    pass

# 项目根目录
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# HDFS 模拟路径
HDFS_SIMULATION_PATH = os.path.join(_PROJECT_ROOT, 'data', 'hdfs', 'recruitment')


def _load_dotenv():
    """从 backend/.env 加载环境变量（仅当对应变量未设置时）"""
    dotenv_paths = [
        os.path.join(_PROJECT_ROOT, 'backend', '.env'),
        os.path.join(_PROJECT_ROOT, '.env'),
    ]
    for dotenv_path in dotenv_paths:
        if not os.path.exists(dotenv_path):
            continue
        try:
            with open(dotenv_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#') or '=' not in line:
                        continue
                    key, _, val = line.partition('=')
                    key, val = key.strip(), val.strip().strip('"').strip("'")
                    if key and val and key not in os.environ:
                        os.environ[key] = val
        except Exception:
            pass


_load_dotenv()


def get_db_config():
    """
    获取数据库连接配置

    优先级: 环境变量 > .env 文件 > 默认开发值
    返回 dict: host, port, user, password, database
    """
    return {
        'host': os.environ.get('DB_HOST', '127.0.0.1'),
        'port': int(os.environ.get('DB_PORT', '3306')),
        'user': os.environ.get('DB_USER', 'root'),
        'password': os.environ.get('DB_PASSWORD', ''),
        'database': os.environ.get('DB_NAME', 'db_spark_job_b'),
    }


def get_spark_session(app_name="RecruitmentAnalysis"):
    """创建 PySpark 本地模式 Session"""
    from pyspark.sql import SparkSession

    # 根据操作系统选择 warehouse 路径
    import platform
    if platform.system() == 'Windows':
        warehouse_dir = 'file:///' + os.path.join(os.environ.get('TEMP', 'C:/temp'), 'spark-warehouse').replace('\\', '/')
    else:
        warehouse_dir = 'file:///tmp/spark-warehouse'

    return SparkSession.builder \
        .appName(app_name) \
        .master("local[*]") \
        .config("spark.sql.adaptive.enabled", "true") \
        .config("spark.driver.memory", "2g") \
        .config("spark.sql.warehouse.dir", warehouse_dir) \
        .config("spark.hadoop.fs.defaultFS", "file:///") \
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic") \
        .getOrCreate()


def read_from_hdfs(spark, hdfs_path=None):
    """
    从本地 HDFS 模拟目录读取数据到 Spark DataFrame

    HDFS 模拟目录结构：
      /data/hdfs/recruitment/
        ├── city=北京/part-00000.csv
        ├── city=上海/part-00000.csv
        └── ...

    Args:
        spark: SparkSession
        hdfs_path: HDFS 根目录路径（默认 HDFS_SIMULATION_PATH）

    Returns:
        Spark DataFrame
    """
    if hdfs_path is None:
        hdfs_path = HDFS_SIMULATION_PATH

    # 转换为 file:// URI
    if not hdfs_path.startswith('file://'):
        hdfs_path = 'file:///' + hdfs_path.replace('\\', '/').replace(':', '')

    print(f"从 HDFS 模拟目录读取: {hdfs_path}")

    df = spark.read \
        .option("header", "true") \
        .option("inferSchema", "true") \
        .option("encoding", "utf-8") \
        .csv(hdfs_path)

    df.createOrReplaceTempView("employment")
    print(f"读取完成: {df.count()} 条记录, {len(df.columns)} 个字段")
    return df


def read_from_mysql(spark, host=None, port=None, db=None,
                    user=None, password=None):
    """
    从 MySQL 读取 employment 表到 Spark DataFrame

    所有参数可选，缺省从环境变量 / .env 读取。
    """
    cfg = get_db_config()
    host = host or cfg['host']
    port = port or cfg['port']
    db = db or cfg['database']
    user = user or cfg['user']
    password = password if password is not None else cfg['password']

    url = f"jdbc:mysql://{host}:{port}/{db}?useSSL=false&serverTimezone=Asia/Shanghai"

    df = spark.read \
        .format("jdbc") \
        .option("url", url) \
        .option("dbtable", "employment") \
        .option("user", user) \
        .option("password", password) \
        .option("driver", "com.mysql.cj.jdbc.Driver") \
        .load()

    df.createOrReplaceTempView("employment")
    print(f"从 MySQL 读取: {df.count()} 条记录")
    return df
