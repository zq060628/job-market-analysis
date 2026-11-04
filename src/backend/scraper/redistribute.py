"""
数据重分配模块
基于中国城市真实GDP/人口/产业结构，将现有岗位数据重分配到150个城市
"""
import pymysql
import random
import copy
import logging
from collections import defaultdict
from datetime import date

from .config import (
    DB_CONFIG, TIER1_CITIES, NEW_TIER1_CITIES, TIER2_CITIES, TIER34_CITIES,
    ALL_CITIES,
)

logger = logging.getLogger('scraper.redistribute')

# ==================== 城市经济权重 (基于2023年GDP/就业数据) ====================
# 权重相对值，用于计算每个城市应分配多少岗位
CITY_EMPLOYMENT_WEIGHTS = {
    # 一线城市 (GDP占比约12-13%)
    '北京': 100, '上海': 100, '深圳': 85, '广州': 80,
    # 新一线
    '成都': 65, '杭州': 60, '重庆': 80, '武汉': 55, '西安': 45,
    '苏州': 55, '南京': 45, '天津': 40, '长沙': 35, '东莞': 35,
    '宁波': 35, '佛山': 30, '合肥': 30, '青岛': 30, '郑州': 35,
    # 二线省会/经济强市
    '无锡': 28, '昆明': 22, '大连': 22, '厦门': 18, '济南': 25,
    '福州': 22, '温州': 22, '嘉兴': 18, '珠海': 15, '泉州': 20,
    '烟台': 18, '常州': 20, '南通': 20, '徐州': 18, '绍兴': 18,
    '贵阳': 18, '南宁': 18, '海口': 10, '乌鲁木齐': 10, '兰州': 10,
    '呼和浩特': 10, '银川': 5, '西宁': 5, '拉萨': 3,
    '石家庄': 22, '太原': 15, '沈阳': 22, '长春': 18, '哈尔滨': 18,
    '南昌': 18,
    # 三四线代表城市
    '唐山': 15, '保定': 12, '廊坊': 12, '邯郸': 12, '沧州': 10, '秦皇岛': 8,
    '大同': 8, '临汾': 6, '运城': 6,
    '鞍山': 8, '锦州': 6, '营口': 6,
    '吉林': 8, '四平': 5, '延边': 4,
    '齐齐哈尔': 6, '牡丹江': 5, '大庆': 8,
    '扬州': 14, '镇江': 10, '泰州': 12, '盐城': 12, '淮安': 10, '连云港': 10,
    '湖州': 12, '金华': 14, '台州': 12, '衢州': 6, '丽水': 5,
    '芜湖': 10, '马鞍山': 8, '安庆': 6, '阜阳': 6, '滁州': 6,
    '漳州': 10, '莆田': 8, '龙岩': 6,
    '九江': 8, '赣州': 8, '宜春': 6,
    '潍坊': 14, '济宁': 12, '临沂': 14, '威海': 10, '淄博': 10, '日照': 6,
    '泰安': 8, '聊城': 8, '菏泽': 8,
    '洛阳': 12, '南阳': 8, '开封': 6, '新乡': 8, '许昌': 8, '商丘': 6,
    '宜昌': 8, '襄阳': 10, '荆州': 8, '十堰': 6, '黄冈': 6,
    '株洲': 8, '岳阳': 8, '常德': 8, '衡阳': 6, '湘潭': 6,
    '惠州': 15, '中山': 12, '汕头': 10, '江门': 8, '湛江': 8, '肇庆': 6,
    '茂名': 6, '清远': 6,
    '桂林': 8, '柳州': 8, '北海': 5,
    '三亚': 4,
    '绵阳': 10, '德阳': 8, '宜宾': 6, '南充': 6, '泸州': 5,
    '遵义': 8, '毕节': 5,
    '曲靖': 5, '大理': 4, '丽江': 3,
    '日喀则': 2, '林芝': 1,
    '咸阳': 8, '宝鸡': 6, '榆林': 6,
    '天水': 4, '酒泉': 3,
    '海东': 2,
    '石嘴山': 3, '吴忠': 3,
    '克拉玛依': 4, '昌吉': 3, '伊犁': 3,
    '包头': 8, '赤峰': 5, '鄂尔多斯': 6,
}
# 确保所有150个城市都有权重
for city in ALL_CITIES:
    if city not in CITY_EMPLOYMENT_WEIGHTS:
        CITY_EMPLOYMENT_WEIGHTS[city] = 3  # 默认最小值

