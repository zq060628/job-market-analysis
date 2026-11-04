#!/usr/bin/env python3
"""
架构图 V4 — 严格匹配参考报告风格
=================================
配色：深海军蓝 #1F3E68 + 浅蓝灰填充 + 深灰文字
布局：Graphviz dot 自动排版 + 文档尺寸约束
风格：白底、细边框、浅色填充、单一蓝色系
"""

import graphviz, os
os.environ["PATH"] = r"C:\Program Files\Graphviz\bin;" + os.environ.get("PATH", "")
OUT = os.path.dirname(os.path.abspath(__file__))

# ── 参考报告配色 (Refined from reference docx) ─────────────
C = {
    'blue':      '#1F3E68',   # 深海军蓝 — 主色 (来自 image14)
    'blue_l':    '#E8EDF5',   # 浅蓝灰填充 — (来自 图片1: #CFD3F8 调暗)
    'blue_m':    '#3A5F8A',   # 中蓝 — 二级元素
    'accent':    '#C0392B',   # 红色 — 仅决策/警告节点
    'green':     '#1E8449',   # 绿色 — 成功/输出
    'green_l':   '#E8F5ED',   # 浅绿填充
    'orange':    '#D35400',   # 橙色 — 处理中
    'orange_l':  '#FDF2E9',   # 浅橙填充
    'purple':    '#7D3C98',   # 紫色 — AI/ML
    'purple_l':  '#F4ECF7',   # 浅紫填充
    'teal':      '#117A65',   # 青色 — 存储
    'teal_l':    '#E8F5F2',   # 浅青填充
    'dark':      '#1F3E68',   # 深色 (同蓝色)
    'gray':      '#95A5A6',   # 灰色 — 边框/箭头
    'text':      '#2C3E50',   # 深灰文字 (不用纯黑)
    'white':     '#FFFFFF',
    'bg':        '#FAFBFC',
}

# Map hex color values to light fills (used in subgraph cluster backgrounds)
L = {C['blue']: C['blue_l'], C['green']: C['green_l'],
     C['orange']: C['orange_l'], C['purple']: C['purple_l'],
     C['teal']: C['teal_l'], C['accent']: C['blue_l']}

# ── Graphviz 配置 ────────────────────────────────────────
GDEF = {
    'fontname': 'Microsoft YaHei', 'fontsize': '12',
    'fontcolor': C['text'], 'bgcolor': C['white'],
    'nodesep': '0.5', 'ranksep': '0.6', 'pad': '0.4',
    'dpi': '300', 'splines': 'polyline',
}

NDEF = {
    'fontname': 'Microsoft YaHei', 'fontsize': '10',
    'shape': 'box', 'style': 'filled,rounded',
    'penwidth': '1.2', 'margin': '0.12,0.08',
}

EDEF = {
    'fontname': 'Microsoft YaHei', 'fontsize': '8',
    'color': C['gray'], 'penwidth': '1.0',
}

def G(name, title='', pagesize='8,5.5', rankdir='TB', **kw):
    """Create size-constrained graph for document insertion."""
    g = graphviz.Digraph(name, format='png', engine='dot')
    g.attr(**{**GDEF, 'size': pagesize, 'rankdir': rankdir, **kw})
    g.attr('node', **NDEF); g.attr('edge', **EDEF)
    if title:
        g.node('_t', title, shape='plaintext', fontsize='16',
               fontcolor=C['blue'], fontname='Microsoft YaHei')
    return g

def node(g, name, label, color=C['blue'], fill=None, fs='10', tc=None, **kw):
    """REF-STYLE: Light fill, dark text, thin colored border."""
    fc = fill or C['blue_l']
    txt = tc or C['text']
    a = {'fillcolor': fc, 'color': color, 'fontcolor': txt, 'fontsize': fs,
         'fontname': 'Microsoft YaHei', 'shape': 'box', 'style': 'filled,rounded',
         'penwidth': '1.2', 'margin': '0.1,0.06'}
    a.update(kw)
    g.node(name, label, **a)

def diamond(g, name, label, **kw):
    """Decision diamond — only use accent/red for decisions."""
    a = {'shape': 'diamond', 'fillcolor': '#FDEDEC', 'color': C['accent'],
         'fontcolor': C['text'], 'fontsize': '10', 'fontname': 'Microsoft YaHei',
         'style': 'filled', 'penwidth': '1.5', 'margin': '0.08,0.04'}
    a.update(kw)
    g.node(name, label, **a)

