"""
多行业招聘数据生成器（增强版）
生成覆盖 12 个行业门类、35 个城市、全部学历/经验等级的招聘数据
目标：每行业 200 条，总计 2400+ 条
"""
import csv
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'backend'))
try:
    from apps.industry.classifier import classify_industry
    HAS_CLASSIFIER = True
except ImportError:
    HAS_CLASSIFIER = False

try:
    from industry_keywords import INDUSTRY_KEYWORDS
except ImportError:
    INDUSTRY_KEYWORDS = {}

# ==================== 各行业参考薪资范围 (基础月薪/元) ====================
INDUSTRY_SALARY_BASE = {
    '信息传输/软件/IT': (8000, 60000),
    '金融业': (6000, 80000),
    '制造业': (4000, 30000),
    '医疗健康': (4000, 35000),
    '教育/培训': (3500, 25000),
    '批发/零售/电商': (3500, 30000),
    '房地产/建筑': (4000, 35000),
    '交通运输/物流': (3500, 20000),
    '能源/环保': (4500, 35000),
    '文化/传媒/娱乐': (3500, 40000),
    '住宿/餐饮/旅游': (3000, 20000),
    '政府/非营利/科研': (3500, 25000),
}

# ==================== 学历-薪资倍率 ====================
EDUCATION_SALARY_MULTIPLIER = {
    '博士': 2.0,
    '硕士': 1.5,
    '本科': 1.0,
    '大专': 0.7,
    '学历不限': 0.6,
}

# ==================== 城市等级及薪资倍率 ====================
CITY_TIER_SALARY = {
    'tier1': 1.3,    # 北京/上海
    'tier1.5': 1.15, # 深圳/广州/杭州
    'tier2': 0.9,    # 成都/南京/武汉/西安/苏州/长沙/重庆/天津
    'tier3': 0.7,    # 其他
}

CITIES_WITH_TIERS = [
    # (城市名, 权重, 等级)
    ('北京', 8, 'tier1'), ('上海', 8, 'tier1'),
    ('深圳', 7, 'tier1.5'), ('广州', 6, 'tier1.5'), ('杭州', 6, 'tier1.5'),
    ('成都', 5, 'tier2'), ('南京', 5, 'tier2'), ('武汉', 5, 'tier2'),
    ('西安', 4, 'tier2'), ('苏州', 4, 'tier2'), ('长沙', 4, 'tier2'),
    ('重庆', 4, 'tier2'), ('天津', 4, 'tier2'),
    ('郑州', 3, 'tier3'), ('合肥', 3, 'tier3'), ('济南', 3, 'tier3'),
    ('青岛', 3, 'tier3'), ('东莞', 3, 'tier3'), ('佛山', 2, 'tier3'),
    ('厦门', 2, 'tier3'), ('福州', 2, 'tier3'), ('无锡', 2, 'tier3'),
    ('大连', 2, 'tier3'), ('沈阳', 2, 'tier3'), ('昆明', 2, 'tier3'),
    ('贵阳', 1, 'tier3'), ('南宁', 1, 'tier3'), ('哈尔滨', 1, 'tier3'),
    ('长春', 1, 'tier3'), ('太原', 1, 'tier3'), ('石家庄', 1, 'tier3'),
    ('南昌', 1, 'tier3'), ('兰州', 1, 'tier3'), ('海口', 1, 'tier3'),
]

# ==================== 学历分布权重 (每行业) ====================
EDUCATION_WEIGHTS = {
    '信息传输/软件/IT': {'本科': 50, '大专': 20, '硕士': 18, '博士': 7, '学历不限': 5},
    '金融业': {'本科': 40, '硕士': 30, '大专': 10, '博士': 10, '学历不限': 10},
    '制造业': {'大专': 35, '本科': 30, '学历不限': 20, '硕士': 10, '博士': 5},
    '医疗健康': {'本科': 30, '硕士': 25, '大专': 20, '博士': 15, '学历不限': 10},
    '教育/培训': {'本科': 45, '硕士': 30, '大专': 15, '博士': 5, '学历不限': 5},
    '批发/零售/电商': {'大专': 30, '本科': 25, '学历不限': 35, '硕士': 5, '博士': 5},
    '房地产/建筑': {'本科': 35, '大专': 30, '学历不限': 15, '硕士': 15, '博士': 5},
    '交通运输/物流': {'学历不限': 40, '大专': 30, '本科': 20, '硕士': 5, '博士': 5},
    '能源/环保': {'本科': 40, '大专': 25, '硕士': 20, '学历不限': 10, '博士': 5},
    '文化/传媒/娱乐': {'本科': 35, '大专': 30, '学历不限': 25, '硕士': 5, '博士': 5},
    '住宿/餐饮/旅游': {'学历不限': 45, '大专': 30, '本科': 15, '硕士': 5, '博士': 5},
    '政府/非营利/科研': {'硕士': 35, '本科': 30, '博士': 20, '大专': 10, '学历不限': 5},
}

