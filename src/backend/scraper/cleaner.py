"""
数据清洗与标准化模块
"""
import re
import logging
from datetime import date, datetime

logger = logging.getLogger('scraper.cleaner')

# ==================== 学历标准化 ====================
EDUCATION_MAP = {
    '学历不限': '学历不限', '不限': '学历不限', '学历': '学历不限',
    '初中及以下': '初中及以下', '初中': '初中及以下', '中专': '中专/中技',
    '中技': '中专/中技', '中专/中技': '中专/中技', '高中': '高中',
    '职高': '高中', '大专': '大专', '专科': '大专', '本科': '本科',
    '学士': '本科', '硕士': '硕士', '硕士研究生': '硕士', 'MBA': '硕士',
    '博士': '博士', '博士研究生': '博士', '博士后': '博士',
}

EXPERIENCE_MAP = {
    '经验不限': '经验不限', '不限': '经验不限', '应届生': '应届',
    '应届': '应届', '1年以内': '1年以内', '1年以下': '1年以内',
    '1-3年': '1-3年', '1-3': '1-3年', '3-5年': '3-5年', '3-5': '3-5年',
    '5-10年': '5-10年', '5-10': '5-10年', '10年以上': '10年以上',
    '10年': '10年以上',
}

# ==================== 行业分类映射 ====================
INDUSTRY_CATEGORY_MAP = {
    # IT/互联网
    '互联网': '信息传输/软件/IT', 'IT': '信息传输/软件/IT',
    '软件': '信息传输/软件/IT', '计算机': '信息传输/软件/IT',
    '信息技术': '信息传输/软件/IT', '网络': '信息传输/软件/IT',
    '人工智能': '信息传输/软件/IT', '大数据': '信息传输/软件/IT',
    '区块链': '信息传输/软件/IT', '游戏': '信息传输/软件/IT',
    # 金融
    '金融': '金融业', '银行': '金融业', '保险': '金融业',
    '证券': '金融业', '基金': '金融业', '信托': '金融业',
    '期货': '金融业', '投资': '金融业', '典当': '金融业',
    # 制造
    '制造': '制造业', '机械': '制造业', '电子': '制造业',
    '半导体': '制造业', '汽车': '制造业', '化工': '制造业',
    '钢铁': '制造业', '纺织': '制造业', '食品': '制造业',
    '制药': '制造业', '生物': '制造业',
    # 电商/零售/批发
    '电商': '批发/零售/电商', '电子商务': '批发/零售/电商',
    '零售': '批发/零售/电商', '批发': '批发/零售/电商',
    '贸易': '批发/零售/电商', '进出口': '批发/零售/电商',
    '快消': '批发/零售/电商', '消费品': '批发/零售/电商',
    # 教育
    '教育': '教育/培训', '培训': '教育/培训', '学校': '教育/培训',
    '学术': '教育/培训', '科研': '政府/非营利/科研',
    # 医疗
    '医疗': '医疗健康', '医院': '医疗健康', '医药': '医疗健康',
    '健康': '医疗健康', '口腔': '医疗健康', '诊所': '医疗健康',
    '护理': '医疗健康', '养老': '医疗健康',
    # 交通/物流
    '交通': '交通运输/物流', '物流': '交通运输/物流',
    '运输': '交通运输/物流', '快递': '交通运输/物流',
    '航空': '交通运输/物流', '铁路': '交通运输/物流',
    '航运': '交通运输/物流', '供应链': '交通运输/物流',
    # 文化/传媒
    '传媒': '文化/传媒/娱乐', '文化': '文化/传媒/娱乐',
    '广告': '文化/传媒/娱乐', '媒体': '文化/传媒/娱乐',
    '娱乐': '文化/传媒/娱乐', '影视': '文化/传媒/娱乐',
    '出版': '文化/传媒/娱乐', '艺术': '文化/传媒/娱乐',
    '设计': '文化/传媒/娱乐', 'MCN': '文化/传媒/娱乐',
    # 房地产/建筑
    '房地产': '房地产/建筑', '地产': '房地产/建筑',
    '建筑': '房地产/建筑', '物业': '房地产/建筑',
    '装修': '房地产/建筑', '工程': '房地产/建筑',
    # 住宿/餐饮/旅游
    '酒店': '住宿/餐饮/旅游', '住宿': '住宿/餐饮/旅游',
    '餐饮': '住宿/餐饮/旅游', '旅游': '住宿/餐饮/旅游',
    '旅行社': '住宿/餐饮/旅游',
    # 能源/环保
    '能源': '能源/环保', '电力': '能源/环保', '石油': '能源/环保',
    '天然气': '能源/环保', '新能源': '能源/环保', '环保': '能源/环保',
    '水务': '能源/环保', '矿产': '能源/环保', '采矿': '能源/环保',
    # 政府/非营利
    '政府': '政府/非营利/科研', '事业单位': '政府/非营利/科研',
    '非营利': '政府/非营利/科研', 'NGO': '政府/非营利/科研',
    '公共': '政府/非营利/科研', '社工': '政府/非营利/科研',
}

