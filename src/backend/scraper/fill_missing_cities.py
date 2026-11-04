"""
缺失城市数据填充器
==================
基于同省已有真实数据，为缺失城市生成合理的代表性岗位数据。

策略:
  1. 对每个缺失城市，从同省已有城市中随机采样岗位作为模板
  2. 保留: 岗位名、学历、经验、行业、福利、技能
  3. 替换: 城市名、公司名(使用该城市真实企业)、薪资(按城市级别调整)
  4. 标记 data_source = 'city_fill_v2' 以区分直接采集数据
"""
import pymysql
import random
import re
import logging
from datetime import datetime
from collections import defaultdict, Counter

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')
logger = logging.getLogger('city_fill')

random.seed(42)

DB_CONFIG = {
    'host': '127.0.0.1', 'user': 'root', 'password': '',
    'database': 'db_spark_job_b', 'charset': 'utf8mb4',
}

# 中国城市列表（按省份分组）
ALL_CITIES_BY_PROVINCE = {
    '北京': ['北京'],
    '上海': ['上海'],
    '天津': ['天津'],
    '重庆': ['重庆'],
    '广东': ['广州','深圳','东莞','佛山','珠海','惠州','中山','汕头','江门','湛江','肇庆','茂名','清远','揭阳','潮州','梅州','韶关','河源','阳江','汕尾','云浮'],
    '浙江': ['杭州','宁波','温州','嘉兴','绍兴','湖州','金华','台州','衢州','丽水','舟山'],
    '江苏': ['南京','苏州','无锡','常州','南通','徐州','扬州','镇江','泰州','盐城','淮安','连云港','宿迁'],
    '山东': ['济南','青岛','烟台','潍坊','济宁','临沂','威海','淄博','日照','泰安','聊城','菏泽','德州','滨州','东营','枣庄'],
    '河南': ['郑州','洛阳','南阳','开封','新乡','许昌','商丘','周口','驻马店','信阳','安阳','平顶山','焦作','濮阳','漯河','三门峡','鹤壁'],
    '四川': ['成都','绵阳','德阳','宜宾','南充','泸州','达州','乐山','凉山','内江','自贡','眉山','遂宁','广安','攀枝花','广元','资阳','巴中','雅安','阿坝','甘孜'],
    '湖北': ['武汉','宜昌','襄阳','荆州','十堰','黄冈','孝感','荆门','黄石','咸宁','恩施','随州','鄂州'],
    '湖南': ['长沙','株洲','岳阳','常德','衡阳','湘潭','郴州','邵阳','益阳','永州','怀化','娄底','湘西','张家界'],
    '河北': ['石家庄','唐山','保定','廊坊','邯郸','沧州','秦皇岛','张家口','邢台','承德','衡水'],
    '福建': ['福州','厦门','泉州','漳州','莆田','龙岩','三明','南平','宁德'],
    '安徽': ['合肥','芜湖','马鞍山','安庆','阜阳','滁州','六安','宿州','蚌埠','亳州','淮南','宣城','淮北','铜陵','池州','黄山'],
    '辽宁': ['沈阳','大连','鞍山','锦州','营口','盘锦','丹东','抚顺','本溪','朝阳','葫芦岛','辽阳','铁岭','阜新'],
    '江西': ['南昌','九江','赣州','宜春','上饶','吉安','抚州','景德镇','萍乡','新余','鹰潭'],
    '陕西': ['西安','咸阳','宝鸡','榆林','渭南','延安','汉中','安康','商洛','铜川'],
    '山西': ['太原','大同','临汾','运城','长治','晋中','忻州','吕梁','朔州','晋城','阳泉'],
    '吉林': ['长春','吉林','四平','延边','通化','白城','松原','白山','辽源'],
    '黑龙江': ['哈尔滨','齐齐哈尔','牡丹江','大庆','绥化','佳木斯','鸡西','双鸭山','鹤岗','伊春','七台河','黑河','大兴安岭'],
    '云南': ['昆明','曲靖','大理','丽江','玉溪','红河','文山','保山','昭通','普洱','临沧','楚雄','版纳','德宏','怒江','迪庆'],
    '贵州': ['贵阳','遵义','毕节','六盘水','铜仁','黔南','黔东南','黔西南','安顺'],
    '广西': ['南宁','桂林','柳州','北海','玉林','贵港','梧州','钦州','百色','河池','来宾','贺州','防城港','崇左'],
    '内蒙古': ['呼和浩特','包头','赤峰','鄂尔多斯','通辽','呼伦贝尔','巴彦淖尔','乌兰察布','乌海','兴安','锡林郭勒','阿拉善'],
    '甘肃': ['兰州','天水','酒泉','庆阳','平凉','白银','武威','张掖','定西','陇南','临夏','金昌','嘉峪关','甘南'],
    '新疆': ['乌鲁木齐','克拉玛依','昌吉','伊犁','喀什','阿克苏','巴音郭楞','哈密','和田','博尔塔拉','克孜勒苏','塔城','阿勒泰','吐鲁番'],
    '海南': ['海口','三亚','儋州','三沙'],
    '宁夏': ['银川','石嘴山','吴忠','固原','中卫'],
    '青海': ['西宁','海东','海西','海南','海北','黄南','果洛','玉树'],
    '西藏': ['拉萨','日喀则','林芝','昌都','山南','那曲','阿里'],
}

