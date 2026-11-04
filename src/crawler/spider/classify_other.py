"""
Re-classify '其他' records using company name + skills for industry inference
"""
import sys, os, pymysql, pandas as pd, numpy as np, shutil, re
from datetime import datetime
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'backend'))
from apps.industry.classifier import classify_industry, _classify_sub

HDFS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../data/hdfs/recruitment')

# Extended company-name-based industry keywords
COMPANY_INDUSTRY_KW = {
    '信息传输/软件/IT': [
        '科技', '软件', '信息', '数据', '网络', '数字', '互联', '智能',
        'IT', '云计算', '通讯', '通信', '电商', '半导体', '电子科技',
        '数码', '计算机', '系统集成', '互联网', '在线', 'Tech',
        '信科', '数科', '智联', '智科', '云', '码', '程',
    ],
    '金融业': [
        '银行', '证券', '保险', '基金', '投资', '金融', '信托', '期货',
        '担保', '典当', '资本', '资产', '支付', '金控',
    ],
    '制造业': [
        '制造', '工厂', '集团', '实业', '工业', '机械', '设备', '电子',
        '电器', '汽车', '零部件', '模具', '注塑', '冲压', '铸造', '锻造',
        '化工', '化学', '纺织', '服装', '食品', '饮料', '钢铁', '金属',
        '光电', '精密', '数控', 'CNC', '加工',
    ],
    '医疗健康': [
        '医药', '制药', '药', '医疗', '医院', '生物', '健康', '基因',
        '细胞', '免疫', '诊断', '器械', '康养', '体检', '口腔', '眼科',
        '中医', '康复', '护理',
    ],
    '教育/培训': [
        '教育', '培训', '学校', '学院', '大学', '课程', '留学', '家教',
        '辅导', '考研', '考公', '艺术', '体育', '驾校', '职教',
    ],
    '批发/零售/电商': [
        '零售', '批发', '电商', '商城', '超市', '百货', '贸易', '进出口',
        '外贸', '商贸', '供应链', '连锁', '专卖', '购物',
    ],
    '房地产/建筑': [
        '房地产', '建筑', '工程', '建设', '置业', '物业', '装饰', '装修',
        '建材', '水泥', '混凝土', '设计院', '勘察', '监理', '施工',
        '地产', '楼盘', '开发', '土建', '路桥',
    ],
    '交通运输/物流': [
        '物流', '运输', '快递', '货运', '航空', '铁路', '港口', '海运',
        '公路', '配送', '仓储', '搬家', '出租', '公交', '地铁',
    ],
    '能源/环保': [
        '能源', '电力', '光伏', '风电', '水电', '核电', '储能', '电池',
        '锂电', '石油', '天然气', '煤炭', '矿产', '环保', '水务',
        '碳中和', '新能源', '燃气', '热力',
    ],
    '文化/传媒/娱乐': [
        '传媒', '广告', '影视', '文化', '娱乐', '出版', '游戏', '动漫',
        '音乐', '演出', '艺术', '设计', '品牌', '营销', '公关',
        'MCN', '直播', '短视频',
    ],
    '住宿/餐饮/旅游': [
        '酒店', '餐饮', '旅游', '饭店', '宾馆', '民宿', '旅行', '景区',
        '度假', '温泉', '酒吧', '咖啡', '烘培',
    ],
    '政府/非营利/科研': [
        '研究院', '研究所', '设计院', '科学院', '实验室', '检测', '认证',
        '协会', '学会', '基金会', '慈善', '公益', '政府', '事业',
    ],
}

# Skills that strongly indicate industry
SKILL_INDUSTRY = {
    '政府/非营利/科研': ['SPSS', 'Stata', 'MATLAB', '研究', '课题', '论文', '项目申报', '政策',
                     '统计分析', '专利', '知识产权', '研究员'],
    '医疗健康': ['NGS', 'PCR', 'CRA', 'CRC', 'FDA', 'GCP', '药物', '临床', '药学', '药理',
                 '细胞培养', '分子生物学', '免疫', '蛋白'],
    '信息传输/软件/IT': ['CI/CD', 'Kubernetes', 'Docker', '微服务', 'Nginx', 'Redis',
                      'TypeScript', 'Go', 'Rust', 'GraphQL', 'REST', 'API'],
    '房地产/建筑': ['AutoCAD', 'BIM', 'GIS', '造价', '施工图', '结构设计', '暖通', '给排水'],
    '金融业': ['CFA', 'FRM', '风控', '量化', '估值', '投行'],
    '文化/传媒/娱乐': ['PR', '剪辑', '拍摄', '编导', '直播', '短视频', 'AE', 'PS', 'AI设计'],
}