def pill(g, name, label, color=C['blue'], **kw):
    """Start/end pill — filled, white text."""
    node(g, name, label, color=color, fill=color, tc='white', fs='10', **kw)

def edge(g, a, b, label='', color=None, pw='1.0', **kw):
    d = {'fontcolor': C['gray'], 'fontsize': '8', 'fontname': 'Microsoft YaHei',
         'penwidth': pw, 'color': color or C['gray']}
    d.update(kw)
    g.edge(a, b, label, **d)

def render(g, name):
    s = os.path.join(OUT, name)
    for f in ['pdf','png','svg']:
        g.render(filename=s, format=f, cleanup=True)
    print(f'  [OK] {name}')

# ═══════════════════════════════════════════════════════════
# FIG 19 — 系统总体架构 (rank=same, no clusters)
# ═══════════════════════════════════════════════════════════
print('[19] System Architecture')
g = G('fig19', '基于大数据的招聘数据分析与AI薪资预测系统 — 总体架构', '9,6')

# Helper: add a horizontal row of items under a header
prev_last = None
def add_row(g, hdr_name, hdr_label, clr, items, prev_last):
    node(g, hdr_name, hdr_label, clr, tc='white', fs='10')
    if prev_last:
        edge(g, prev_last, hdr_name, color='#FFFFFF00', pw='0')
    ep_ids = []
    for label in items:
        nid = f'{hdr_name}_{label[:8].replace(" ","")}'
        c = C['accent'] if ('AI' in label or 'Spark' in label or 'DeepSeek' in label) else clr
        node(g, nid, label, c, fs='8', fill=C['white'])
        edge(g, hdr_name, nid, color=c, pw='0.8')
        ep_ids.append(nid)
    with g.subgraph() as rs:
        rs.attr(rank='same')
        for nid in ep_ids:
            rs.node(nid)
    return ep_ids[-1]

prev_last = add_row(g,'L_pres','展示层',C['blue'],
    ['管理后台','数据大屏','ECharts图表','AI薪资预测','岗位推荐'], prev_last)
prev_last = add_row(g,'L_biz','业务逻辑层 (Django)',C['green'],
    ['用户模块','岗位模块','分析模块','预测模块','REST API'], prev_last)

# Data layer has 2 sub-rows
node(g,'L_data','数据存储与计算层',C['orange'],tc='white',fs='10')
edge(g, prev_last, 'L_data', color='#FFFFFF00', pw='0')
# Storage
ep_ids = []
for t in ['MySQL','HDFS','Redis','CSV/JSON']:
    nid = f'store_{t}'
    node(g, nid, t, C['orange'], fs='8', fill=C['white'])
    edge(g, 'L_data', nid, color=C['orange'], pw='0.8')
    ep_ids.append(nid)
with g.subgraph() as rs:
    rs.attr(rank='same')
    for nid in ep_ids:
        rs.node(nid)
# Compute
ep_ids2 = []
for t in ['Scrapy','Pandas','Spark','DeepSeek']:
    nid = f'comp_{t}'
    c = C['accent'] if t in ('Spark','DeepSeek') else C['orange']
    node(g, nid, t, c, fs='8', fill=C['white'])
    edge(g, 'L_data', nid, color=c, pw='0.8')
    ep_ids2.append(nid)
with g.subgraph() as rs:
    rs.attr(rank='same')
    for nid in ep_ids2:
        rs.node(nid)

render(g, 'fig19_system_architecture'); del g

# ═══════════════════════════════════════════════════════════
# FIG 20 — 功能模块结构 (rank=same approach)
# ═══════════════════════════════════════════════════════════
print('[20] Functional Modules')
g = G('fig20', '系统功能模块结构', '7,8')

pill(g,'root','招聘数据分析与可视化系统',C['blue'])