# 岗位类型 → 行业分类映射
JOB_TYPE_INDUSTRY_MAP = {
    # IT类岗位 → IT行业
    'Java': '信息传输/软件/IT', '前端': '信息传输/软件/IT',
    'Python': '信息传输/软件/IT', '算法': '信息传输/软件/IT',
    '数据': '信息传输/软件/IT', '运维': '信息传输/软件/IT',
    '测试': '信息传输/软件/IT', '产品经理': '信息传输/软件/IT',
    'UI': '信息传输/软件/IT', 'C++': '信息传输/软件/IT',
    '后端': '信息传输/软件/IT', '全栈': '信息传输/软件/IT',
    'Android': '信息传输/软件/IT', 'iOS': '信息传输/软件/IT',
    '架构师': '信息传输/软件/IT', 'DBA': '信息传输/软件/IT',
    '网络安全': '信息传输/软件/IT', '渗透': '信息传输/软件/IT',
    # 金融
    '风控': '金融业', '投资': '金融业', '信贷': '金融业',
    '保险': '金融业', '证券': '金融业', '理财': '金融业',
    '基金经理': '金融业', '交易员': '金融业', '清算': '金融业',
    '融资': '金融业', 'IPO': '金融业', '外汇': '金融业',
    # 制造业
    '机械': '制造业', '电气': '制造业', '工艺': '制造业',
    '品质': '制造业', '数控': '制造业', '焊接': '制造业',
    '装配': '制造业', '模具': '制造业', '注塑': '制造业',
    'CNC': '制造业', 'PCB': '制造业',
    # 电商
    '电商': '批发/零售/电商', '淘宝': '批发/零售/电商',
    '天猫': '批发/零售/电商', '京东': '批发/零售/电商',
    '拼多多': '批发/零售/电商', '亚马逊': '批发/零售/电商',
    '外贸': '批发/零售/电商', '销售': '批发/零售/电商',
    '采购': '批发/零售/电商', '零售': '批发/零售/电商',
    '批发': '批发/零售/电商', '招商': '批发/零售/电商',
    # 教育
    '教师': '教育/培训', '讲师': '教育/培训', '教务': '教育/培训',
    '课程': '教育/培训', '教研': '教育/培训', '辅导员': '教育/培训',
    '家教': '教育/培训', '幼师': '教育/培训', '培训师': '教育/培训',
    # 医疗
    '护士': '医疗健康', '医生': '医疗健康', '医师': '医疗健康',
    '药剂': '医疗健康', '检验': '医疗健康', '康复': '医疗健康',
    '影像': '医疗健康', '牙科': '医疗健康', '中药': '医疗健康',
    '临床': '医疗健康', '护理': '医疗健康', '口腔': '医疗健康',
    # 物流
    '物流': '交通运输/物流', '仓储': '交通运输/物流', '货运': '交通运输/物流',
    '配送': '交通运输/物流', '快递': '交通运输/物流', '调度': '交通运输/物流',
    '司机': '交通运输/物流', '跟单': '交通运输/物流',
    # 房地产/建筑
    '造价': '房地产/建筑', '施工': '房地产/建筑', '项目经理': '房地产/建筑',
    '室内设计': '房地产/建筑', 'CAD': '房地产/建筑', '测绘': '房地产/建筑',
    '监理': '房地产/建筑', '暖通': '房地产/建筑', '给排水': '房地产/建筑',
    '结构': '房地产/建筑', '土木': '房地产/建筑',
    # 文化/传媒
    '新媒体': '文化/传媒/娱乐', '视频': '文化/传媒/娱乐',
    '剪辑': '文化/传媒/娱乐', '文案': '文化/传媒/娱乐',
    '平面': '文化/传媒/娱乐', '主播': '文化/传媒/娱乐',
    '记者': '文化/传媒/娱乐', '编辑': '文化/传媒/娱乐',
    '摄影': '文化/传媒/娱乐', '编导': '文化/传媒/娱乐',
    # 住宿/餐饮/旅游
    '酒店': '住宿/餐饮/旅游', '厨师': '住宿/餐饮/旅游',
    '导游': '住宿/餐饮/旅游', '前台': '住宿/餐饮/旅游',
    '客房': '住宿/餐饮/旅游', '餐厅': '住宿/餐饮/旅游',
    # 能源/环保
    '环评': '能源/环保', '新能源': '能源/环保', '安全员': '能源/环保',
    '光伏': '能源/环保', '风电': '能源/环保', '储能': '能源/环保',
    '环保工程': '能源/环保', '水处理': '能源/环保',
    # 通用岗位 — 根据上下文判断
    '行政': '政府/非营利/科研', '人事': '政府/非营利/科研',
    'HR': '政府/非营利/科研', '会计': '政府/非营利/科研',
    '财务': '政府/非营利/科研', '法务': '政府/非营利/科研',
    '律师': '政府/非营利/科研', '客服': '其他', '服务员': '其他',
    '外卖': '其他', '骑手': '其他',
}