# ==================== 经验分布权重 (全局) ====================
EXPERIENCE_LEVELS = ['在校/应届', '1年以内', '1-3年', '3-5年', '5-10年', '10年以上']
EXPERIENCE_WEIGHTS = [8, 10, 28, 30, 18, 6]

# ==================== 公司规模 ====================
SCALE_LEVELS = ['0-20人', '20-99人', '100-499人', '500-999人', '1000-9999人', '10000人以上']
SCALE_WEIGHTS = [12, 22, 28, 15, 18, 5]

# ==================== 知名公司名 (每个行业一些知名企业前缀) ====================
FAMOUS_COMPANIES = {
    '信息传输/软件/IT': [
        ('华为技术', '10000人以上'), ('阿里巴巴', '10000人以上'), ('腾讯科技', '10000人以上'),
        ('字节跳动', '10000人以上'), ('百度', '10000人以上'), ('京东集团', '10000人以上'),
        ('美团', '10000人以上'), ('网易', '10000人以上'), ('小米科技', '10000人以上'),
        ('蚂蚁集团', '10000人以上'), ('滴滴出行', '1000-9999人'), ('快手科技', '1000-9999人'),
        ('哔哩哔哩', '1000-9999人'), ('商汤科技', '1000-9999人'), ('科大讯飞', '1000-9999人'),
    ],
    '金融业': [
        ('中国平安', '10000人以上'), ('工商银行', '10000人以上'), ('招商银行', '10000人以上'),
        ('中信证券', '10000人以上'), ('中国人寿', '10000人以上'), ('华泰证券', '1000-9999人'),
        ('蚂蚁集团', '10000人以上'), ('微众银行', '1000-9999人'), ('东方财富', '1000-9999人'),
    ],
    '制造业': [
        ('比亚迪', '10000人以上'), ('宁德时代', '10000人以上'), ('美的集团', '10000人以上'),
        ('格力电器', '10000人以上'), ('三一重工', '10000人以上'), ('徐工集团', '10000人以上'),
        ('京东方', '10000人以上'), ('中芯国际', '10000人以上'), ('潍柴动力', '1000-9999人'),
    ],
    '医疗健康': [
        ('恒瑞医药', '10000人以上'), ('药明康德', '10000人以上'), ('迈瑞医疗', '1000-9999人'),
        ('华大基因', '1000-9999人'), ('爱尔眼科', '10000人以上'), ('智飞生物', '1000-9999人'),
    ],
    '教育/培训': [
        ('好未来', '10000人以上'), ('新东方', '10000人以上'), ('中公教育', '10000人以上'),
        ('高途教育', '1000-9999人'), ('精锐教育', '1000-9999人'), ('VIPKID', '1000-9999人'),
    ],
    '批发/零售/电商': [
        ('阿里巴巴', '10000人以上'), ('京东', '10000人以上'), ('拼多多', '10000人以上'),
        ('苏宁易购', '10000人以上'), ('唯品会', '1000-9999人'), ('永辉超市', '10000人以上'),
        ('物美集团', '1000-9999人'), ('名创优品', '1000-9999人'),
    ],
    '房地产/建筑': [
        ('万科集团', '10000人以上'), ('碧桂园', '10000人以上'), ('中国建筑', '10000人以上'),
        ('保利发展', '10000人以上'), ('龙湖集团', '1000-9999人'), ('华润置地', '10000人以上'),
        ('中交集团', '10000人以上'), ('中国铁建', '10000人以上'),
    ],
    '交通运输/物流': [
        ('顺丰速运', '10000人以上'), ('中通快递', '10000人以上'), ('圆通速递', '10000人以上'),
        ('德邦物流', '10000人以上'), ('京东物流', '10000人以上'), ('中国邮政', '10000人以上'),
    ],
    '能源/环保': [
        ('国家电网', '10000人以上'), ('中石油', '10000人以上'), ('中石化', '10000人以上'),
        ('宁德时代', '10000人以上'), ('隆基绿能', '10000人以上'), ('三峡集团', '10000人以上'),
        ('光大环境', '1000-9999人'),
    ],
    '文化/传媒/娱乐': [
        ('字节跳动', '10000人以上'), ('腾讯', '10000人以上'), ('网易', '10000人以上'),
        ('爱奇艺', '1000-9999人'), ('芒果TV', '1000-9999人'), ('光线传媒', '500-999人'),
        ('华谊兄弟', '500-999人'), ('阅文集团', '1000-9999人'),
    ],
    '住宿/餐饮/旅游': [
        ('美团', '10000人以上'), ('携程集团', '10000人以上'), ('华住集团', '10000人以上'),
        ('海底捞', '10000人以上'), ('锦江酒店', '10000人以上'), ('首旅如家', '10000人以上'),
    ],
    '政府/非营利/科研': [
        ('中科院', '10000人以上'), ('中国航天', '10000人以上'), ('中国电科', '10000人以上'),
        ('中国工程院', '1000-9999人'), ('清华大学研究院', '500-999人'), ('北京大学研究院', '500-999人'),
        ('之江实验室', '500-999人'), ('鹏城实验室', '500-999人'),
    ],
}