mods = [
    ('用户管理',C['blue'],['登录/注册','权限管理','个人信息']),
    ('数据管理',C['blue'],['数据采集','数据清洗','HDFS存储']),
    ('数据分析',C['blue'],['城市分析','薪资分析','行业统计']),
    ('可视化',C['green'],['ECharts图表','数据大屏','交互查询']),
    ('AI预测',C['purple'],['薪资预测','行业分类','岗位推荐']),
]
prev_last = None
for mname, clr, items in mods:
    hdr = f'M_{mname[:4]}'
    node(g, hdr, mname, clr, tc='white', fs='10')
    if prev_last:
        edge(g, prev_last, hdr, color='#FFFFFF00', pw='0')
    edge(g, 'root', hdr, color=clr, pw='0.8')
    ep_ids = []
    for item in items:
        nid = f'{mname[:4]}_{item[:6].replace(" ","")}'
        node(g, nid, item, clr, fs='8', fill=C['white'])
        edge(g, hdr, nid, color=clr, pw='0.8')
        ep_ids.append(nid)
    with g.subgraph() as rs:
        rs.attr(rank='same')
        for nid in ep_ids:
            rs.node(nid)
    prev_last = ep_ids[-1]

pill(g,'db','MySQL · HDFS · Redis — 数据存储',C['blue'])
edge(g, prev_last, 'db', color='#FFFFFF00', pw='0')
for hdr in ['M_用户','M_数据','M_数据','M_可视','M_AI预']:
    edge(g, hdr, 'db', color=C['gray'], pw='0.5')
render(g, 'fig20_functional_modules'); del g

# ═══════════════════════════════════════════════════════════
# FIG 21 — 数据采集流程
# ═══════════════════════════════════════════════════════════
print('[21] Data Collection Flow')
g = G('fig21', '数据采集流程', '5,8.5')
pill(g,'s','用户发起采集请求',C['blue'])
node(g,'ua','获取IP与User-Agent',C['blue']); edge(g,'s','ua')
diamond(g,'c1','UA是否合规?')
edge(g,'ua','c1')
node(g,'bad1','返回 404',C['accent'],C['blue_l']); edge(g,'c1','bad1','不合规',C['accent'])
node(g,'freq','检查请求频率',C['blue']); edge(g,'c1','freq','合规',C['green'])
diamond(g,'c2','频率超限?')
edge(g,'freq','c2')
node(g,'bad2','返回 404',C['accent'],C['blue_l']); edge(g,'c2','bad2','超限',C['accent'])
node(g,'scrape','Scrapy 采集数据',C['orange'],C['orange_l']); edge(g,'c2','scrape','未超限',C['green'])
node(g,'parse','解析HTML提取字段',C['orange'],C['orange_l']); edge(g,'scrape','parse')
node(g,'check','完整性校验',C['green'],C['green_l']); edge(g,'parse','check')
pill(g,'e','存入CSV/HDFS/MySQL',C['blue']); edge(g,'check','e')

render(g, 'fig21_data_collection_flow'); del g

# ═══════════════════════════════════════════════════════════
# FIG 22 — 数据清洗流水线
# ═══════════════════════════════════════════════════════════
print('[22] Data Cleaning Pipeline')
g = G('fig22', '数据清洗流水线', '9,4', 'TB')

stages = [
    ('s1','原始数据\n~3,000+条',C['accent']),
    ('s2','缺失值处理\n填充/替换',C['blue']),
    ('s3','格式标准化\n薪资拆分/规范化',C['blue']),
    ('s4','去重与校验\nIQR异常检测',C['orange']),
    ('s5','特征工程\n分词/分类',C['purple']),
    ('s6','清洗输出\n~2,961条',C['green']),
]
prev = None
for sid, slabel, clr in stages:
    node(g, sid, slabel, clr, fs='9')
    if prev: edge(g, prev, sid, color=clr, pw='1.5')
    prev = sid

g.node('tools','工具链: Pandas | NumPy | Spark SQL | Jieba | Scikit-learn | 正则',
       shape='plaintext',fontsize='9',fontcolor=C['gray'],fontname='Microsoft YaHei')
render(g, 'fig22_data_cleaning_pipeline'); del g

# ═══════════════════════════════════════════════════════════
# FIG 23 — Spark分析流程
# ═══════════════════════════════════════════════════════════
print('[23] Spark Analysis Flow')
g = G('fig23', 'Spark 数据分析计算流程', '8,7')

pill(g,'hdfs','HDFS 分布式文件存储',C['blue'])
node(g,'load','SparkSession → DataFrame',C['blue']); edge(g,'hdfs','load')

with g.subgraph(name='c_spark') as s:
    s.attr(label='Spark 分布式计算引擎', style='filled,rounded', color=C['orange'],
           fillcolor=C['orange_l'], fontcolor=C['orange'], fontsize='11', penwidth='2')
    spark = [('sp1','SparkSQL\n多维聚合'),('sp2','RDD\n数据转换'),('sp3','统计分析\n结果计算')]
    for sn,sl in spark:
        c = C['accent'] if '统计' in sl else C['orange']
        node(g, sn, sl, c, fs='9')