def classify_by_company(company):
    """Classify based on company name keywords"""
    if not company or pd.isna(company):
        return None
    company = str(company)
    scores = {}
    for industry, keywords in COMPANY_INDUSTRY_KW.items():
        score = 0
        for kw in keywords:
            if kw in company:
                score += len(kw)
        if score > 0:
            scores[industry] = score
    if scores:
        return max(scores, key=scores.get)
    return None

def classify_by_skill(skill_text):
    """Classify based on skill keywords"""
    if not skill_text or pd.isna(skill_text):
        return None
    skill_text = str(skill_text)
    scores = {}
    for industry, keywords in SKILL_INDUSTRY.items():
        score = 0
        for kw in keywords:
            if kw.lower() in skill_text.lower():
                score += len(kw)
        if score > 0:
            scores[industry] = score
    if scores:
        return max(scores, key=scores.get)
    return None

def enhanced_classify(name, company, label, job_type, skill):
    """Enhanced classification: try standard classifier first, then company/skill fallback"""
    cat, sub = classify_industry(
        name=str(name or ''),
        company=str(company or ''),
        label=str(label or ''),
        job_type=str(job_type or ''),
        skill=str(skill or ''),
    )
    if cat != '其他':
        return cat, sub

    # Fallback 1: Company name
    cat = classify_by_company(company)
    if cat:
        sub = _classify_sub(cat, f'{name} {label} {job_type} {skill}')
        return cat, sub

    # Fallback 2: Skills
    cat = classify_by_skill(skill)
    if cat:
        sub = _classify_sub(cat, f'{name} {label} {job_type} {skill}')
        return cat, sub

    # Fallback 3: Combined skill + label + name
    cat = classify_by_skill(f'{skill} {label} {name}')
    if cat:
        sub = _classify_sub(cat, f'{name} {label} {job_type} {skill}')
        return cat, sub

    return '其他', '其他'

# ================ MAIN ================
conn = pymysql.connect(host='127.0.0.1', user='root', password=os.environ.get('DB_PASSWORD', ''),
                       database='db_spark_job_b', charset='utf8mb4')

print('Loading records marked as 其他...')
cur = conn.cursor()
cur.execute("SELECT * FROM employment WHERE industry_category = '其他'")
cols = [desc[0] for desc in cur.description]
records = [dict(zip(cols, row)) for row in cur.fetchall()]
print(f'Found: {len(records)}')

stats = Counter()
reclassified = 0
cur_upd = conn.cursor()

for i, r in enumerate(records):
    cat, sub = enhanced_classify(
        r.get('name'), r.get('company'), r.get('label'),
        r.get('type'), r.get('skill')
    )
    if cat != '其他':
        cur_upd.execute('UPDATE employment SET industry_category=%s, industry_sub=%s WHERE id=%s',
                       (cat, sub, r['id']))
        reclassified += 1
    stats[cat] += 1

    if (i + 1) % 2000 == 0:
        conn.commit()
        print(f'  {i+1}/{len(records)} - {reclassified} reclassified')

conn.commit()

print(f'\nReclassified: {reclassified}/{len(records)} ({100*reclassified/len(records):.1f}%)')
print('Still 其他:', stats.get('其他', 0))

print('\nNew distribution of former 其他:')
for cat, cnt in stats.most_common():
    print(f'  {cat}: {cnt}')

# Full distribution
cur.execute('SELECT industry_category, COUNT(*) FROM employment GROUP BY industry_category ORDER BY COUNT(*) DESC')
print('\nUpdated full distribution:')
for r in cur.fetchall():
    print(f'  {r[0]}: {r[1]}')

# Sync HDFS
print('\nSyncing to HDFS...')
backup = HDFS_DIR + '_pre_otherfix_' + datetime.now().strftime('%Y%m%d_%H%M%S')
if os.path.exists(HDFS_DIR):
    shutil.move(HDFS_DIR, backup)
os.makedirs(HDFS_DIR, exist_ok=True)

df_all = pd.read_sql('SELECT * FROM employment', conn)
for city, group in df_all.groupby('city'):
    cname = str(city) if not pd.isna(city) and str(city).strip() else 'unknown'
    safe = cname.replace('/', '_').replace('\\', '_').replace(':', '_')
    d = os.path.join(HDFS_DIR, f'city={safe}')
    os.makedirs(d, exist_ok=True)
    group.to_csv(os.path.join(d, 'part-00000.csv'), index=False, encoding='utf-8-sig')

with open(os.path.join(HDFS_DIR, '_SUCCESS'), 'w') as f:
    f.write('')

# Count remaining 其他
still_other = stats.get('其他', 0)
cur.execute("SELECT name, COUNT(*) FROM employment WHERE industry_category='其他' GROUP BY name ORDER BY COUNT(*) DESC LIMIT 15")
print('\nRemaining 其他 job names:')
for r in cur.fetchall():
    print(f'  {r[0]}: {r[1]}')

conn.close()
print('Done!')