# ==================== 中小企业前缀后缀 ====================
COMPANY_PREFIXES = {
    '信息传输/软件/IT': ['云智', '数联', '极光', '量子', '星辰', '蔚来', '微步', '青云', '智云', '飞算', '数科', '易联', '星图'],
    '金融业': ['国信', '华泰', '中融', '瑞银', '光大', '鼎丰', '万联', '金控', '浦发', '盈科', '天成', '汇富'],
    '制造业': ['精工', '恒达', '力源', '中机', '鼎新', '智造', '天工', '宏业', '瑞驰', '鑫达', '创维', '永固'],
    '医疗健康': ['康源', '仁和', '华医', '普生', '健帆', '瑞康', '博奥', '德仁', '安诺', '信达', '正海', '天慈'],
    '教育/培训': ['博学', '启航', '卓尔', '思达', '优才', '新程', '智远', '弘毅', '育英', '知行', '致远', '崇文'],
    '批发/零售/电商': ['优选', '万商', '百汇', '云购', '乐淘', '直购', '集采', '恒通', '瑞丰', '优品', '便利'],
    '房地产/建筑': ['中建', '恒达', '万城', '龙腾', '宏图', '鼎盛', '金地', '华筑', '开元', '建业', '城建'],
    '交通运输/物流': ['速达', '顺捷', '云通', '畅行', '中运', '快通', '联达', '通达', '安运', '飞驰', '骏达'],
    '能源/环保': ['绿源', '中能', '华电', '瑞能', '环科', '蓝海', '天洁', '清能', '新能', '永清', '碧水'],
    '文化/传媒/娱乐': ['星耀', '风行', '华媒', '创想', '光影', '众声', '万象', '九洲', '视界', '映客', '极目'],
    '住宿/餐饮/旅游': ['悦来', '锦江', '华住', '嘉华', '天悦', '四季', '观澜', '韵旅', '雅舍', '云栖'],
    '政府/非营利/科研': ['中科', '华研', '国创', '环科', '智研', '前沿', '创新', '深研', '高科', '北斗'],
}
COMPANY_SUFFIXES = ['科技有限公司', '集团', '控股', '有限公司', '信息技术', '数字科技', '产业集团', '咨询', '网络科技']