edge(g,'load','sp1'); edge(g,'sp1','sp2'); edge(g,'sp2','sp3')

node(g,'out','JSON → Django → ECharts',C['green'],C['green_l']); edge(g,'sp3','out')

dims = ['城市热度TOP20','城市薪资TOP10','岗位薪资','行业薪资','学历薪资','经验薪资','技能词频']
for i, d in enumerate(dims):
    nid = f'd{i}'
    node(g, nid, d, C['green'], fs='8', fill=C['white'])
    edge(g, 'sp3', nid, color=C['green'], pw='0.6')

render(g, 'fig23_spark_analysis_flow'); del g

# ═══════════════════════════════════════════════════════════
# FIG 24 — 可视化渲染流程
# ═══════════════════════════════════════════════════════════
print('[24] Visualization Pipeline')
g = G('fig24', '数据可视化渲染流程 (Django + ECharts)', '9,5.5', 'TB')

with g.subgraph(name='c_dj') as s:
    s.attr(label='Django 后端', style='filled,rounded', color=C['blue'],
           fillcolor=C['blue_l'], fontcolor=C['blue'], fontsize='11', penwidth='2')
    for n,t in [('dj1','View视图\n接收请求'),('dj2','ORM查询\n数据聚合'),
                ('dj3','Serializer\nJSON序列化'),('dj4','REST API\n响应')]:
        node(g, n, t, C['blue'], fs='8')

with g.subgraph(name='c_ec') as s:
    s.attr(label='ECharts 前端', style='filled,rounded', color=C['green'],
           fillcolor=C['green_l'], fontcolor=C['green'], fontsize='11', penwidth='2')
    for n,t in [('ec1','AJAX\n获取JSON'),('ec2','初始化\n配置项'),('ec3','Canvas\n渲染'),('ec4','交互\n响应')]:
        node(g, n, t, C['green'], fs='8')

edge(g,'dj1','dj2'); edge(g,'dj2','dj3'); edge(g,'dj3','dj4')
edge(g,'dj4','ec1','HTTP/JSON',C['blue'],'1.5')
edge(g,'ec1','ec2'); edge(g,'ec2','ec3'); edge(g,'ec3','ec4')

charts = ['柱状图','折线图','热力图','词云','箱线图','散点图','饼图','仪表盘']
for i, ct in enumerate(charts):
    node(g, f'ch{i}', ct, C['purple'], fs='7', fill=C['white'])
    edge(g, 'ec3', f'ch{i}', color=C['purple'], pw='0.5')

render(g, 'fig24_visualization_pipeline'); del g

# ═══════════════════════════════════════════════════════════
# FIG 25 — AI预测架构
# ═══════════════════════════════════════════════════════════
print('[25] AI Prediction Architecture')
g = G('fig25', 'AI 薪资预测架构 (DeepSeek)', '6,8')

pill(g,'inp','输入: 城市+岗位+学历+经验+技能',C['blue'])
node(g,'feat','特征工程: 历史数据检索+编码',C['blue']); edge(g,'inp','feat')

with g.subgraph(name='c_prompt') as s:
    s.attr(label='Prompt Engineering', style='filled,rounded', color=C['purple'],
           fillcolor=C['purple_l'], fontcolor=C['purple'], fontsize='11', penwidth='2')
    for n,t in [('pr1','Prompt模板\nFew-shot示例'),('pr2','上下文窗口\n案例召回'),
                ('pr3','JSON Schema\n输出约束')]:
        node(g, n, t, C['purple'], fs='8')

edge(g,'feat','pr1'); edge(g,'pr1','pr2'); edge(g,'pr2','pr3')

with g.subgraph(name='c_ds') as s:
    s.attr(label='DeepSeek 大模型推理', style='filled,rounded', color=C['accent'],
           fillcolor='#FDEDEC', fontcolor=C['accent'], fontsize='11', penwidth='2.5')
    node(g,'api','DeepSeek API\n→ JSON结构化输出',C['accent'],tc='white',fs='10')

edge(g,'pr3','api',color=C['accent'],pw='2')
node(g,'post','后处理: 置信度评估+合理性校验',C['green'],C['green_l']); edge(g,'api','post',color=C['accent'],pw='2')
pill(g,'out','输出: 薪资区间+置信度+影响因素',C['green']); edge(g,'post','out')
node(g,'show','ECharts 前端可视化展示',C['teal'],C['teal_l']); edge(g,'out','show')