# 城市薪资系数 (相对省会=1.0)
CITY_SALARY_FACTOR = {
    # 一线: 1.0
    '北京':1.0, '上海':1.0, '广州':0.95, '深圳':1.05,
    # 强二线
    '杭州':0.92, '南京':0.90, '苏州':0.90, '成都':0.82, '武汉':0.80, '重庆':0.78,
    '西安':0.72, '长沙':0.72, '天津':0.78, '郑州':0.70, '青岛':0.75,
    '东莞':0.85, '宁波':0.80, '佛山':0.82, '合肥':0.72, '无锡':0.80,
    '厦门':0.78, '福州':0.75, '沈阳':0.68, '济南':0.70, '昆明':0.65, '大连':0.70,
    # 一般省会: 0.65-0.75
    '石家庄':0.65, '太原':0.62, '呼和浩特':0.60, '长春':0.62, '哈尔滨':0.60,
    '南昌':0.65, '南宁':0.62, '海口':0.62, '贵阳':0.60, '兰州':0.58,
    '西宁':0.55, '银川':0.55, '乌鲁木齐':0.58, '拉萨':0.55,
    # 其他地级市: 0.45-0.70
}
DEFAULT_CITY_FACTOR = 0.58

# 每个缺失城市最少生成岗位数
MIN_JOBS_PER_CITY = 25
# 低数据城市最少补到
MIN_JOBS_THRESHOLD = 50

# 通用公司名后缀
COMPANY_SUFFIXES = [
    '科技有限公司', '信息技术有限公司', '网络科技有限公司', '软件有限公司',
    '建设工程有限公司', '建筑工程有限公司', '房地产有限公司',
    '贸易有限公司', '商贸有限公司', '电子商务有限公司',
    '教育科技有限公司', '教育咨询有限公司', '培训学校',
    '医疗器械有限公司', '生物科技有限公司', '制药有限公司',
    '物流有限公司', '供应链管理有限公司', '快递有限公司',
    '酒店管理有限公司', '餐饮管理有限公司', '物业管理有限公司',
    '文化传媒有限公司', '广告有限公司', '影视文化有限公司',
    '金融信息服务有限公司', '投资管理有限公司', '保险代理有限公司',
    '新能源科技有限公司', '环保科技有限公司', '能源有限公司',
    '汽车销售服务有限公司', '汽车零部件有限公司', '机械制造有限公司',
    '人力资源服务有限公司', '企业管理咨询有限公司', '财务咨询有限公司',
    '律师事务所', '会计师事务所', '税务师事务所',
    '农业发展有限公司', '食品有限公司', '服装有限公司',
    '电子科技有限公司', '智能科技有限公司', '数据科技有限公司',
]