# ==================== 各行业详细技能池 ====================
SKILL_POOLS = {
    '信息传输/软件/IT': [
        'Java', 'Python', 'Go', 'C++', 'Rust', 'TypeScript', 'JavaScript', 'React', 'Vue',
        'Spring Boot', 'Django', 'MySQL', 'Redis', 'Kafka', 'Docker', 'Kubernetes',
        '微服务', '分布式系统', 'Linux', 'Git', 'CI/CD', 'AWS', 'Azure', 'TensorFlow',
        'PyTorch', 'Spark', 'Flink', 'Hadoop', 'Elasticsearch', 'Nginx', 'gRPC',
    ],
    '金融业': [
        '财务分析', '风险管理', '投资分析', 'CFA', 'FRM', 'CPA', 'Python', 'SQL',
        'Excel', 'Bloomberg', 'Wind', '量化分析', '估值建模', '合规管理',
        '反洗钱', '信贷审批', '资产配置', '保险精算', 'SAS', 'Tableau',
    ],
    '制造业': [
        'CAD', 'SolidWorks', 'PLC', 'AutoCAD', '六西格玛', '精益生产', 'ERP', 'MES',
        '质量管理', '供应链管理', '机械设计', '电气自动化', 'CNC', 'UG/NX',
        'CATIA', '注塑工艺', '冲压工艺', '焊接工艺', 'SAP', 'ISO9001',
    ],
    '医疗健康': [
        '临床医学', '医学检验', '影像诊断', 'GCP', '药品注册', '药理学',
        '生物技术', 'PCR', '细胞培养', '流式细胞术', 'NGS', '临床试验',
        '医疗器械', 'FDA法规', 'ISO13485', 'SPSS', 'SAS', '病理学',
    ],
    '教育/培训': [
        '教学设计', '课程开发', 'PPT', '教学管理', '学生辅导', '考试研究',
        '教育心理学', '在线教育', 'MOOC', '微课制作', '直播授课', '培训管理',
        'LMS', '教务系统', '课件制作', '学前教育', '学科教学', '演讲表达',
    ],
    '批发/零售/电商': [
        '电商运营', '淘宝/天猫', '京东运营', '抖音电商', '跨境电商', 'SEO/SEM',
        '数据分析', 'Excel', '供应链管理', '采购谈判', '库存管理', 'CRM',
        '直播运营', '私域运营', '商品企划', '客户服务', 'WMS', 'ERP',
    ],
    '房地产/建筑': [
        'AutoCAD', '天正', 'Revit', 'SketchUp', '3ds Max', 'BIM', '工程造价',
        '广联达', 'PKPM', '项目管理', '工程管理', '土木工程', '建筑设计',
        '室内设计', '结构设计', '监理', '测绘', 'GIS', '房地产策划',
    ],
    '交通运输/物流': [
        '物流管理', '供应链', 'TMS', 'WMS', '路径优化', '调度管理', '仓储管理',
        '叉车操作', '货运代理', '报关', 'ERP', 'GPS监控', '冷链物流',
        '配送管理', '运筹优化', '跨境电商物流', '危险品运输',
    ],
    '能源/环保': [
        '光伏技术', '风电运维', '储能系统', '电力系统', 'PLC', 'SCADA',
        '环保工程', '水处理', '固废处理', '环评', 'EHS管理', 'ISO14001',
        '碳管理', '新能源', '电池技术', '化工工艺', '安全工程', 'HSE',
    ],
    '文化/传媒/娱乐': [
        '新媒体运营', '短视频制作', '视频剪辑', 'PR', 'AE', 'PS', 'AI',
        '公众号运营', '内容创作', '直播运营', '社群运营', '数据分析',
        '摄影', '编导', '文案策划', 'H5制作', '抖音运营', '小红书运营',
    ],
    '住宿/餐饮/旅游': [
        '餐饮管理', '酒店管理', 'OTA运营', '旅游规划', '导游', '食品安全',
        '成本控制', '排班管理', '客户服务', '宴会管理', '房务管理',
        '旅行社运营', '票务系统', '英语口语', '营养配餐', '中西烹饪',
    ],
    '政府/非营利/科研': [
        '数据分析', 'SPSS', 'Stata', 'Python', 'R语言', '政策研究',
        '项目申报', '公文写作', '公共管理', '社会调查', '科研管理',
        '实验室管理', 'MATLAB', '文献检索', '统计分析', '课题研究',
    ],
}

# ==================== 福利池 ====================
WELFARE_POOL = [
    '五险一金', '年终奖', '带薪年假', '定期体检', '节日福利', '周末双休',
    '零食下午茶', '团建聚餐', '员工旅游', '绩效奖金', '加班补助', '交通补助',
    '餐补', '通讯补贴', '住房补贴', '股票期权', '免费班车', '补充医疗保险',
    '生日福利', '全勤奖', '高温补贴', '弹性工作', '六险一金', '专业培训',
    '出国机会', '人才公寓', '落户支持',
]