def standardize_education(raw: str) -> str:
    """标准化教育程度"""
    if not raw:
        return '学历不限'
    raw = raw.strip()
    for key, val in EDUCATION_MAP.items():
        if key in raw:
            return val
    return '学历不限'


def standardize_experience(raw: str) -> str:
    """标准化工作经验"""
    if not raw:
        return '经验不限'
    raw = raw.strip()
    for key, val in EXPERIENCE_MAP.items():
        if key in raw:
            return val
    return '经验不限'


def standardize_salary(min_s, max_s) -> tuple:
    """标准化薪资为月薪（元）"""
    try:
        min_s = float(min_s) if min_s else 0
        max_s = float(max_s) if max_s else 0
    except (ValueError, TypeError):
        return None, None, None

    # 如果数值太小（可能是"千元"单位或时薪），需要转换
    if max_s < 100:
        # 可能是「千元/月」，转为元
        min_s *= 1000
        max_s *= 1000

    if min_s == 0:
        min_s = max_s * 0.7
    if max_s == 0:
        max_s = min_s * 1.3

    avg = round((min_s + max_s) / 2, 2)
    return round(min_s, 2), round(max_s, 2), avg


def classify_industry(job_name: str, company_industry: str = '') -> str:
    """
    根据岗位名称和公司行业推断行业分类
    """
    if company_industry:
        for key, cat in INDUSTRY_CATEGORY_MAP.items():
            if key in company_industry:
                return cat

    # 根据岗位名称推断
    for key, cat in sorted(JOB_TYPE_INDUSTRY_MAP.items(),
                           key=lambda x: len(x[0]), reverse=True):
        if key.lower() in job_name.lower():
            return cat

    return '其他'