render(g, 'fig25_ai_prediction_architecture'); del g

# ═══════════════════════════════════════════════════════════
# FIG 26 — ER图
# ═══════════════════════════════════════════════════════════
print('[26] Database ER Diagram')
g = G('fig26', '数据库实体关系图 (ER Diagram)', '8,7')

def er_entity(g, name, title, fields, color=C['blue']):
    rows = ''.join(f'<tr><td align="left" port="{f.split()[0]}"><font point-size="8">{f}</font></td></tr>' for f in fields)
    label = f'''<<table border="1" cellborder="0" cellspacing="0" cellpadding="3">
    <tr><td bgcolor="{color}"><font color="white" point-size="10"><b>{title}</b></font></td></tr>
    {rows}</table>>'''
    g.node(name, label, shape='plaintext')

er_entity(g,'emp','employment (就业信息)',[
    'PK id INT','name VARCHAR(255)','region VARCHAR(255)',
    'company VARCHAR(255)','avg_salary DECIMAL','education VARCHAR(50)',
    'experience VARCHAR(50)','skill TEXT','city VARCHAR(50)',
    'type VARCHAR(50)','FK industry_id INT'], C['blue'])

er_entity(g,'usr','auth_user (用户)',[
    'PK id INT','username VARCHAR(150)','password VARCHAR(128)',
    'email VARCHAR(254)','is_superuser TINYINT'], C['green'])

er_entity(g,'ind','industry_category (行业)',[
    'PK id INT','name VARCHAR(100)','code VARCHAR(50)',
    'FK parent_id INT'], C['purple'])

er_entity(g,'com','company (企业)',[
    'PK id INT','name VARCHAR(255)','scale VARCHAR(50)',
    'FK industry_id INT','stock_code VARCHAR(50)'], C['teal'])

er_entity(g,'res','resume (简历)',[
    'PK id INT','FK user_id INT','name VARCHAR(100)',
    'education VARCHAR(50)','skills TEXT'], C['orange'])

er_entity(g,'ivw','interview (面试)',[
    'PK id INT','FK user_id INT','FK job_id INT',
    'score DECIMAL','feedback TEXT'], C['accent'])

edge(g,'emp:industry_id','ind','N:1 行业',C['purple'])
edge(g,'res:user_id','usr','N:1 归属',C['orange'])
edge(g,'ivw:user_id','usr','N:1 面试',C['accent'])
edge(g,'ivw:job_id','emp','N:1 岗位',C['accent'])
edge(g,'emp:company','com','N:1 企业',C['teal'])
edge(g,'com:industry_id','ind','N:1 行业',C['purple'])

render(g, 'fig26_database_er_diagram'); del g

# ═══════════════════════════════════════════════════════════
# FIG 27 — 技术栈
# ═══════════════════════════════════════════════════════════
print('[27] Technology Stack')
g = G('fig27', '系统技术栈', '8,5.5', 'LR')

layers = [
    ('数据采集层',C['accent'],['Python 3.10+','Scrapy','Selenium','Requests','UA池','IP代理']),
    ('数据存储层',C['teal'],['MySQL 8.0','HDFS','Redis','CSV/JSON','Django ORM','PySpark I/O']),
    ('数据处理层',C['orange'],['Spark 3.x','SparkSQL','Pandas 2.x','NumPy/SciPy','Jieba分词']),
    ('应用服务层',C['blue'],['Django 4.x','DRF','ECharts 5.x','DeepSeek API','Bootstrap 5','Nginx']),
]
for lname, clr, tools in layers:
    gid = f'G_{lname[:4]}'
    node(g, gid, lname, clr, tc='white', fs='11')
    for i, tool in enumerate(tools):
        nid = f'{lname[:2]}_{i}'
        node(g, nid, tool, clr, fs='9', fill=C['white'])
        edge(g, gid, nid, color=clr, pw='0.8')

g.node('devops','基础设施: Git | Linux | Docker | Prometheus+Grafana',
       shape='plaintext',fontsize='9',fontcolor=C['gray'],fontname='Microsoft YaHei')
render(g, 'fig27_technology_stack'); del g