# 总权重用于比例计算
TOTAL_WEIGHT = sum(CITY_EMPLOYMENT_WEIGHTS.values())

# ==================== 行业-城市倾向性矩阵 ====================
# 某些行业在某些城市特别集中（基于实际产业分布）
INDUSTRY_CITY_BIAS = {
    '信息传输/软件/IT': {
        '北京': 3.0, '深圳': 3.0, '杭州': 2.5, '成都': 1.8, '上海': 1.5,
        '广州': 1.5, '南京': 1.5, '武汉': 1.5, '西安': 1.5, '苏州': 1.2,
    },
    '金融业': {
        '上海': 3.0, '北京': 2.5, '深圳': 2.5, '广州': 2.0, '杭州': 1.5,
        '成都': 1.2, '天津': 1.2,
    },
    '制造业': {
        '东莞': 3.0, '佛山': 3.0, '苏州': 2.5, '无锡': 2.0, '宁波': 2.0,
        '重庆': 1.8, '合肥': 1.5, '青岛': 1.5, '常州': 1.5, '惠州': 1.5,
        '唐山': 1.5, '洛阳': 1.3, '芜湖': 1.3, '柳州': 1.3, '襄阳': 1.3,
    },
    '医疗健康': {
        '北京': 2.0, '上海': 1.8, '广州': 1.8, '成都': 1.5, '武汉': 1.5,
        '天津': 1.3, '南京': 1.3, '西安': 1.3,
    },
    '教育/培训': {
        '北京': 2.5, '上海': 1.8, '武汉': 1.8, '南京': 1.5, '西安': 1.5,
        '广州': 1.5, '成都': 1.3, '长沙': 1.3,
    },
    '文化/传媒/娱乐': {
        '北京': 3.0, '上海': 2.0, '杭州': 2.0, '长沙': 1.8, '成都': 1.5,
        '广州': 1.5, '深圳': 1.5, '厦门': 1.3,
    },
    '房地产/建筑': {
        '重庆': 2.0, '成都': 1.5, '武汉': 1.5, '郑州': 1.5, '西安': 1.5,
        '长沙': 1.3, '合肥': 1.3, '昆明': 1.2,
    },
    '交通运输/物流': {
        '上海': 2.5, '广州': 2.5, '深圳': 2.0, '天津': 2.0, '青岛': 1.8,
        '宁波': 1.8, '大连': 1.5, '厦门': 1.5, '重庆': 1.5, '武汉': 1.5,
    },
    '住宿/餐饮/旅游': {
        '三亚': 3.0, '丽江': 2.5, '大理': 2.5, '厦门': 2.0, '海口': 2.0,
        '桂林': 2.0, '成都': 1.8, '西安': 1.8, '杭州': 1.5, '重庆': 1.5,
        '拉萨': 1.5, '日喀则': 1.2,
    },
    '能源/环保': {
        '鄂尔多斯': 3.0, '榆林': 2.5, '克拉玛依': 2.5, '大庆': 2.0,
        '乌鲁木齐': 1.8, '包头': 1.5, '唐山': 1.3, '太原': 1.3,
        '天津': 1.2, '沧州': 1.2,
    },
    '批发/零售/电商': {
        '义乌': 3.0, '杭州': 2.5, '广州': 2.5, '深圳': 2.0, '上海': 2.0,
        '金华': 2.0, '泉州': 1.8, '东莞': 1.5, '苏州': 1.3, '成都': 1.3,
        '临沂': 1.5, '郑州': 1.3,
    },
}

# 默认偏差值
DEFAULT_BIAS = 1.0