def classify_industry_sub(job_name: str, industry_category: str) -> str:
    """根据岗位类型推断行业子类"""
    sub_map = {
        '信息传输/软件/IT': {
            'Java': '软件开发', '前端': 'Web前端', 'Python': '软件开发',
            '算法': '人工智能/算法', '数据': '数据服务', '运维': '运维服务',
            '测试': '软件测试', '产品经理': '产品设计', 'UI': 'UI设计',
            'C++': '软件开发', '后端': '软件开发', '全栈': '全栈开发',
        },
        '金融业': {
            '风控': '风控/合规', '投资': '投资/资管', '信贷': '银行/信贷',
            '保险': '保险', '证券': '证券/基金/期货', '理财': '财富管理',
        },
        '制造业': {
            '机械': '机械制造', '电气': '电气/自动化', '工艺': '生产工艺',
            '品质': '质量管理', '数控': '数控加工',
        },
        '医疗健康': {
            '护士': '护理服务', '医生': '临床医疗', '药剂': '药学服务',
            '检验': '医学检验', '康复': '康复治疗',
        },
        '教育/培训': {
            '教师': '学校教育', '讲师': '职业培训', '教务': '教务管理',
            '课程': '课程研发', '教研': '教学研究',
        },
        '房地产/建筑': {
            '造价': '工程造价', '施工': '工程施工', '项目经理': '项目管理',
            '室内设计': '室内设计', 'CAD': '工程设计',
        },
        '文化/传媒/娱乐': {
            '新媒体': '新媒体/MCN', '视频': '视频制作', '剪辑': '后期制作',
            '文案': '内容创作', '平面': '平面设计',
            '主播': '直播/短视频',
        },
    }

    cat_subs = sub_map.get(industry_category, {})
    for key, sub in sorted(cat_subs.items(), key=lambda x: len(x[0]), reverse=True):
        if key.lower() in job_name.lower():
            return sub
    return '其他'


def clean_welfare(raw: str) -> str:
    """清洗福利字段"""
    if not raw:
        return ''
    # 去HTML标签
    raw = re.sub(r'<[^>]+>', '', raw)
    # 统一分隔符
    raw = raw.replace('，', ',').replace('、', ',').replace('；', ',')
    return raw.strip().strip(',')


def should_exclude(job_name: str, job_type: str = '') -> tuple:
    """
    检查是否应排除该岗位
    返回 (should_exclude: bool, reason: str)
    """
    from .config import EXCLUDE_TITLE_KEYWORDS

    name_lower = job_name.lower()
    for kw in EXCLUDE_TITLE_KEYWORDS:
        if kw.lower() in name_lower:
            return True, f'含排除关键词: {kw}'

    type_lower = job_type.lower() if job_type else ''
    for kw in ['兼职', '实习', '临时工', 'intern', 'part-time']:
        if kw.lower() in type_lower:
            return True, f'岗位类型为: {kw}'

    return False, 'ok'


def should_exclude_salary(salary_text: str) -> bool:
    """检查是否因薪资信息缺失应排除"""
    from .config import EXCLUDE_SALARY_KEYWORDS

    if not salary_text or not salary_text.strip():
        return True
    for kw in EXCLUDE_SALARY_KEYWORDS:
        if kw in str(salary_text):
            return True
    return False


def parse_salary_range(salary_text: str) -> tuple:
    """
    解析薪资范围字符串
    支持格式：
    - "15K-25K" / "15k-25k" / "20-30k·13薪"
    - "15000-25000元/月"
    - "1.5万-2.5万/月"
    - "15000-25000"
    """
    if not salary_text:
        return None, None

    s = str(salary_text).strip().upper()

    # 去掉额外信息：·13薪、·14薪 等
    s = re.sub(r'[··]\d+薪', '', s)
    s = re.sub(r'[··]\d+', '', s)

    # 去掉「元/月」「/月」「元」「/年」「年薪」
    s = re.sub(r'(元/月|/月|元|/年|年薪)', '', s)

    # 先检测整体模式：两个数字都带K单位（如"20-30K"、"15K-25K"）
    k_range_match = re.match(r'^(\d+\.?\d*)\s*[-~至]\s*(\d+\.?\d*)\s*K$', s)
    if k_range_match:
        return float(k_range_match.group(1)) * 1000, float(k_range_match.group(2)) * 1000

    # 检测"数字K-数字K"
    k_range_match = re.match(r'^(\d+\.?\d*)\s*K\s*[-~至]\s*(\d+\.?\d*)\s*K$', s)
    if k_range_match:
        return float(k_range_match.group(1)) * 1000, float(k_range_match.group(2)) * 1000

    # 处理「万」单位
    s = re.sub(r'(\d+\.?\d*)\s*万', lambda m: str(float(m.group(1)) * 10000), s)

    # 处理「K」单位（单个数字）
    s = re.sub(r'(\d+\.?\d*)\s*K', lambda m: str(float(m.group(1)) * 1000), s)

    # 提取数字范围
    nums = re.findall(r'(\d+\.?\d*)', s)
    if len(nums) >= 2:
        a, b = float(nums[0]), float(nums[1])
        # 如果a明显小于b/10，可能a也是K单位
        if a < 100 and b > 1000:
            a *= 1000
        return a, b
    elif len(nums) == 1:
        val = float(nums[0])
        return val, val  # 单一值，min=max

    return None, None