# ═══════════════════════════════════════════════════════════
# FIG 28 — Hadoop & Spark 生态 (rank=same approach)
# ═══════════════════════════════════════════════════════════
print('[28] Hadoop & Spark Ecosystem')
g = G('fig28', 'Hadoop & Spark 大数据生态系统', '9,6')

prev_last = None
for hdr_name, clr, items in [
    ('Hadoop 生态系统',C['blue'],['HDFS (分布式文件系统)','MapReduce (分布式计算)',
     'YARN (资源调度)','Hive (数据仓库)','HBase (NoSQL)','ZooKeeper (协调服务)']),
    ('HDFS 数据互通',C['teal'],[]),
    ('Spark 生态系统',C['orange'],['Spark Core (核心引擎)','SparkSQL (SQL分析)',
     'MLlib (机器学习)','GraphX (图计算)','Structured Streaming','PySpark (Python API)']),
]:
    if items:
        hdr = f'H_{hdr_name[:4]}'
        node(g, hdr, hdr_name, clr, tc='white', fs='10')
        if prev_last:
            edge(g, prev_last, hdr, color='#FFFFFF00', pw='0')
        ep_ids = []
        for item in items:
            nid = f'{hdr_name[:4]}_{item[:10].replace(" ","_").replace("(","")}'
            node(g, nid, item, clr, fs='8', fill=C['white'])
            edge(g, hdr, nid, color=clr, pw='0.8')
            ep_ids.append(nid)
        with g.subgraph() as rs:
            rs.attr(rank='same')
            for nid in ep_ids:
                rs.node(nid)
        prev_last = ep_ids[-1]
    else:
        node(g, hdr, hdr_name, C['teal'], fill=C['teal_l'], tc=C['text'], fs='10')
        edge(g, prev_last, hdr, color='#FFFFFF00', pw='0')
        prev_last = hdr

render(g, 'fig28_hadoop_spark_ecosystem'); del g

# ═══════════════════════════════════════════════════════════
# FIG 29 — 部署架构
# ═══════════════════════════════════════════════════════════
print('[29] Deployment Architecture')
g = G('fig29', '系统部署架构', '7,6')

pill(g,'client','客户端: 浏览器 · 移动端 · 大屏',C['blue'])
node(g,'nginx','Nginx — 反向代理 + 负载均衡',C['blue']); edge(g,'client','nginx')

with g.subgraph(name='c_dj') as s:
    s.attr(label='Gunicorn + Django 集群', style='filled,rounded', color=C['green'],
           fillcolor=C['green_l'], fontcolor=C['green'], fontsize='11', penwidth='2')
    for i in range(3):
        node(g, f'dj{i}', f'Django Worker {i+1}', C['green'], fs='9')

for i in range(3):
    edge(g, 'nginx', f'dj{i}', color=C['green'], pw='1')

with g.subgraph(name='c_svc') as s:
    s.attr(label='中间件与数据服务', style='filled,rounded', color=C['orange'],
           fillcolor=C['orange_l'], fontcolor=C['orange'], fontsize='11', penwidth='2')
    for n,t in [('mysql','MySQL'),('redis','Redis'),('hdfs','HDFS'),('spark','Spark'),('ds','DeepSeek')]:
        node(g, n, t, C['orange'], fs='8')

for i in range(3):
    for s in ['mysql','redis','hdfs','spark','ds']:
        edge(g, f'dj{i}', s, color=C['gray'], pw='0.5')

g.node('infra','Linux (CentOS/Ubuntu) · Docker · Prometheus+Grafana',
       shape='plaintext',fontsize='9',fontcolor=C['gray'],fontname='Microsoft YaHei')
render(g, 'fig29_deployment_architecture'); del g

# ═══════════════════════════════════════════════════════════
# FIG 30 — 端到端流水线
# ═══════════════════════════════════════════════════════════
print('[30] End-to-End Pipeline')
g = G('fig30', '端到端数据流水线', '9,4.5', 'TB')

phases = [
    ('p1','Phase 1\n数据采集\nScrapy爬虫\n3,000+条',C['accent']),
    ('p2','Phase 2\n数据清洗\nPandas处理\n去重校验',C['orange']),
    ('p3','Phase 3\n数据存储\nMySQL/HDFS\n2,961条',C['teal']),
    ('p4','Phase 4\n数据分析\nSparkSQL\n10+维度',C['blue']),
    ('p5','Phase 5\n可视化\nECharts\n8种图表',C['green']),
    ('p6','Phase 6\nAI预测\nDeepSeek\nAPI服务',C['purple']),
]
prev = None
for pid, plabel, clr in phases:
    node(g, pid, plabel, clr, fs='8')
    if prev: edge(g, prev, pid, color=clr, pw='2')
    prev = pid