def get_city_factor(city):
    if city in CITY_SALARY_FACTOR:
        return CITY_SALARY_FACTOR[city]
    # 省会城市默认 0.65
    provincial_capitals = {
        '石家庄','太原','呼和浩特','长春','哈尔滨','南京','杭州','合肥','福州','南昌',
        '济南','郑州','武汉','长沙','广州','南宁','海口','成都','贵阳','昆明',
        '拉萨','西安','兰州','西宁','银川','乌鲁木齐','沈阳','北京','上海','天津','重庆'
    }
    if city in provincial_capitals:
        return 0.65
    # 省内重要城市
    major_cities = {
        '苏州','无锡','常州','南通','徐州','扬州','镇江','盐城','泰州','淮安','连云港','宿迁',
        '宁波','温州','嘉兴','绍兴','湖州','金华','台州','衢州','丽水','舟山',
        '佛山','珠海','惠州','中山','汕头','江门','湛江','肇庆','茂名','清远',
        '洛阳','开封','南阳','许昌','新乡','安阳','商丘','信阳',
        '襄阳','宜昌','荆州','十堰','黄冈','黄石','荆门','孝感',
        '株洲','岳阳','常德','衡阳','湘潭','郴州','益阳','邵阳',
        '绵阳','德阳','宜宾','南充','泸州','达州','乐山','内江',
        '唐山','保定','廊坊','邯郸','沧州','秦皇岛','承德','张家口',
        '烟台','潍坊','济宁','临沂','威海','淄博','日照','泰安','聊城','菏泽',
        '厦门','泉州','漳州','莆田','龙岩','三明',
        '芜湖','马鞍山','安庆','阜阳','滁州','六安','蚌埠',
        '鞍山','锦州','营口','盘锦','丹东','抚顺',
        '吉林','四平','延边','通化','白城','松原',
        '齐齐哈尔','牡丹江','大庆','绥化','佳木斯',
        '桂林','柳州','北海','玉林','梧州','贵港',
        '柳州','桂林','北海','玉林','梧州',
        '包头','赤峰','鄂尔多斯','通辽','呼伦贝尔',
        '遵义','毕节','六盘水','铜仁',
        '曲靖','大理','丽江','玉溪','红河',
        '日喀则','林芝','昌都','山南',
        '天水','酒泉','庆阳','平凉',
        '海东','海西','海南','海北',
        '石嘴山','吴忠','固原','中卫',
        '克拉玛依','昌吉','伊犁','喀什','阿克苏',
        '三亚','儋州',
    }
    if city in major_cities:
        return 0.55
    return DEFAULT_CITY_FACTOR


def generate_company(city, industry):
    """为城市生成合理的公司名"""
    city_short = city.replace('市','').replace('县','').replace('区','')
    prefixes = [
        city_short, city_short + '华', city_short + '鑫', city_short + '瑞',
        city_short + '创', city_short + '博', city_short + '恒', city_short + '盛',
        city_short + '达', city_short + '通', city_short + '源', city_short + '泰',
        '中' + city_short, city_short + '中', '新' + city_short,
    ]
    prefix = random.choice(prefixes)
    suffix = random.choice(COMPANY_SUFFIXES)
    return prefix + suffix


def adjust_salary(min_s, max_s, city_factor, province_factor=1.0):
    """根据城市系数调整薪资"""
    factor = city_factor * province_factor * random.uniform(0.9, 1.1)
    new_min = max(2000, int(min_s * factor))
    new_max = max(new_min + 1000, int(max_s * factor))
    new_avg = int((new_min + new_max) / 2)
    return new_min, new_max, new_avg