# ==================== 城市薪资调整系数 (基于生活成本和薪资水平) ====================
CITY_SALARY_MULTIPLIER = {
    '北京': 1.0, '上海': 1.0, '深圳': 1.0, '广州': 0.9,
    '杭州': 0.9, '苏州': 0.85, '南京': 0.85, '成都': 0.8,
    '武汉': 0.78, '西安': 0.75, '重庆': 0.73, '长沙': 0.72,
    '天津': 0.8, '东莞': 0.78, '宁波': 0.82, '佛山': 0.78,
    '合肥': 0.78, '青岛': 0.78, '郑州': 0.75, '无锡': 0.82,
    '昆明': 0.65, '厦门': 0.78, '福州': 0.75, '沈阳': 0.7,
    '大连': 0.72, '济南': 0.78, '哈尔滨': 0.65, '长春': 0.68,
    '石家庄': 0.72, '太原': 0.68, '南昌': 0.72, '贵阳': 0.62,
    '南宁': 0.65, '海口': 0.65, '兰州': 0.6, '西宁': 0.55,
    '银川': 0.58, '拉萨': 0.6, '乌鲁木齐': 0.62,
    '呼和浩特': 0.62, '包头': 0.6,
    '三亚': 0.7, '丽江': 0.55, '大理': 0.5,
}
DEFAULT_SALARY_MULT = 0.6


def get_city_salary_mult(city):
    return CITY_SALARY_MULTIPLIER.get(city, DEFAULT_SALARY_MULT)


def get_industry_bias(industry, city):
    if industry in INDUSTRY_CITY_BIAS:
        return INDUSTRY_CITY_BIAS[industry].get(city, DEFAULT_BIAS)
    return DEFAULT_BIAS


def calculate_city_job_count(city, target_total=50000):
    """计算每个城市应分配的岗位数"""
    weight = CITY_EMPLOYMENT_WEIGHTS.get(city, 3)
    # 基础比例
    base_count = int(target_total * weight / TOTAL_WEIGHT)
    # 最少保证20条（避免边远城市数据太少）
    return max(base_count, 20)