g.node('metrics','57城市 | 126岗位 | 13行业 | 5学历层次 | 7经验等级 | 100+技能词',
       shape='plaintext',fontsize='9',fontcolor=C['gray'],fontname='Microsoft YaHei')
render(g, 'fig30_end_to_end_pipeline'); del g

# ═══════════════════════════════════════════════════════════
# FIG 31 — API架构 (NO CLUSTERS — use rank=same for grouping)
# ═══════════════════════════════════════════════════════════
print('[31] API Architecture')
g = G('fig31', 'RESTful API 架构设计', '7,7.5')

api_grps = [
    ('岗位服务',C['blue'],['GET /api/jobs/','GET /api/jobs/:id','GET /api/cities/','GET /api/industries/']),
    ('分析服务',C['green'],['GET /analysis/city','GET /analysis/salary','GET /analysis/industry','GET /analysis/edu']),
    ('预测服务',C['accent'],['POST /predict/salary','GET /recommend/']),
    ('用户服务',C['purple'],['POST /api/login/','POST /api/register/','GET /api/users/:id']),
    ('其他服务',C['teal'],['POST /api/resume/','WebSocket /ws/']),
]
prev_last = None
for gname, clr, eps in api_grps:
    hdr = f'H_{gname[:4]}'
    node(g, hdr, gname, clr, tc='white', fs='10')
    if prev_last:
        edge(g, prev_last, hdr, color=C['white'], pw='0')  # invisible for ordering
    ep_ids = []
    for ep in eps:
        sid = ep.replace('/','_').replace(':','').replace(' ','')[:20]
        node(g, sid, ep, clr, fs='7.5', fill=C['white'])
        edge(g, hdr, sid, color=clr, pw='0.8')
        ep_ids.append(sid)
    with g.subgraph() as rs:
        rs.attr(rank='same')
        for nid in ep_ids:
            rs.node(nid)
    prev_last = ep_ids[-1]

g.node('mw','中间件: JWT认证 | CORS | 限流 | 日志 | 异常处理 | DRF Serializer校验',
       shape='plaintext',fontsize='9',fontcolor=C['gray'],fontname='Microsoft YaHei')
edge(g, prev_last, 'mw', color=C['white'], pw='0')
render(g, 'fig31_api_architecture'); del g

# ═══════════════════════════════════════════════════════════
# FIG 32 — 性能优化 (rank=same, no clusters)
# ═══════════════════════════════════════════════════════════
print('[32] Performance & Scalability')
g = G('fig32', '系统性能优化与可扩展性', '7,8')

opts = [
    ('计算优化',C['orange'],['Spark内存计算','并行数据处理','SparkSQL优化器','RDD缓存持久化','惰性求值','分区并行计算','广播变量','累加器']),
    ('存储优化',C['blue'],['HDFS多副本','MySQL索引优化','Redis缓存加速','连接池管理','读写分离','冷热分层','数据分区','列式存储']),
    ('服务优化',C['green'],['Gunicorn多进程','Nginx负载均衡','CDN加速','Gzip压缩','HTTP/2','Celery异步','保活机制','熔断降级']),
    ('前端优化',C['purple'],['ECharts增量渲染','数据懒加载','按需请求','防抖节流','DOM虚拟化','离屏Canvas','Web Worker','ServiceWorker']),
]
prev_last = None
for oname, clr, items in opts:
    hdr = f'H_{oname[:4]}'
    node(g, hdr, oname, clr, tc='white', fs='10')
    if prev_last:
        edge(g, prev_last, hdr, color=C['white'], pw='0')
    ep_ids = []
    for i, item in enumerate(items):
        nid = f'{oname[:2]}_{i}'
        node(g, nid, item, clr, fs='7.5', fill=C['white'])
        edge(g, hdr, nid, color=clr, pw='0.8')
        ep_ids.append(nid)
    with g.subgraph() as rs:
        rs.attr(rank='same')
        for nid in ep_ids:
            rs.node(nid)
    prev_last = ep_ids[-1]

g.node('goals','设计目标: 高可用 | 高性能 | 可扩展 | 可维护 | 安全',
       shape='plaintext',fontsize='10',fontcolor=C['blue'],fontname='Microsoft YaHei')