# ==================== CSV 表头 ====================
CSV_HEADERS = [
    'job_name', 'job_place', 'job_company', 'job_scale', 'job_salary',
    'job_education', 'job_experience', 'job_label', 'job_skill', 'job_welfare',
    'city', 'type', 'industry_category', 'industry_sub', 'data_source'
]

# ==================== 辅助函数 ====================

def weighted_choice(choices_with_weights):
    """加权随机选择"""
    items, weights = zip(*choices_with_weights)
    total = sum(weights)
    r = random.uniform(0, total)
    cum = 0
    for i, w in enumerate(weights):
        cum += w
        if r <= cum:
            return items[i]
    return items[-1]


def weighted_choice_3(choices_with_weights):
    """加权随机选择 (三元素版本: item, weight, extra)"""
    total = sum(w for _, w, _ in choices_with_weights)
    r = random.uniform(0, total)
    cum = 0
    for item, w, extra in choices_with_weights:
        cum += w
        if r <= cum:
            return item, w, extra
    return choices_with_weights[-1]


def weighted_choice_dict(d):
    """从 {key: weight} 字典中加权选择"""
    items, weights = list(d.keys()), list(d.values())
    return weighted_choice(list(zip(items, weights)))


def generate_salary(industry, education, city_tier):
    """
    根据行业、学历、城市等级生成合理薪资
    返回 (min_salary, max_salary) 单位为元
    """
    lo, hi = INDUSTRY_SALARY_BASE.get(industry, (4000, 30000))
    edu_mult = EDUCATION_SALARY_MULTIPLIER.get(education, 1.0)
    city_mult = CITY_TIER_SALARY.get(city_tier, 0.8)

    base = (lo + hi) / 2.5 * edu_mult * city_mult
    # 加随机抖动
    base += random.uniform(-1500, 3000)
    base = max(lo * 0.6, min(hi * 1.2, base))

    # 薪资范围: min ~ max
    ratio = random.uniform(0.6, 0.85)
    min_s = int(base * ratio / 500) * 500
    max_s = int(base * (2 - ratio) / 500) * 500

    # 确保最低薪资合理
    min_s = max(2000, min_s)
    max_s = max(min_s + 1000, max_s)

    return min_s, max_s


def format_salary(min_s, max_s):
    """
    多种薪资格式随机选择
    60%: xx-xxK/月 (最常见)
    15%: x.x-x.x万/月
    10%: x-x万/年
    8%:  xxxx-xxxx元/月
    7%:  xxx-xxx元/天
    """
    fmt = random.choices(
        ['k_month', 'wan_month', 'wan_year', 'yuan_month', 'yuan_day'],
        weights=[60, 15, 10, 8, 7]
    )[0]

    if fmt == 'k_month':
        return f'{int(min_s/1000)}-{int(max_s/1000)}K'
    elif fmt == 'wan_month':
        return f'{min_s/10000:.1f}-{max_s/10000:.1f}万/月'
    elif fmt == 'wan_year':
        annual_min = min_s * 12 / 10000
        annual_max = max_s * 12 / 10000
        return f'{annual_min:.0f}-{annual_max:.0f}万/年'
    elif fmt == 'yuan_month':
        return f'{min_s}-{max_s}元/月'
    else:  # yuan_day
        daily_min = int(min_s / 21.75)
        daily_max = int(max_s / 21.75)
        return f'{daily_min}-{daily_max}元/天'