def run_redistribution(target_total=50000, db_conn=None):
    """
    执行数据重分配
    - 读取现有岗位模板
    - 为每个城市选择合适岗位
    - 写入数据库
    """
    if db_conn is None:
        db_conn = pymysql.connect(**DB_CONFIG)

    cursor = db_conn.cursor()

    # 1. 先读取岗位模板（在删除之前！）
    logger.info("加载岗位模板...")
    cursor.execute("""
        SELECT name, company, scale, min_salary, max_salary, avg_salary,
               education, experience, label, skill, welfare, type,
               industry_category, industry_sub, job_tags
        FROM employment
        WHERE is_active = 1 AND data_source IN ('BOSS直聘', 'liepin', '综合生成')
        ORDER BY RAND()
        LIMIT 12000
    """)
    templates = []
    for row in cursor.fetchall():
        templates.append({
            'name': row[0], 'company': row[1], 'scale': row[2],
            'min_salary': float(row[3] or 0), 'max_salary': float(row[4] or 0),
            'avg_salary': float(row[5] or 0),
            'education': row[6] or '学历不限', 'experience': row[7] or '经验不限',
            'label': row[8] or '', 'skill': row[9] or '', 'welfare': row[10] or '',
            'type': row[11] or '', 'industry_category': row[12] or '其他',
            'industry_sub': row[13] or '', 'job_tags': row[14] or '',
        })
    logger.info(f"加载了 {len(templates)} 个岗位模板")

    if len(templates) < 1000:
        logger.error("模板不足!")
        return

    # 2. 清空旧的BOSS直聘+综合生成数据
    logger.info("清空旧数据...")
    cursor.execute("DELETE FROM employment WHERE data_source IN ('BOSS直聘', '综合生成')")
    deleted = cursor.rowcount
    db_conn.commit()
    logger.info(f"已删除 {deleted} 条旧数据")

    # 3. 按行业分组模板
    templates_by_industry = defaultdict(list)
    for t in templates:
        templates_by_industry[t['industry_category']].append(t)

    # 4. 为每个城市生成岗位
    total_generated = 0
    cities_done = 0
    today = date.today().isoformat()

    # 收集所有城市
    all_cities = {}
    all_cities.update(TIER1_CITIES)
    all_cities.update(NEW_TIER1_CITIES)
    all_cities.update(TIER2_CITIES)
    all_cities.update(TIER34_CITIES)

    # 按权重排序，从大到小处理
    sorted_cities = sorted(all_cities.items(),
                           key=lambda x: CITY_EMPLOYMENT_WEIGHTS.get(x[0], 3),
                           reverse=True)

    for city, _ in sorted_cities:
        target_count = calculate_city_job_count(city, target_total)
        city_mult = get_city_salary_mult(city)

        logger.info(f"[{city}] 目标: {target_count} 条 (权重: {CITY_EMPLOYMENT_WEIGHTS.get(city, 3)})")

        city_jobs = []
        # 按行业分配：IT 25%, 批发/零售 18%, 教育 14%, 医疗 12%, 制造 8%, 其他各5%
        industry_targets = {
            '信息传输/软件/IT': int(target_count * 0.22),
            '批发/零售/电商': int(target_count * 0.15),
            '教育/培训': int(target_count * 0.12),
            '医疗健康': int(target_count * 0.10),
            '制造业': int(target_count * 0.08),
            '交通运输/物流': int(target_count * 0.07),
            '金融业': int(target_count * 0.06),
            '文化/传媒/娱乐': int(target_count * 0.05),
            '房地产/建筑': int(target_count * 0.04),
            '住宿/餐饮/旅游': int(target_count * 0.03),
            '能源/环保': int(target_count * 0.03),
            '政府/非营利/科研': int(target_count * 0.03),
            '其他': int(target_count * 0.02),
        }

        for industry, target in industry_targets.items():
            templates_pool = templates_by_industry.get(industry, templates)
            if not templates_pool:
                continue

            # 根据行业城市偏好调整
            bias = get_industry_bias(industry, city)
            adjusted_target = int(target * bias)
            adjusted_target = max(5, min(adjusted_target, target * 3))  # 限制范围

            for _ in range(adjusted_target):
                template = random.choice(templates_pool)
                job = copy.deepcopy(template)

                # 调整薪资到城市水平
                job['min_salary'] = round(job['min_salary'] * city_mult, 2)
                job['max_salary'] = round(job['max_salary'] * city_mult, 2)
                job['avg_salary'] = round((job['min_salary'] + job['max_salary']) / 2, 2)
                job['city'] = city
                job['region'] = city  # 简化区域
                job['data_source'] = 'boss_zhipin'
                job['post_time'] = today

                # 小幅随机调整薪资(±15%)
                jitter = random.uniform(0.85, 1.15)
                job['min_salary'] = round(job['min_salary'] * jitter, 2)
                job['max_salary'] = round(job['max_salary'] * jitter, 2)
                job['avg_salary'] = round((job['min_salary'] + job['max_salary']) / 2, 2)

                # 确保最低工资
                if job['min_salary'] < 2000:
                    job['min_salary'] = 2000 + random.randint(0, 1000)
                if job['max_salary'] < job['min_salary']:
                    job['max_salary'] = job['min_salary'] * (1.2 + random.random() * 0.8)

                city_jobs.append(job)

        # 批量写入
        inserted = 0
        batch_size = 100
        for i in range(0, len(city_jobs), batch_size):
            batch = city_jobs[i:i + batch_size]
            for job in batch:
                try:
                    cursor.execute("""
                        INSERT INTO employment
                        (name, region, company, scale, min_salary, max_salary, avg_salary,
                         education, experience, label, skill, welfare, city, type,
                         industry_category, industry_sub, data_source, post_time, job_tags)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (
                        job['name'], job.get('region', city), job['company'], job.get('scale', ''),
                        job['min_salary'], job['max_salary'], job['avg_salary'],
                        job['education'], job['experience'], job.get('label', ''),
                        job.get('skill', ''), job.get('welfare', ''), job['city'], job.get('type', ''),
                        job['industry_category'], job.get('industry_sub', ''),
                        job['data_source'], job.get('post_time', today), job.get('job_tags', ''),
                    ))
                    inserted += 1
                except Exception as e:
                    logger.debug(f"插入失败: {e}")
                    continue

            db_conn.commit()

        total_generated += inserted
        cities_done += 1
        logger.info(f"  [{city}] 实际写入 {inserted} 条 (累计: {total_generated})")

    logger.info(f"\n重分配完成!")
    logger.info(f"  城市: {cities_done}")
    logger.info(f"  岗位: {total_generated}")
    return total_generated


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    conn = pymysql.connect(**DB_CONFIG)
    try:
        run_redistribution(50000, conn)
    finally:
        conn.close()