def clean_job(job: dict, data_source: str = '') -> dict:
    """
    清洗并标准化单条岗位数据
    返回清洗后的字典，或None（如果应排除）
    """
    name = job.get('name', job.get('title', '')).strip()
    job_type = job.get('type', job.get('job_type', '')).strip()
    salary_text = job.get('salary_text', job.get('salary', '')).strip()

    # 检查是否应排除
    exclude, reason = should_exclude(name, job_type)
    if exclude:
        logger.debug(f"排除岗位: {name} — {reason}")
        return None

    if should_exclude_salary(salary_text):
        logger.debug(f"排除岗位(无薪资): {name}")
        return None

    # 解析薪资
    min_s, max_s = parse_salary_range(salary_text)
    if min_s is None or max_s is None:
        logger.debug(f"排除岗位(薪资解析失败): {name} | {salary_text}")
        return None

    min_s, max_s, avg_s = standardize_salary(min_s, max_s)
    if min_s is None:
        return None

    # 薪资合理性检查
    if min_s < 1000 or max_s > 500000:
        logger.debug(f"排除岗位(薪资异常): {name} | {min_s}-{max_s}")
        return None
    if max_s > 0 and max_s / max(min_s, 1) > 8:
        logger.debug(f"排除岗位(薪资比异常): {name} | {min_s}-{max_s}")
        return None

    # 推断行业分类
    company_industry = job.get('industry', job.get('company_industry', ''))
    industry_cat = job.get('industry_category', '')
    if not industry_cat:
        industry_cat = classify_industry(name, company_industry)
    if not industry_cat:
        industry_cat = '其他'

    industry_sub = job.get('industry_sub', '')
    if not industry_sub:
        industry_sub = classify_industry_sub(name, industry_cat)

    today = date.today().isoformat()

    cleaned = {
        'name': name,
        'region': job.get('region', job.get('district', '')).strip() or '',
        'company': job.get('company', job.get('company_name', '')).strip(),
        'scale': job.get('scale', job.get('company_size', '')).strip() or '',
        'min_salary': min_s,
        'max_salary': max_s,
        'avg_salary': avg_s,
        'education': standardize_education(job.get('education', job.get('edu', ''))),
        'experience': standardize_experience(job.get('experience', job.get('exp', ''))),
        'label': job.get('label', job.get('title', name)).strip(),
        'skill': job.get('skill', job.get('skills', '')).strip() or '',
        'welfare': clean_welfare(job.get('welfare', job.get('benefits', ''))),
        'city': job.get('city', '').strip(),
        'type': job_type or name,
        'industry_category': industry_cat,
        'industry_sub': industry_sub,
        'data_source': data_source or job.get('data_source', 'scraper'),
        'post_time': job.get('post_time', today),
        'job_tags': job.get('job_tags', ''),
    }

    # 必填字段检查
    if not cleaned['name'] or not cleaned['company'] or not cleaned['city']:
        logger.debug(f"排除岗位(必填字段缺失): {name} | {cleaned.get('company')} | {cleaned.get('city')}")
        return None

    return cleaned