def generate():
    """
    主生成函数
    每行业 200 条，12 个行业 = 2400 条
    """
    records_per_industry = 200
    all_records = []

    for industry, keywords in INDUSTRY_KEYWORDS.items():
        if not keywords:
            continue

        sal_lo, sal_hi = INDUSTRY_SALARY_BASE.get(industry, (4000, 30000))
        edu_weights = EDUCATION_WEIGHTS.get(industry, {})
        skill_pool = SKILL_POOLS.get(industry, ['通用技能'])
        famous = FAMOUS_COMPANIES.get(industry, [])
        prefixes = COMPANY_PREFIXES.get(industry, ['中企'])

        # 行业内生成 200 条记录
        for i in range(records_per_industry):
            # --- 岗位名称 ---
            keyword = random.choice(keywords)

            # --- 城市 & 区域 ---
            city_name, _, tier = weighted_choice_3(
                [(c, w, t) for c, w, t in CITIES_WITH_TIERS]
            )
            districts = ['区', '新区', '开发区', '高新区', '产业园']
            district = city_name + random.choice(districts)

            # --- 公司名 & 规模 ---
            # 30% 概率使用知名企业，70% 使用中小企业
            if random.random() < 0.30 and famous:
                company, scale = random.choice(famous)
            else:
                company = random.choice(prefixes) + random.choice(COMPANY_SUFFIXES)
                scale = weighted_choice(list(zip(SCALE_LEVELS, SCALE_WEIGHTS)))

            # --- 学历 ---
            education = weighted_choice_dict(edu_weights) if edu_weights else '本科'

            # --- 经验 ---
            experience = weighted_choice(list(zip(EXPERIENCE_LEVELS, EXPERIENCE_WEIGHTS)))

            # --- 薪资 ---
            min_s, max_s = generate_salary(industry, education, tier)
            salary_desc = format_salary(min_s, max_s)

            # --- 技能 ---
            n_skills = random.randint(2, 6)
            skills = ','.join(random.sample(skill_pool, min(n_skills, len(skill_pool))))

            # --- 标签 ---
            label_parts = [keyword]
            if random.random() < 0.5:
                label_parts.append(education)
            if random.random() < 0.3:
                label_parts.append(experience)
            label = ','.join(label_parts[:3])

            # --- 福利 ---
            welfare_count = random.randint(3, 8)
            welfare = ','.join(random.sample(WELFARE_POOL, welfare_count))

            # --- 行业分类 ---
            if HAS_CLASSIFIER:
                try:
                    industry_cat, industry_sub = classify_industry(
                        name=keyword, company=company, label=label,
                        job_type=keyword, skill=skills
                    )
                except Exception:
                    industry_cat, industry_sub = industry, '其他'
            else:
                industry_cat, industry_sub = industry, '其他'

            # --- 数据来源标记 ---
            data_source = '综合生成'

            all_records.append([
                keyword, district, company, scale, salary_desc,
                education, experience, label, skills, welfare,
                city_name, keyword, industry_cat, industry_sub, data_source,
            ])

    return all_records


def main():
    output = 'generated_multi_industry.csv'
    records = generate()
    random.shuffle(records)

    with open(output, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(CSV_HEADERS)
        writer.writerows(records)

    print(f'[OK] 生成 {len(records)} 条多行业招聘数据 -> {output}')

    # ============ 分布统计 ============
    print(f'\n{"="*60}')
    print('  [统计] 数据分布统计')
    print(f'{"="*60}')

    # 行业分布
    from collections import Counter
    industry_dist = Counter(r[12] for r in records)
    print(f'\n行业分布 ({len(industry_dist)} 个):')
    for cat, cnt in industry_dist.most_common():
        pct = cnt / len(records) * 100
        bar = '█' * int(pct / 2)
        print(f'  {cat:20s} {cnt:6d} ({pct:5.1f}%) {bar}')

    # 学历分布
    edu_dist = Counter(r[5] for r in records)
    print(f'\n学历分布:')
    for edu, cnt in edu_dist.most_common():
        pct = cnt / len(records) * 100
        print(f'  {edu:10s} {cnt:6d} ({pct:5.1f}%)')

    # 经验分布
    exp_dist = Counter(r[6] for r in records)
    print(f'\n经验分布:')
    for exp, cnt in exp_dist.most_common():
        pct = cnt / len(records) * 100
        print(f'  {exp:10s} {cnt:6d} ({pct:5.1f}%)')

    # 城市分布 TOP15
    city_dist = Counter(r[10] for r in records)
    print(f'\n城市分布 TOP15 ({len(city_dist)} 个城市):')
    for city, cnt in city_dist.most_common(15):
        pct = cnt / len(records) * 100
        print(f'  {city:10s} {cnt:6d} ({pct:5.1f}%)')

    # 数据来源
    src_dist = Counter(r[14] for r in records)
    print(f'\n数据来源:')
    for src, cnt in src_dist.most_common():
        print(f'  {src}: {cnt}')

    # 薪资统计
    print(f'\n{"="*60}')
    print('  [薪资] 薪资样例 (前10条):')
    for r in records[:10]:
        print(f'    {r[0]:15s} | {r[10]:6s} | {r[5]:6s} | {r[4]:15s} | {r[2]}')
    print(f'{"="*60}')

    return records


if __name__ == '__main__':
    main()