edge(g, prev_last, 'goals', color=C['white'], pw='0')
render(g, 'fig32_performance_scalability'); del g

# ═══════════════════════════════════════════════════════════
# FIG 33 — 安全架构 (rank=same, no clusters)
# ═══════════════════════════════════════════════════════════
print('[33] Security Architecture')
g = G('fig33', '系统安全架构 — 纵深防御', '7,7')

secs = [
    ('网络层',C['blue'],['Nginx WAF','HTTPS/TLS','DDoS防护','IP黑白名单','频率限制']),
    ('应用层',C['green'],['JWT认证','RBAC权限','CSRF防护','XSS过滤','SQL防注入','输入校验']),
    ('数据层',C['orange'],['加密存储','bcrypt哈希','数据脱敏','HDFS ACL','Redis AUTH','审计日志']),
    ('运维层',C['purple'],['镜像扫描','漏洞检测','日志监控','自动备份','最小权限']),
]
prev_last = None
for sname, clr, items in secs:
    hdr = f'H_{sname[:4]}'
    node(g, hdr, f'{sname}安全', clr, tc='white', fs='10')
    if prev_last:
        edge(g, prev_last, hdr, color=C['white'], pw='0')
    ep_ids = []
    for i, item in enumerate(items):
        nid = f'{sname[:2]}_{i}'
        node(g, nid, item, clr, fs='8', fill=C['white'])
        edge(g, hdr, nid, color=clr, pw='0.8')
        ep_ids.append(nid)
    with g.subgraph() as rs:
        rs.attr(rank='same')
        for nid in ep_ids:
            rs.node(nid)
    prev_last = ep_ids[-1]

g.node('shield','纵深防御体系 — 层层设防 · 纵深保护',
       shape='plaintext',fontsize='10',fontcolor=C['accent'],fontname='Microsoft YaHei')
edge(g, prev_last, 'shield', color=C['white'], pw='0')
render(g, 'fig33_security_architecture'); del g

# ═══════════════════════════════════════════════════════════
# FIG 34 — 代码结构 (rank=same, no clusters)
# ═══════════════════════════════════════════════════════════
print('[34] Django Code Structure')
g = G('fig34', 'Django 项目代码结构', '7,9')

# Config group header
prev_last = None
def add_group(g, hdr_name, hdr_label, clr, items, prev_last):
    hdr = f'H_{hdr_name}'
    node(g, hdr, hdr_label, clr, tc='white', fs='10')
    if prev_last:
        edge(g, prev_last, hdr, color=C['white'], pw='0')
    ep_ids = []
    for item in items:
        nid = f'{hdr_name}_{item[:12].replace(" ","_").replace("/","")}'
        node(g, nid, item, clr, fs='7.5', fill=C['white'])
        edge(g, hdr, nid, color=clr, pw='0.8')
        ep_ids.append(nid)
    with g.subgraph() as rs:
        rs.attr(rank='same')
        for nid in ep_ids:
            rs.node(nid)
    return ep_ids[-1]

prev_last = add_group(g,'cfg','config/ 项目配置',C['blue'],
    ['settings.py','urls.py','wsgi.py','asgi.py'], prev_last)

for aname, alabel, clr in [
    ('users','apps/users',C['blue']),('jobs','apps/jobs',C['blue']),
    ('analysis','apps/analysis',C['green']),('predict','apps/predict',C['accent']),
    ('industry','apps/industry',C['purple']),('recommend','apps/recommend',C['purple']),
    ('companies','apps/companies',C['teal']),('resume','apps/resume',C['teal']),
    ('interview','apps/interview',C['orange']),
]:
    prev_last = add_group(g, aname, f'{alabel} ({alabel.split("/")[1]})', clr,
        ['models.py','views.py','serializers.py','urls.py','admin.py'], prev_last)

g.node('shared','共享组件: utils/ | scraper/ | data/hdfs/ | templates/ | static/',
       shape='plaintext',fontsize='9',fontcolor=C['gray'],fontname='Microsoft YaHei')
edge(g, prev_last, 'shared', color=C['white'], pw='0')
render(g, 'fig34_django_code_structure'); del g
print(f'  Style: Navy blue #1F3E68 + light fills + dark gray text')
print(f'  Engine: Graphviz dot + size/ratio constraints')
print(f'  Output: {OUT}')
print(f'{"="*55}')