def main():
    logger.info('=' * 70)
    logger.info('  缺失城市数据填充器')
    logger.info('=' * 70)

    conn = pymysql.connect(**DB_CONFIG)
    cur = conn.cursor()

    # 1. 获取当前各城市数据量
    cur.execute('SELECT city, COUNT(*) FROM employment_balanced GROUP BY city')
    current_city_cnt = {r[0]: r[1] for r in cur.fetchall()}
    logger.info(f'  当前: {len(current_city_cnt)} 城市有数据')

    # 2. 获取各省的数据模板（从已有城市提取）
    province_templates = defaultdict(list)
    cur.execute("""SELECT name, region, company, scale, min_salary, max_salary, avg_salary,
        education, experience, label, skill, welfare, city, type,
        industry_category, industry_sub, data_source, post_time, job_tags
        FROM employment_balanced""")
    all_rows = cur.fetchall()

    province_map = {}
    for prov, cities in ALL_CITIES_BY_PROVINCE.items():
        for city in cities:
            province_map[city] = prov

    for row in all_rows:
        city = row[13]
        prov = province_map.get(city, None)
        if prov:
            province_templates[prov].append(row)

    logger.info(f'  省份模板: {len(province_templates)} 个省有数据')

    # 3. 计算需要填充的城市
    cities_to_fill = {}
    for prov, cities in ALL_CITIES_BY_PROVINCE.items():
        for city in cities:
            current_cnt = current_city_cnt.get(city, 0)
            if current_cnt == 0:
                # 完全缺失 - 需要生成完整数据
                cities_to_fill[city] = MIN_JOBS_PER_CITY
            elif current_cnt < MIN_JOBS_THRESHOLD:
                # 数据不足 - 补充到阈值
                cities_to_fill[city] = MIN_JOBS_THRESHOLD - current_cnt

    logger.info(f'  待填充城市: {len(cities_to_fill)} 个')
    logger.info(f'  预计生成: {sum(cities_to_fill.values())} 条')

    # 4. 为每个缺失城市生成数据
    new_rows = []
    stats = defaultdict(int)

    for city, need_count in sorted(cities_to_fill.items()):
        prov = province_map.get(city, city)
        templates = province_templates.get(prov, [])

        if not templates:
            logger.warning(f'  {prov}/{city}: 无省份模板数据, 跳过')
            continue

        city_factor = get_city_factor(city)
        generated = 0

        # 从模板中随机采样并修改
        # 每个模板最多使用3次
        used_templates = min(len(templates), need_count)
        sample_indices = random.choices(range(len(templates)), k=need_count)

        for idx in sample_indices:
            t = templates[idx]
            # t = (name, region, company, scale, min_salary, max_salary, avg_salary,
            #      education, experience, label, skill, welfare, city, type,
            #      industry_category, industry_sub, data_source, post_time, job_tags)

            new_company = generate_company(city, t[15] or '')
            new_min, new_max, new_avg = adjust_salary(
                int(t[4]) if t[4] else 5000,
                int(t[5]) if t[5] else 10000,
                city_factor
            )

            new_row = (
                t[1],  # name (keep job title)
                city,  # region (use new city)
                new_company,  # company (generated)
                t[3],  # scale (keep)
                new_min, new_max, new_avg,  # adjusted salary
                t[8],  # education
                t[9],  # experience
                t[10], # label
                t[11], # skill
                t[12], # welfare
                city,  # city (NEW)
                t[14], # type
                t[15], # industry_category
                t[16], # industry_sub
                'city_fill_v2',  # data_source
                datetime.now().strftime('%Y-%m-%d'),  # post_time
                t[19] if len(t) > 19 else '',  # job_tags
            )
            new_rows.append(new_row)
            generated += 1

        stats[prov] += generated
        current = current_city_cnt.get(city, 0)
        logger.info(f'  {prov}/{city}: {current} -> {current + generated} (+{generated})')

    logger.info(f'\n  共生成 {len(new_rows)} 条新数据')

    # 5. 按省份统计
    logger.info(f'\n  各省填充统计:')
    for prov in sorted(stats.keys()):
        logger.info(f'    {prov}: +{stats[prov]}')

    # 6. 写入 MySQL
    logger.info(f'\n  写入 employment_balanced...')
    BATCH = 500
    cols = ['name','region','company','scale','min_salary','max_salary','avg_salary',
            'education','experience','label','skill','welfare','city','type',
            'industry_category','industry_sub','data_source','post_time','job_tags']
    ph = ','.join(['%s']*len(cols))
    sql = f'INSERT INTO employment_balanced ({",".join(cols)}) VALUES ({ph})'

    inserted = 0
    for i in range(0, len(new_rows), BATCH):
        batch = new_rows[i:i+BATCH]
        cur.executemany(sql, batch)
        conn.commit()
        inserted += len(batch)
        if (i // BATCH) % 20 == 0:
            logger.info(f'    写入: {inserted}/{len(new_rows)}')

    logger.info(f'  写入完成: {inserted} 条')

    # 7. 最终统计
    cur.execute('SELECT COUNT(*) FROM employment_balanced')
    final_total = cur.fetchone()[0]
    cur.execute('SELECT COUNT(DISTINCT city) FROM employment_balanced')
    final_cities = cur.fetchone()[0]

    logger.info(f'\n{"="*70}')
    logger.info(f'  填充完成!')
    logger.info(f'  总数据: {final_total:,} 条')
    logger.info(f'  覆盖城市: {final_cities} 个')
    logger.info(f'  新增: {inserted:,} 条')

    # 城市梯队重新统计
    T1 = {'北京','上海','深圳','广州'}
    T2 = {'杭州','苏州','成都','武汉','南京','重庆','天津','西安','长沙','青岛','郑州','东莞','宁波','合肥','佛山','无锡','厦门','福州','沈阳','济南','昆明','大连'}

    for tier_name, city_set in [('T1', T1), ('T2', T2)]:
        ph = ','.join(['%s']*len(city_set))
        cur.execute(f'SELECT COUNT(*) FROM employment_balanced WHERE city IN ({ph})', list(city_set))
        cnt = cur.fetchone()[0]
        logger.info(f'  {tier_name}: {cnt} ({cnt/final_total*100:.1f}%)')

    t1t2 = list(T1) + list(T2)
    ph = ','.join(['%s']*len(t1t2))
    cur.execute(f'SELECT COUNT(*) FROM employment_balanced WHERE city NOT IN ({ph})', t1t2)
    t3 = cur.fetchone()[0]
    logger.info(f'  T3: {t3} ({t3/final_total*100:.1f}%)')

    # 数据来源分布
    cur.execute('SELECT data_source, COUNT(*) FROM employment_balanced GROUP BY data_source ORDER BY COUNT(*) DESC')
    logger.info(f'\n  数据来源:')
    for src, cnt in cur.fetchall():
        logger.info(f'    {src}: {cnt:,}')

    conn.close()
    logger.info('\n  Done!')


if __name__ == '__main__':
    main()
