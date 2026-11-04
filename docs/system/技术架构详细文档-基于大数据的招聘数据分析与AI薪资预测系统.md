# 基于大数据的招聘数据分析与AI薪资预测系统 — 技术架构详细文档

> **用途**：本文件为AI撰写实习报告提供完整、准确的技术参考资料。
> **涵盖范围**：系统总体架构、各功能模块技术实现、数据源与数据量、算法原理、技术路线与方法、前端功能等全部项目信息。

---

## 目录

1. [项目概述](#1-项目概述)
2. [总体技术架构](#2-总体技术架构)
3. [数据采集层](#3-数据采集层)
4. [数据存储与处理层](#4-数据存储与处理层)
5. [Spark大数据分析层](#5-spark大数据分析层)
6. [核心功能模块](#6-核心功能模块)
   - 6.1 [AI薪资预测系统](#61-ai薪资预测系统)
   - 6.2 [岗位AI替代风险评估](#62-岗位ai替代风险评估)
   - 6.3 [AI视频面试系统](#63-ai视频面试系统)
   - 6.4 [职鼠精AI助手](#64-职鼠精ai助手)
   - 6.5 [AI简历分析](#65-ai简历分析)
   - 6.6 [用户认证与权限系统](#66-用户认证与权限系统)
   - 6.7 [行业自动分类引擎](#67-行业自动分类引擎)
   - 6.8 [可视化分析仪表盘](#68-可视化分析仪表盘)
   - 6.9 [企业信息展示与企业推荐](#69-企业信息展示与企业推荐)
7. [前端架构](#7-前端架构)
8. [技术栈总览](#8-技术栈总览)
9. [数据统计](#9-数据统计)
10. [系统部署架构](#10-系统部署架构)

---

## 1. 项目概述

### 1.1 项目名称

**「职瞰未来」— 基于大数据的AI智聘数据分析平台**

（英文：CareerVision — AI-Powered Recruitment Data Analysis Platform Based on Big Data）

### 1.2 项目定位

本项目是一个面向求职者和招聘市场研究者的综合性AI智聘平台，集成**大数据采集、多维度可视化分析、AI薪资预测、岗位风险评估、AI模拟面试、简历智能优化**等核心功能，旨在通过真实招聘市场数据驱动职业决策。

### 1.3 核心能力

| 能力 | 说明 |
|------|------|
| 多平台招聘数据采集 | 自动化采集BOSS直聘、51job等主流招聘平台数据 |
| 大数据可视化分析 | 18+维度数据图表，覆盖城市、行业、学历、经验、技能等 |
| AI薪资预测 | 基于机器学习+能力画像的市场校准薪资预测 |
| 岗位AI风险雷达 | 7维度任务分解法评估岗位被AI替代的风险 |
| AI视频面试 | 微表情+语音+内容三维度综合评估的在线面试 |
| 职鼠精AI助手 | DeepSeek大模型驱动的多能力智能求职顾问 |
| 企业信息库 | 96家企业的详细信息、Logo、行业分类 |
| 简历智能分析 | ATS优化建议、STAR法则改写、结构完整性诊断 |

---

## 2. 总体技术架构

### 2.1 架构图说明

系统采用**分层架构**设计，自底向上分为5层：

```
┌─────────────────────────────────────────────────────────────┐
│                     前端展示层 (Presentation)                  │
│  Django Templates + ECharts + Vanilla JS + Lucide Icons      │
│  12个页面: 仪表盘 | 薪资预测 | 风险雷达 | AI面试 | 职鼠精...    │
├─────────────────────────────────────────────────────────────┤
│                      API 服务层 (API Gateway)                 │
│        Django REST Framework + JWT Auth + CORS               │
│        RESTful API + WebSocket (Channels)                     │
├─────────────────────────────────────────────────────────────┤
│                     业务逻辑层 (Business Logic)                │
│  ┌──────────┬──────────┬──────────┬──────────┬────────────┐  │
│  │ 薪资预测  │ 风险评估  │ AI面试   │ 职鼠精   │ 简历分析    │  │
│  │ ML模型+  │ 规则引擎  │ DeepSeek │ DeepSeek │ DeepSeek   │  │
│  │ 能力画像  │ +算法    │ +DeepFace│ 多能力   │ API        │  │
│  └──────────┴──────────┴──────────┴──────────┴────────────┘  │
├─────────────────────────────────────────────────────────────┤
│                     数据处理层 (Data Processing)              │
│  ┌──────────┬──────────┬──────────┬────────────────────────┐  │
│  │ 爬虫采集  │ ETL管道  │ Spark分析 │ 行业分类引擎            │  │
│  │ BossAPISp │ pipeline │ 11维度   │ 12门类30子类           │  │
│  │ ider+51jo │ .py      │ SQL聚合  │ 关键词匹配              │  │
│  │ bScraper  │          │          │                        │  │
│  └──────────┴──────────┴──────────┴────────────────────────┘  │
├─────────────────────────────────────────────────────────────┤
│                     数据存储层 (Data Storage)                  │
│  ┌──────────────────┬──────────────────┬──────────────────┐  │
│  │ MySQL (主库)      │ HDFS模拟 (CSV)    │ 文件存储          │  │
│  │ employment表      │ 按city分区存储     │ media/ (简历/Logo)│  │
│  │ + Django Models   │ 214城市CSV        │ 用户上传          │  │
│  └──────────────────┴──────────────────┴──────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### 2.2 核心数据流

```
多平台爬虫 → CSV/HDFS存储 → 数据清洗去重 → MySQL(employment表)
                                              ↓
                              Spark 分析 ← MySQL JDBC
                                   ↓
                              Django ORM → REST API → 前端 ECharts
                                   ↓
                         AI模块(DeepSeek/ML模型) → API响应
```

### 2.3 项目目录架构

```
src/
├── backend/                    # Django后端（核心）
│   ├── apps/                   # 11个Django应用
│   │   ├── analysis/           #   数据分析API
│   │   ├── companies/          #   企业信息管理
│   │   ├── industry/           #   行业分类引擎
│   │   ├── interview/          #   AI视频面试
│   │   ├── jobrisk/            #   岗位风险评估
│   │   ├── jobs/               #   招聘数据模型+爬虫管理命令
│   │   ├── predict/            #   AI薪资预测
│   │   ├── recommend/          #   企业推荐
│   │   ├── resume/             #   简历分析
│   │   ├── users/              #   用户认证
│   │   └── zhishujing/         #   职鼠精AI助手
│   ├── config/                 # Django配置
│   ├── scraper/                # 集成爬虫引擎（37个Python文件）
│   ├── templates/              # 15个HTML模板
│   ├── static/                 # 静态资源（JS/CSS/images/china.json）
│   ├── utils/                  # 工具（AI客户端/响应封装）
│   └── manage.py               # Django管理入口
├── crawler/spider/             # 独立爬虫脚本（55个Python文件）
├── spark/                      # PySpark分析（2个核心脚本）
└── data/                       # 数据存储（HDFS模拟+调度器）
```

---

## 3. 数据采集层

### 3.1 数据源

系统从以下招聘平台采集真实岗位数据：

| 平台 | 采集方式 | 状态 | 实现文件 |
|------|---------|------|---------|
| **BOSS直聘** (zhipin.com) | API直连（主力）+ Playwright浏览器自动化（降级） | ✅ 主力 | `boss_api_spider.py`, `spider.py` |
| **前程无忧** (51job.com) | Requests API + DrissionPage浏览器 | ✅ 运行中 | `spider_51job.py`, `job51.py` |
| **智联招聘** (zhaopin.com) | 框架预留 | ⚠️ 未实现 | `base_spider.py` (ZhilianSpider桩) |
| **猎聘网** (liepin.com) | GraphQL API (需登录Token) | ⚠️ 框架预留 | `base_spider.py` (LiepinSpider桩), `liepin_scraper.py` |

### 3.2 采集策略

#### 城市分层策略

系统将全国城市按经济发展水平和招聘市场规模分为4个层级：

| 层级 | 城市数 | 代表城市 | 目标采集量/城 | 实际采集占比 |
|------|--------|---------|-------------|------------|
| **T1 一线** | 4 | 北京、上海、广州、深圳 | 5,500条 | 38.9% |
| **T2 新一线** | 15 | 成都、杭州、武汉、南京、苏州等 | 2,500条 | 35.7% |
| **T3 二线** | 30 | 无锡、昆明、大连、厦门等 | 800条 | — |
| **T4 三四线** | ~100 | 各地级市 | 150条 | 25.4% (T3+T4合计) |

#### 关键词策略

- **行业覆盖**：12个行业门类（IT/软件、金融、制造、电商、教育、医疗、物流、房地产、传媒、酒店餐饮、能源、政府/NPO）
- **关键词总数**：54个核心搜索词（backend scraper）+ 120个行业关键词（crawler spider）
- **行业关键词示例**：
  - IT/软件：Java, Python, 前端, 算法, 大数据, AI, 深度学习, 大模型, 架构
  - 金融：风控, 投资, 信贷, 量化, FRM, CFA, 合规
  - 制造：机械, 电子, 半导体, 芯片, CNC, PLC, 自动化
  - 医疗：护士, 药师, 检验, CRA, 康复

#### 过滤策略

- 排除实习生/兼职/临时/短期/暑假/寒假岗位
- 排除薪资面议的岗位
- 数据去重：基于 (岗位名+公司+城市) 的MD5指纹

### 3.3 爬虫架构设计

#### 双引擎设计

系统采用**独立爬虫引擎**（`src/crawler/spider/`）与**集成爬虫引擎**（`src/backend/scraper/`）双引擎架构：

**独立爬虫引擎（55个脚本）**：
- `BossAPISpider`：直接调用BOSS直聘移动端API（`/wapi/zpgeek/search/joblist.json`），纯requests实现，无需浏览器
- `HybridSpider`：浏览器获取Cookie + requests翻页采集
- `StealthSpider`（T1/T2/T3版本）：多级反检测策略
- `TargetedCrawler`：针对低样本城市的定向补充采集
- `SpiderManager`：多平台多行业编排器，支持 `--all-platforms`、`--all-industries` 等参数
- `Scheduler`：状态管理+增量检测+版本追踪，支持断点续传
- `DataQualityMonitor`：质量监控（完整性、去重率、字段填充率）

**集成爬虫引擎（37个脚本）**：
- `ScrapePipeline`：四级城市梯队的顺序采集管线（51job → BOSS）
- `Job51Scraper`：130+城市代码映射表，requests直接请求
- `LiepinScraper`：猎聘网GraphQL API抓取
- `ZhipinScraper`：Playwright浏览器自动化

#### 反检测机制

- 7个User-Agent轮换池
- 随机延迟（2-8秒）
- Cookie持久化与自动刷新（`cookie_loader.py`）
- 请求频率自适应降速
- 多级降级策略（API → Browser → 暂停重试）

#### 增量采集

- MD5指纹对比去重（`IncrementDetector`）
- 按发布时间窗口过滤新数据
- 变化检测：标记已下架岗位
- 版本追踪：每次采集记录版本号及增量统计

### 3.4 数据字段

每条招聘记录包含以下字段（`employment`表）：

| 字段 | 类型 | 说明 | 示例 |
|------|------|------|------|
| `name` | VARCHAR(255) | 岗位名称 | "Java高级开发工程师" |
| `city` | VARCHAR(50) | 所在城市 | "北京" |
| `region` | VARCHAR(255) | 具体区域 | "朝阳区·望京" |
| `company` | VARCHAR(255) | 公司名称 | "字节跳动" |
| `scale` | VARCHAR(50) | 公司规模 | "10000+" |
| `min_salary` | DECIMAL | 最低月薪 | 25000 |
| `max_salary` | DECIMAL | 最高月薪 | 50000 |
| `avg_salary` | DECIMAL | 平均月薪（计算字段） | 37500 |
| `education` | VARCHAR(50) | 学历要求 | "本科" / "硕士" / "博士" |
| `experience` | VARCHAR(50) | 经验要求 | "3-5年" / "5-10年" |
| `type` | VARCHAR(50) | 岗位类型 | "Java" / "算法" / "前端" |
| `skill` | TEXT | 技能标签 | "Spring Boot, MySQL, Redis, 微服务" |
| `label` | VARCHAR(255) | 职位标签 | "后端开发" |
| `welfare` | TEXT | 福利待遇 | "五险一金, 年终奖, 弹性工作" |
| `industry_category` | VARCHAR(50) | 行业门类 | "信息传输/软件/IT" |
| `industry_sub` | VARCHAR(50) | 行业子类 | "软件/互联网" |
| `data_source` | VARCHAR(50) | 数据来源平台 | "BOSS直聘" / "51job" |
| `post_time` | DATE | 发布时间 | 2026-07-01 |
| `job_tags` | TEXT | 职位标签JSON | `["后端","微服务","高并发"]` |

---

## 4. 数据存储与处理层

### 4.1 数据库

- **主数据库**：MySQL 8.0
- **核心表**：`employment`（招聘数据主表，通过Django `managed=False` 映射已有表）
- **ORM框架**：Django ORM
- **字符集**：utf8mb4（支持中文及emoji）
- **索引策略**：对 `city`、`type`、`industry_category`、`company` 等高频查询字段建立索引

### 4.2 HDFS模拟存储

由于开发环境为Windows，使用**Hive风格分区CSV目录**模拟HDFS：

```
src/data/hdfs/recruitment/
├── city=北京/
│   └── part-00000.csv
├── city=上海/
│   └── part-00000.csv
├── city=深圳/
│   └── part-00000.csv
└── ... (214个城市目录)
```

- 每个城市目录下的CSV文件按Spark分区格式存储
- 支持Spark直接通过 `spark.read.csv()` 读取Hive分区数据
- 采集历史备份保留在带时间戳的目录中

### 4.3 ETL数据清洗管线

数据从采集到入库经过以下处理步骤：

1. **原始采集**：爬虫输出CSV文件，每条记录15个字段
2. **去重清洗**：基于 (岗位名+公司+城市) 的MD5指纹去重
3. **质量过滤**：
   - 去除薪资为0或空的记录
   - 去除实习生/兼职岗位
   - 验证字段格式合法性
4. **行业分类**：调用行业分类引擎自动标注行业门类和子类
5. **入库（Upsert）**：INSERT新记录 / UPDATE已存在记录（按指纹匹配）
6. **平衡采样**：按省份和城市梯队的市场真实比例进行数据平衡

### 4.4 数据管理命令

```bash
# 数据库统计
python manage.py crawl --db-stats

# 全量采集
python manage.py crawl --mode full

# 增量采集（默认）
python manage.py crawl --mode increment

# 数据完整性检查
python data_integrity_check.py
```

---

## 5. Spark大数据分析层

### 5.1 技术配置

- **引擎**：PySpark 3.x（本地模式 `local[*]`）
- **内存**：Driver 2GB
- **优化**：自适应查询执行（AQE）开启
- **双数据源**：MySQL JDBC / 本地HDFS模拟CSV，自动检测可用源

### 5.2 11维度分析

`analysis_jobs.py` 执行以下11个维度的分析SQL/计算：

| # | 分析维度 | 方法 | 输出图表 |
|---|---------|------|---------|
| 1 | **整体概览** | `COUNT/AVG/MIN/MAX`聚合 | KPI指标卡 |
| 2 | **热门城市TOP20** | `GROUP BY city ORDER BY COUNT DESC LIMIT 20` | fig01 |
| 3 | **高薪城市TOP10** | `GROUP BY city HAVING COUNT≥3 ORDER BY AVG(salary) DESC` | fig02 |
| 4 | **学历-薪资关系** | `GROUP BY education ORDER BY AVG(salary) DESC` | fig03 |
| 5 | **经验-薪资关系** | `GROUP BY experience ORDER BY AVG(salary) DESC` | fig04 |
| 6 | **热门岗位TOP15** | `GROUP BY type ORDER BY COUNT DESC` | fig05 |
| 7 | **岗位薪资对比** | `GROUP BY type ORDER BY AVG(salary) DESC` | fig06 |
| 8 | **行业分布** | 关键词匹配+`GROUP BY industry_category` | fig07 |
| 9 | **行业薪资对比** | `GROUP BY industry_category ORDER BY AVG(salary) DESC` | fig08 |
| 10 | **公司规模-薪资** | `GROUP BY scale ORDER BY CASE...` | fig09 |
| 11 | **技能词云** | Python `Counter.most_common(100)` from skill字段 | fig10 |

### 5.3 MySQL连接配置

```python
# spark/config.py
jdbc:mysql://{host}:{port}/{db}?useSSL=false&serverTimezone=Asia/Shanghai
driver: com.mysql.cj.jdbc.Driver
dbtable: employment
```

---

## 6. 核心功能模块

### 6.1 AI薪资预测系统

**这是系统最核心的AI功能，采用独创的三层计算架构。**

#### 6.1.1 架构设计

```
用户输入（城市/学历/经验/岗位/技能...）
         ↓
┌─────────────────────────────────────────────────┐
│  Layer 1: 能力评分 (CapabilityScorer)            │
│  7维能力画像量化 → 能力总分(0-100)                │
│  维度: 技能体系 | 竞赛履历 | 实习经历 |            │
│        论文产出 | 项目经验 | 证书 | 学历           │
├─────────────────────────────────────────────────┤
│  Layer 2: 市场校准 (MarketCalibrator)            │
│  能力总分 → 市场百分位 → 可比薪资映射              │
│  基于48,326条真实招聘数据构建薪资分布              │
├─────────────────────────────────────────────────┤
│  Layer 3: 确定性融合 (FusionEngine)              │
│  合成最终预测 + 置信区间 + 分解解释                │
│  90%置信区间 + 50%置信区间                        │
├─────────────────────────────────────────────────┤
│  Optional: LLM分析 (DeepSeekSalaryAnalyst)       │
│  能力诊断 + 改进建议 + 市场解读（不参与数值计算）     │
│  DeepSeek Chat API                              │
└─────────────────────────────────────────────────┘
         ↓
输出: 预测薪资 + 置信区间 + 能力雷达图 + AI分析报告
```

#### 6.1.2 Layer 1: 7维能力画像评分

**CapabilityScorer** (`capability_scorer.py`，602行) 对求职者进行7个维度的量化评分：

| 维度 | 权重 | 评分方法 | 核心算法 |
|------|------|---------|---------|
| **技能体系** | 0.25 | 广度×深度×稀缺度×薪资溢价 | 市场统计：从20,000条岗位中统计每项技能的出现频率和关联薪资 |
| **实习经历** | 0.22 | 公司梯队×时长因子×相关度 | 梯队推算：基于公司在DB中的平均薪资推断T1/T2/T3/T4梯队 |
| **竞赛履历** | 0.15 | 竞赛级别×获奖等级×Top3衰减 | 级别权重：国际(1.0)→全国(0.7)→区域(0.4)→省级(0.35)→校级(0.15) |
| **项目经验** | 0.15 | 项目规模×角色权重×技术难度 | 高难度技术关键词库：分布式/微服务/高并发/大模型等16项 |
| **学历层次** | 0.12 | 学历层级(60%)+学校梯队(25%)+专业匹配(15%) | 学历：博士(1.0)→硕士(0.75)→本科(0.5)→大专(0.25)；学校：985(1.0)→211(0.75)→双一流(0.7) |
| **论文产出** | 0.06 | 论文级别×作者位置×Top5衰减 | CCF-A/SCI一区(1.0)→EI(0.35)→中文核心(0.15)；一作(1.0)→二作(0.6) |
| **证书** | 0.05 | 证书等级×Top2 | 5级分类：CFA/CPA(5级)→AWS-SAP/PMP(4级)→AWS-SAA(3级)→CCNA(2级)→ITIL(1级) |

**评分公式**：
```
总能力分 = Σ(维度得分 × 维度权重)
维度得分 = 子项评分 × 递减权重(top-N选取)
```

- 权重通过 Ridge 回归在市场数据上校准（`calibration_v1.json`）
- 所有评分**确定性计算**，同一输入→同一输出，零随机性

#### 6.1.3 Layer 2: 市场校准

**MarketCalibrator** 将能力得分映射到真实市场中的薪资水平：

1. 根据城市、学历、经验、岗位类型，在48,326条真实数据中构建可比市场
2. 计算该市场中的薪资分布（均值、标准差、分位数）
3. 将能力得分映射为该市场中的百分位位置
4. 输出：市场基准薪资 + 能力调整系数

#### 6.1.4 Layer 3: 确定性融合

**FusionEngine** 综合能力画像和市场数据：

- 基础薪资 = 市场基准 × (1 + 能力调整系数)
- 90%置信区间 = 预测值 ± 1.65σ
- 50%置信区间 = 预测值 ± 0.67σ

#### 6.1.5 机器学习模型（降级方案）

当用户不提供能力维度数据时，系统使用**Stacking Ensemble集成模型**进行快速预测：

| 组件 | 模型 | 参数 |
|------|------|------|
| **Base Learner 1** | XGBoost | n_estimators=500, max_depth=5, lr=0.03, reg_alpha=1 |
| **Base Learner 2** | LightGBM | n_estimators=500, max_depth=6, lr=0.03 |
| **Base Learner 3** | CatBoost（可选） | iterations=500, depth=6, lr=0.03 |
| **Meta Model** | Ridge Regression | 默认参数 |
| **交叉验证** | 5-Fold KFold | shuffle=True, random_state=42 |

**特征工程**（20+维特征，`feature_engineer.py`）：
- 城市Target Encoding（平滑均值编码）
- 岗位Target Encoding
- 学历Ordinal编码（学历不限→大专→本科→硕士→博士）
- 经验数值化（在校/应届=0.5, 1年以内=0.5, 1-3年=2, 3-5年=4, 5-10年=7.5, 10年以上=12）
- 公司规模Ordinal编码
- 技能数量统计
- 热门岗位标记（大模型/AI/算法/架构/LLM/深度学习等11个高薪关键词）
- TF-IDF技能向量（100维）
- 交叉特征：城市×岗位、学历×经验

**降级策略**（三级保障）：
1. **最优**：能力画像+市场映射（需要能力数据）
2. **降级1**：ML Stacking Ensemble（需要ML模型文件）
3. **降级2**：统计加权平均（无需模型，纯SQL查询）：`Σ(条件薪资 × 权重) / Σ权重`
   - 城市+岗位匹配：权重5
   - 城市+行业匹配：权重4
   - 学历匹配：权重3
   - 经验匹配+岗位类型匹配：权重2
   - 城市匹配+全局均值：权重1

#### 6.1.6 LLM解释层

- **模型**：DeepSeek Chat API（`deepseek-chat`）
- **作用**：生成可读的薪资分析报告、能力改进建议、市场趋势解读
- **原则**：LLM仅做解释，**不参与数值决策**，确保预测结果确定性

#### 6.1.7 模型存储

```
apps/predict/models/
├── ensemble_model.pkl          # Stacking Ensemble
├── feature_engineer.pkl        # 特征工程Pipeline
├── shap_explainer.pkl          # SHAP可解释性
└── calibration_v1.json         # 能力维度权重校准
```

---

### 6.2 岗位AI替代风险评估

#### 6.2.1 算法原理

系统采用**7维度任务分解法**评估岗位被AI替代的风险。核心思想是：**岗位=Σ任务**，AI替代风险=Σ(任务风险×任务权重)。

#### 6.2.2 7维度风险因子

| 风险因子 | 含义 | 典型高分任务 | 典型低分任务 |
|---------|------|------------|------------|
| **重复性** (20%) | 任务是否高度重复 | 数据录入(85), 流水线操作 | 创意策划(15), 技术开发(20) |
| **规则明确性** (15%) | 是否有明确可编码的规则 | 规则判断(85), 规则流程(85) | 创意策划(10), 人际协作(20) |
| **数字化程度** (15%) | 输入输出是否已是数字形式 | 数据录入(90), 文本处理(85) | 物资管理(55), 执行操作(45) |
| **文本/数据处理** (20%) | 核心工作是否为文本/数据处理 | 数据整理(85), 文本生成(90) | 人际协作(20), 客户服务(40) |
| **AI成熟度** (20%) | 当前AI技术解决该任务的能力 | 文本生成(85), 数据录入(90) | 人际协作(25), 商务拓展(25) |
| **人际沟通** (-5%) | 是否需要深度人际互动（保护因子） | 人际协作(90), 知识传递(80) | 数据录入(10), 文本处理(20) |
| **线下依赖** (-5%) | 是否需要物理世界操作（保护因子） | 物资管理(50), 执行操作(40) | 数据分析(5), 文本生成(5) |

#### 6.2.3 评分公式

```
任务替代风险 = 重复性×0.20 + 规则明确性×0.15 + 数字化×0.15
              + 文本/数据处理×0.20 + AI成熟度×0.20
              - 人际沟通×0.05 - 线下依赖×0.05

岗位风险得分 = Σ(任务风险 × 任务权重) + 市场趋势调整
```

#### 6.2.4 JD任务拆解

系统通过**规则+关键词匹配**自动拆解岗位描述（JD）为具体任务：

- 识别职责动词（100+中英文动词→22种任务类型）
- 示例：
  - `"负责Java后端开发和系统维护"` → [技术开发(40%), 系统维护(25%), 综合管理(35%)]
  - `"负责数据整理和报表输出"` → [数据整理(50%), 文本与数据总结(50%)]

#### 6.2.5 风险等级

| 得分范围 | 风险等级 | 颜色标识 | 含义 |
|---------|---------|---------|------|
| 0-20 | 极低风险 | 绿色 | 短期内难以被AI替代 |
| 21-40 | 低风险 | 蓝色 | AI可辅助但难以替代 |
| 41-60 | 中风险 | 黄色 | 部分任务可被AI替代 |
| 61-80 | 较高风险 | 橙色 | 大量任务可被AI替代 |
| 81-100 | 高风险 | 红色 | 岗位面临显著替代风险 |

#### 6.2.6 市场趋势调整

- 实时追踪目标岗位的招聘数量变化趋势
- 从DB查询历史数据对比：本月 vs 上月岗位数量变化
- 量化为趋势调整因子（±5分）

#### 6.2.7 额外分析维度

- **技能可替代性**：分析岗位所需技能中哪些已被AI工具覆盖
- **行业AI渗透率**：查询行业薪酬变化推断AI渗透趋势
- **转型路径推荐**：基于能力相似度推荐低风险的相邻岗位

---

### 6.3 AI视频面试系统

#### 6.3.1 系统架构

```
浏览器端(WebRTC/MediaRecorder) → WebSocket(Channels) → Django后端
                                                          ↓
                                              ┌─────────────────────┐
                                              │ InterviewEvaluator   │
                                              │ 三维度综合评估引擎    │
                                              ├─────────────────────┤
                                              │ FaceAnalyzer         │
                                              │ DeepFace + OpenCV    │
                                              ├─────────────────────┤
                                              │ VoiceAnalyzer        │
                                              │ librosa + numpy      │
                                              ├─────────────────────┤
                                              │ 内容评估 + DeepSeek   │
                                              │ QuestionGenerator    │
                                              └─────────────────────┘
                                                          ↓
                                              综合评分 + AI评估报告
```

#### 6.3.2 自适应问题生成

**QuestionGenerator** (`question_generator.py`) 使用DeepSeek API动态生成面试问题：

- **5阶段面试流程**：开场(intro) → 行为面试 → 技术面试 → 压力测试 → 收尾(closing)
- **难度可配置**：easy / medium / hard
- **上下文感知**：根据前序回答内容和情绪状态调整后续问题
- **岗位定制**：根据目标岗位和行业生成针对性问题
- **降级方案**：API不可用时使用预设题库（`FALLBACK_QUESTIONS`）

#### 6.3.3 微表情分析

**FaceAnalyzer** (`analyzers/face.py`)：

- **引擎**：DeepFace（集成多种深度学习模型）
- **分析维度**：
  - 基础情绪识别：高兴/悲伤/愤怒/惊讶/恐惧/厌恶/中性
  - 表情稳定性：帧间情绪波动方差
  - 表情基线偏离度：与基准表情的差异
  - 微表情检测：持续时间<500ms的快速表情
- **评分逻辑**：
  - 表情稳定 → +分（自信）
  - 适当微笑 → +分（亲和力）
  - 频繁负面情绪 → -分
  - 面部遮挡检测 → 标记

#### 6.3.4 语音特征分析

**VoiceAnalyzer** (`analyzers/voice.py`)：

- **库**：librosa + numpy
- **分析维度**：
  - 语速（字/秒）
  - 音量稳定性（dB方差）
  - 音调变化（pitch variation）
  - 停顿频率和时长
  - 填充词检测（"嗯"、"那个"等）
- **评分逻辑**：
  - 语速适中（180-220字/分钟） → 高分
  - 音量平稳 → +分
  - 适当停顿 → +分
  - 过多填充词 → -分

#### 6.3.5 内容质量评估

- 使用DeepSeek API评估回答内容的：
  - STAR法则完整性（情境→任务→行动→结果）
  - 量化程度（是否包含具体数字、百分比）
  - 逻辑连贯性
  - 专业深度
  - 与岗位匹配度

#### 6.3.6 综合评分权重

| 维度 | 权重 | 说明 |
|------|------|------|
| 回答内容质量 | 35% | 最重要，基于DeepSeek API评估 |
| 微表情 | 25% | DeepFace分析 |
| 语音特征 | 25% | librosa声学分析 |
| 交互质量 | 15% | 回答时长、追问响应等 |

#### 6.3.7 实时通信（WebSocket协议）

- **框架**：Django Channels + `AsyncWebsocketConsumer`
- **认证**：WebSocket连接时通过JWT Token验证
- **消息类型**：

| 消息类型 | 方向 | 功能 |
|---------|------|------|
| `start_session` | Client→Server | 初始化面试会话，生成首批问题 |
| `frame` | Client→Server | 发送视频帧（base64 JPEG，≤700KB） |
| `voice_features` | Client→Server | 发送Web Audio API提取的语音特征 |
| `answer_text` | Client→Server | 发送语音识别转文字后的回答（≤5000字符） |
| `ready` | Client→Server | 候选人准备好回答下一题 |
| `end_session` | Client→Server | 结束面试，触发综合评估 |

- **帧处理**：OpenCV Haar Cascade快速检测（~5ms）→ 定期间隔（2s）DeepFace CNN情绪识别（~200-500ms）→ 10帧滑动窗口情绪平滑
- **异步保护**：问题生成和评估在 `asyncio.to_thread()` 中运行，10秒追问超时，25秒评估超时
- **断线保护**：WebSocket断开时自动保存当前进度，标记为aborted

#### 6.3.8 评估报告

最终生成综合AI评估报告（`prompts.py`中的`EVALUATION_REPORT_SYSTEM`提示词模板），包括：
- 总体评分及等级
- 各维度得分和评语
- 优势亮点
- 改进建议
- 与目标岗位的匹配度

---

### 6.4 职鼠精AI助手

#### 6.4.1 设计理念

「职鼠精」是系统的统一AI助手角色，定位为"机灵、博学、接地气的职场鼠精灵，用户专属求职参谋"。

#### 6.4.2 技术实现

| 组件 | 文件 | 职责 |
|------|------|------|
| **DeepSeek统一客户端** | `utils/ai_client.py` | 所有AI模块共享的API调用层，支持chat/stream/structured_output |
| **能力分发器** | `zhishujing/dispatcher.py` | 根据用户意图自动路由到对应能力处理 |
| **人设管理器** | `zhishujing/persona.py` | 职鼠精的系统提示词、人格特征、专业领域定义 |
| **WebSocket通信** | `zhishujing/consumers.py` | 流式对话（SSE）、实时响应 |

#### 6.4.3 意图检测与能力分发

**IntentDetector**（`dispatcher.py`）通过关键词匹配实现7种意图的自动识别：

| 能力 | 关键词触发（部分） | 处理逻辑 |
|------|-----------|---------|
| **薪资预测** | 薪资/工资/月薪/年薪/待遇/能拿多少/值多少/市场价 | 引导用户提供城市/学历/经验/岗位 → 调用SalaryPredictor → 返回预测结果+分析 |
| **简历分析** | 简历/CV/resume/改写/修改/优化/STAR/ATS/诊断 | 调用ResumeAnalyzer → 5维度深度分析 → 结构化改进建议 |
| **面试辅导** | 面试/面经/模拟面试/behavioral/面试题 | 调用QuestionGenerator → 针对性问题+回答策略 |
| **市场行情** | 行情/趋势/需求/热门/饱和/薪资水平/分布 | 实时DB查询 → 注入市场数据到System Prompt → 趋势解读 |
| **职业规划** | 规划/转行/发展/晋升/path/职业路径 | DeepSeek推理 → 基于用户背景的个性化发展路径 |
| **企业推荐** | 推荐/适合/匹配/去哪个公司/有什么公司 | 调用RecommendEngine → 匹配企业列表+理由 |
| **通用问答** | 以上均不匹配时 | 职鼠精人设闲聊+专业建议 |

**市场数据注入**：首次对话时自动DB查询并注入到System Prompt：
- 全国岗位概览（总数/城市数/企业数）
- TOP5热门岗位类型
- TOP5热门城市
- TOP5行业门类
- 学历-薪资梯度数据

#### 6.4.4 AI对话能力

#### 6.4.4 API配置

- **模型**：DeepSeek Chat (`deepseek-chat`)
- **API端点**：`https://api.deepseek.com/v1/chat/completions`
- **上下文窗口**：支持多轮对话历史
- **流式输出**：SSE (Server-Sent Events)，打字机效果
- **JSON模式**：结构化输出时启用 `response_format: {type: "json_object"}`
- **错误处理**：超时重试、Key无效检测、频率限制429处理、区分5xx/4xx错误

#### 6.4.5 前端交互

- 独立聊天页面（`zhishujing.html`）
- 打字机效果的流式响应
- 对话历史保存在服务端
- 支持Markdown渲染
- 橙色+紫色品牌色

---

### 6.5 AI简历分析

#### 6.5.1 分析引擎

**ResumeAnalyzer** (`resume/analyzer.py`) 使用DeepSeek API进行简历深度分析。

#### 6.5.2 5大分析维度

| 维度 | 分析内容 |
|------|---------|
| **整体印象** | 6-10秒扫描测试、信息层次清晰度、视觉重心、第一印象评分 |
| **结构完整性** | 必要板块检查（个人信息/求职意向/工作经历/项目经历/教育/技能）、板块顺序合理性 |
| **内容质量** | STAR法则遵循度、量化成果密度、动词力度分析、相关性评估、具体性评估 |
| **ATS友好度** | 关键词密度/分布、ATS解析兼容性（避免表格/图片/特殊符号） |
| **语言表达** | 简洁有力程度、套话检测、时态统一、语法正确性 |

#### 6.5.3 输出格式

- **结构化JSON报告**：
  ```json
  {
    "overall_score": 72,
    "dimension_scores": { ... },
    "strengths": ["量化成果丰富", "STAR结构完整"],
    "weaknesses": ["缺少求职意向", "技能关键词不足"],
    "section_suggestions": [...],
    "rewrite_examples": [
      {"before": "负责项目开发", "after": "主导XX系统架构设计，支撑日均100万PV"}
    ],
    "ats_keywords_missing": ["微服务", "K8s"],
    "priority_actions": ["添加求职意向", "量化第二个项目成果"]
  }
  ```

---

### 6.6 用户认证与权限系统

#### 6.6.1 技术实现

| 组件 | 技术 |
|------|------|
| **认证框架** | djangorestframework-simplejwt |
| **密码哈希** | Django PBKDF2 + SHA256（`make_password`/`check_password`） |
| **Token类型** | Access Token（24小时）+ Refresh Token（7天） |
| **Token载荷** | user_id, account, username, role |
| **API限流** | DRF ScopedRateThrottle：注册/登录 `auth_action`（10次/分钟），AI调用 `ai_call`（30次/小时） |

#### 6.6.2 用户模型（`apps/users/models.py`）

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | BigAutoField PK | 自增主键 |
| `account` | VARCHAR(150) unique | 登录账号（不可修改） |
| `password` | VARCHAR(128) | PBKDF2哈希存储 |
| `username` | VARCHAR(150) | 显示昵称 |
| `email` | VARCHAR(254) | 邮箱 |
| `phone` | VARCHAR(20) | 手机号 |
| `role` | VARCHAR(20) | user / admin |
| `is_active` | Boolean | 账号启用状态 |
| `created_at` | DateTime | 注册时间 |

#### 6.6.3 API端点

| 端点 | 方法 | 认证 | 功能 |
|------|------|------|------|
| `/api/user/register` | POST | 公开 | 注册（account≥3字符, password 6-128字符） |
| `/api/user/login` | POST | 公开 | 登录→返回JWT Token对+用户信息 |
| `/api/user/logout` | POST | JWT | 登出→刷新Session |
| `/api/user/token/refresh` | POST | 公开 | 刷新Access Token |
| `/api/user/info` | GET | JWT | 获取当前用户信息 |
| `/api/user/check-account` | GET | 公开 | 检查账号是否可用 |
| `/api/user/change-password` | POST | JWT | 修改密码（需验证旧密码） |
| `/api/user/update-profile` | POST | JWT | 更新昵称/邮箱/手机号 |
| `/api/user/admin/stats` | GET | Admin | 系统概览统计 |
| `/api/user/admin/users` | GET | Admin | 用户列表（分页） |
| `/api/user/admin/toggle-user` | POST | Admin | 启用/禁用用户 |

---

### 6.7 行业自动分类引擎

#### 6.6.1 分类体系

基于 **GB/T 4754-2017 国民经济行业分类** 标准，支持12个门类和30个子类：

| 门类 | 子类数 | 示例关键词 |
|------|--------|-----------|
| 信息传输/软件/IT | 4 (软件/互联网, AI/大数据, 云计算/基础设施, 移动/游戏) | Java, Python, AI, 大模型, SaaS, DevOps |
| 金融业 | 4 (银行, 证券/基金, 保险, 金融科技) | 风控, 量化, CFA, 信贷, 支付 |
| 制造业 | 4 (电子/半导体, 汽车, 机械/设备, 化工/材料) | CNC, PLC, 半导体, 芯片, 自动化 |
| 电子商务 | 2 | 电商, 跨境电商, 直播带货 |
| 教育 | 2 | 教师, K12, 培训机构 |
| 医疗卫生 | 3 | 护士, 药师, CRA, 临床试验 |
| 交通运输/物流 | 2 | 物流, 仓储, 供应链, 货运 |
| 房地产/建筑 | 3 | 工程造价, 室内设计, 项目经理 |
| 文化/传媒 | 2 | 新媒体, 短视频, 文案策划 |
| 住宿/餐饮/旅游 | 2 | 酒店, 厨师, 导游 |
| 能源/环保 | 2 | 新能源, 环评, 安全员 |
| 政府/科研/NPO | 2 | 行政, 法务, 会计, 事业编 |

#### 6.6.2 分类算法

- **方法**：两级关键词匹配
  - 第一级：门类匹配（12个门类，每个门类15-25个关键词）
  - 第二级：子类匹配（30个子类，每个子类3-8个关键词）
- **输入来源**：岗位名称(`name`) + 标签(`label`) + 技能(`skill`) + 公司名(`company`) 的文本拼接
- **兜底策略**：无法匹配时标记为"其他"

---

### 6.8 可视化分析仪表盘

#### 6.8.1 技术栈

- **图表库**：ECharts 5.4.3
- **地图数据**：`china.json`（634KB，全国省市GeoJSON，含34个省级行政区~350个城市映射）
- **词云**：echarts-wordcloud 2.1.0
- **图标**：Lucide Icons（开源SVG图标集）

#### 6.8.2 Analysis API（22个端点）

`apps/analysis/views.py`（1286行）为仪表盘提供22个数据分析API：

| # | 端点 | 功能 | 技术方法 |
|---|------|------|---------|
| 1 | `/api/analysis/stats` | 整体统计（总岗位/城市/企业/薪资范围） | Django Aggregate |
| 2 | `/api/analysis/hot-cities` | 全国城市岗位数量（地图热力图数据） | GROUP BY city |
| 3 | `/api/analysis/province-stats` | 省份级别聚合 | 城市→省份映射表（~350条） |
| 4 | `/api/analysis/salary-by-city` | 城市薪资TOP10 | HAVING COUNT≥500, AVG DESC |
| 5 | `/api/analysis/salary-by-job` | 岗位类型薪资TOP15 | HAVING COUNT≥50 |
| 6 | `/api/analysis/job-count-by-type` | 各岗位数量+平均薪资 | GROUP BY type |
| 7 | `/api/analysis/salary-by-education` | 学历-薪资关系 | GROUP BY education |
| 8 | `/api/analysis/salary-by-experience` | 经验-薪资关系 | GROUP BY experience |
| 9 | `/api/analysis/company-scale` | 公司规模分布 | CASE WHEN排序 |
| 10 | `/api/analysis/top-skills` | TOP20热门技能 | 原始SQL: SUBSTRING_INDEX拆分逗号分隔skill字段 |
| 11 | `/api/analysis/skill-wordcloud` | TOP300技能词云 | Counter统计 |
| 12 | `/api/analysis/hot-industries` | 热门行业TOP10 | 关键词匹配+GROUP BY |
| 13 | `/api/analysis/welfare-wordcloud` | TOP50福利词云 | Counter统计 |
| 14 | `/api/analysis/industry-salary-by-city` | 行业×城市交叉分析 | 双重GROUP BY |
| 15 | `/api/analysis/industry-education-stats` | 行业×学历交叉分析 | 双重GROUP BY |
| 16 | `/api/analysis/industry-experience-stats` | 行业×经验交叉分析 | 双重GROUP BY |
| 17 | `/api/analysis/salary-distribution` | 薪资分布直方图 | 预定义薪资桶 |
| 18 | `/api/analysis/education-demand-ratio` | 学历需求饼图 | GROUP BY education |
| 19 | `/api/analysis/job-type-bubble` | 22类岗位气泡图 | Django Case/When单查询分类 |
| 20 | `/api/analysis/experience-demand-pie` | 经验需求分布 | GROUP BY experience |
| 21 | `/api/analysis/skill-salary-premium` | TOP15技能薪资溢价 | 关联薪资统计 |
| 22 | `/api/analysis/city-radar` | 城市多维雷达图 | 6维度（岗位数/薪资/企业数/学历/经验/密度） |

**性能优化**：
- `/api/analysis/dashboard-data` 聚合端点一次性返回所有仪表盘数据（15个图表数据集），减少请求数
- 10分钟内存缓存（模块级dict，600秒TTL）
- 所有端点支持 `?industry=` 可选过滤参数
- 岗位类型聚合使用Django `Case(When(...))` 在单个SQL查询中完成22种分类
- 技能词频统计使用原始SQL `CROSS JOIN SUBSTRING_INDEX` 避免N+1查询

#### 6.8.3 仪表盘图表（`dashboard.html`）

| 区域 | 图表 | 类型 | 尺寸 |
|------|------|------|------|
| KPI行 | 岗位总数/覆盖城市/招聘公司/平均月薪 | 统计卡片 | 4列 |
| Row 1左 | 全国招聘岗位热力图 | ECharts Map → 省份聚合 | 50% |
| Row 1右 | 学历与薪资关系 | 柱状图+折线 | 50% |
| Row 2左 | 城市薪资TOP10 | 横向柱状图 | 50% |
| Row 2右 | 热门行业分析 | 柱状图(数量)+折线(薪资) | 50% |
| Row 3 | 热门技能词云 | 词云图 | 100% |
| Row 4左 | 经验与薪资关系 | 折线图 | 50% |
| Row 4右 | 公司规模与薪资 | 分组柱状图 | 50% |
| Row 5左 | 薪资分布 | 直方图+KDE | 50% |
| Row 5右 | 福利词云 | 词云图 | 50% |

#### 6.8.4 科研级可视化（18张出版质量图表）

`figures/analysis/generate_all_figures.py` 生成18张符合学术出版标准的图表：

- **字体**：Microsoft YaHei / SimHei（中文）
- **调色板**：Okabe-Ito（色盲友好）
- **输出格式**：PDF（矢量）+ SVG（矢量）+ PNG（300 DPI）
- **图表编号**：fig01 至 fig18
- **文件**：每种格式 54 张图（18×3）

---

### 6.9 企业信息展示与企业推荐

#### 6.8.1 企业信息库

- **管理**：`apps/companies/`
- **数据量**：96家企业
- **信息维度**：公司名称、Logo、股票代码、行业门类、公司规模
- **Logo获取**：多个管理命令（`download_real_logos.py`, `fetch_logos.py`, `scrape_favicons.py` 等）
- **展示页面**：`companies.html`，支持搜索和筛选

#### 6.9.2 企业推荐（7因子评分算法）

**输入**：用户专业、技能、经验、期望城市、期望行业、兴趣方向、简历ID

**7因子企业评分模型**（`recommend/views.py`）：

| 因子 | 权重 | 计算方法 |
|------|------|---------|
| 技能匹配 | 40% | 用户技能集 ∩ 企业招聘岗位技能集的Jaccard相似度 |
| 行业匹配 | 25% | 用户期望行业 vs 企业所属行业的精确/部分匹配 |
| 经验匹配 | 15% | 用户经验年限 vs 企业岗位要求的序数相似度 |
| 学历匹配 | 10% | 用户学历 vs 企业岗位学历要求的匹配度 |
| 薪资竞争力 | 10% | 企业平均薪资 / 30,000的归一化比例 |
| 企业规模加分 | 5% | 大型企业（10000+人）额外加权 |
| 福利加分 | 加分项 | 检测高端福利关键词（期权/股票/年终奖/双休等） |

**企业综合评分公式**：
```
企业综合分 = avg(岗位得分) × 0.6 + max(岗位得分) × 0.3 + 岗位数量加分
```

**专业→行业映射**：`MAJOR_INDUSTRY_MAP` 覆盖40+个大学专业到目标行业的映射（如"计算机科学"→"信息传输/软件/IT"）

**AI增强**：可选的DeepSeek AI生成个性化推荐理由

**降级策略**：无筛选条件时返回Company表中的热门企业

**展示页面**：`enterprise_recommend.html`

#### 6.9.3 企业信息库

---

## 7. 前端架构

### 7.1 技术选型

| 技术 | 用途 |
|------|------|
| **Django Templates** | 服务端模板渲染，15个页面 |
| **Vanilla JavaScript** | 无框架依赖，纯原生JS |
| **ECharts 5.4.3** | 数据可视化图表（CDN引入） |
| **echarts-wordcloud 2.1.0** | 词云图 |
| **Lucide Icons** | SVG图标库（CDN引入） |
| **CSS Variables** | 设计系统变量（颜色/阴影/圆角） |

### 7.2 页面清单

| # | 页面 | 模板文件 | 功能 | 大小 |
|---|------|---------|------|------|
| 1 | 首页/封面 | `cover.html` | 平台介绍、功能介绍、数据统计展示 | 959行 |
| 2 | 可视化分析 | `dashboard.html` | 多维度数据图表仪表盘（10+图表） | 929行 |
| 3 | AI薪资预测 | `predict.html` | 表单输入+预测结果+能力雷达图+AI分析 | 1004行 |
| 4 | AI风险雷达 | `job_risk.html` | JD输入→风险评分+雷达图+转型建议 | 516行 |
| 5 | AI模拟面试 | `interview.html` | 摄像头+麦克风+实时对话+评估报告 | 429行 |
| 6 | 职鼠精AI助手 | `zhishujing.html` | 聊天界面+流式对话 | 361行 |
| 7 | 企业信息 | `companies.html` | 企业搜索+Logo展示+信息卡 | 693行 |
| 8 | 企业推荐 | `enterprise_recommend.html` | 个性化企业匹配 | 545行 |
| 9 | 简历分析 | `resume.html` | 简历上传+分析报告 | 213行 |
| 10 | 用户中心 | `profile.html` | 个人信息+历史记录 | 1005行 |
| 11 | 登录注册 | `login.html` | JWT登录+注册 | 478行 |
| 12 | 管理面板 | `admin_panel.html` | 系统管理 | 134行 |
| 13 | 导航页 | `index.html` | 导航入口 | 271行 |
| — | 基础框架 | `base.html` | 侧边栏导航+全局CSS变量+布局 | 1174行 |

### 7.3 全局设计系统

```css
:root {
    --primary: #2563EB;          /* 主色-蓝 */
    --accent: #F97316;           /* 强调色-橙 */
    --success: #16A34A;          /* 成功-绿 */
    --danger: #DC2626;           /* 危险-红 */
    --purple: #7C3AED;           /* 紫色-AI/科技感 */
    --bg: #F6F8FC;               /* 背景色 */
    --card: #FFFFFF;             /* 卡片白 */
    --sidebar-w: 240px;          /* 侧边栏宽度 */
    --radius: 12px;              /* 标准圆角 */
    --radius-lg: 18px;           /* 大圆角 */
    --shadow: 0 8px 24px rgba(15,23,42,0.06);  /* 卡片阴影 */
}
```

### 7.4 静态资源

| 资源 | 大小 | 用途 |
|------|------|------|
| `china.json` | 634KB | 全国地图GeoJSON（ECharts热力图） |
| `api.js` | 2KB | 前端API调用封装 |
| `auth.js` | 1.5KB | JWT认证逻辑 |
| `interview.js` | 37KB | 面试页面交互（WebRTC+WebSocket） |
| `resume.js` | 18KB | 简历页面交互 |

---

## 8. 技术栈总览

### 8.1 后端技术栈

| 层级 | 技术 | 版本/说明 |
|------|------|---------|
| **Web框架** | Django | 5.x |
| **API框架** | Django REST Framework | 3.x |
| **WebSocket** | Django Channels | 4.x |
| **数据库** | MySQL | 8.0, InnoDB |
| **ORM** | Django ORM | 含原生SQL回退 |
| **认证** | Simple JWT | Access(24h) + Refresh(7d) |
| **CORS** | django-cors-headers | 条件开放 |
| **AI API** | DeepSeek Chat API | `deepseek-chat`模型 |
| **计算机视觉** | DeepFace | 微表情分析 |
| **音频处理** | librosa | 语音特征提取 |
| **浏览器自动化** | Playwright, DrissionPage | 爬虫+HTML渲染 |
| **数据处理** | Pandas, NumPy | 数据清洗与统计 |

### 8.2 机器学习技术栈

| 技术 | 用途 |
|------|------|
| **XGBoost** | Stacking Base Learner 1 |
| **LightGBM** | Stacking Base Learner 2 |
| **CatBoost** | Stacking Base Learner 3（可选） |
| **scikit-learn (Ridge)** | Meta Model / 降级模型 |
| **scikit-learn (KFold)** | 5折交叉验证 |
| **scikit-learn (TfidfVectorizer)** | 技能文本向量化 |
| **SHAP** | 模型可解释性（`shap_explainer.py`） |
| **scipy.stats** | 统计分析 |

### 8.3 大数据技术栈

| 技术 | 用途 |
|------|------|
| **PySpark** | 11维度分布式分析 |
| **MySQL JDBC Connector** | Spark→MySQL直连 |
| **HDFS (模拟)** | Hive风格分区CSV存储 |

### 8.4 前端技术栈

| 技术 | 用途 |
|------|------|
| **ECharts 5.4.3** | 8种图表类型 |
| **echarts-wordcloud** | 词云图 |
| **Lucide Icons** | SVG图标系统 |
| **Vanilla JS** | 无框架依赖 |
| **Fetch API** | AJAX请求 |
| **WebSocket API** | 实时面试通信 |
| **MediaRecorder API** | 面试音视频采集 |

---

## 9. 数据统计

### 9.1 数据量

| 指标 | 数值 | 备注 |
|------|------|------|
| **岗位总记录数** | **86,942条（活跃）** / 88,132条（含非活跃） | BOSS直聘84,444条为主，覆盖综合渠道/猎聘/51job等 |
| **覆盖城市数** | **214个** | 涵盖31个省级行政区 |
| **招聘企业数** | **38,391家** | 覆盖从初创到上市公司的全规模企业 |
| **数据来源** | BOSS直聘 97.1% / 综合渠道 2.7% / 其他 0.2% | 7个数据源 |
| **平均薪资** | **7,879元/月** | 范围200~250,461元，标准差6,925元 |
| **数据真实性** | **100%真实招聘平台数据** | 无合成数据 |
| **数据时间** | 2026年6-7月 | 最近2个月内的活跃岗位 |

### 9.2 城市梯队分布（活跃岗位）

| 梯队 | 代表城市 | 城市数 |
|------|---------|--------|
| T1一线 | 北京(6,008), 上海(5,123), 深圳(2,888), 广州(2,585) | 4 |
| T2新一线 | 杭州(2,086), 苏州(1,505), 成都(1,500), 南京(1,220), 武汉(1,189)等 | 15 |
| T3二线 | 无锡, 昆明, 大连, 厦门等 | 30 |
| T4三四线 | 各地级市 | ~165 |

### 9.3 TOP15城市（活跃岗位）

| 排名 | 城市 | 岗位数 | 平均薪资 |
|------|------|--------|---------|
| 1 | 北京 | 6,008 | ¥11,954 |
| 2 | 上海 | 5,123 | ¥11,351 |
| 3 | 深圳 | 2,888 | ¥8,920 |
| 4 | 广州 | 2,585 | ¥7,315 |
| 5 | 杭州 | 2,086 | ¥8,274 |
| 6 | 苏州 | 1,505 | ¥8,594 |
| 7 | 成都 | 1,500 | ¥6,829 |
| 8 | 石家庄 | 1,223 | ¥6,657 |
| 9 | 南京 | 1,220 | ¥7,412 |
| 10 | 沈阳 | 1,206 | ¥6,772 |
| 11 | 武汉 | 1,189 | ¥6,998 |
| 12 | 哈尔滨 | 1,179 | ¥6,894 |
| 13 | 昆明 | 1,161 | ¥7,701 |
| 14 | 南通 | 1,135 | ¥6,540 |
| 15 | 佛山 | 1,132 | ¥6,799 |

### 9.4 学历分布（活跃岗位）

| 学历 | 数量 | 占比 |
|------|------|------|
| 大专 | 30,561 | 35.1% |
| 本科 | 23,993 | 27.6% |
| 学历不限 | 19,133 | 22.0% |
| 中专/中技 | 5,860 | 6.7% |
| 高中 | 4,845 | 5.6% |
| 硕士 | 1,167 | 1.3% |
| 初中及以下 | 1,143 | 1.3% |
| 博士 | 240 | 0.3% |

### 9.5 经验要求分布（活跃岗位）

| 经验 | 数量 | 占比 |
|------|------|------|
| 经验不限 | 29,869 | 34.4% |
| 1-3年 | 27,899 | 32.1% |
| 3-5年 | 16,820 | 19.3% |
| 5-10年 | 5,785 | 6.7% |
| 1年以内 | 4,430 | 5.1% |
| 在校/应届 | 923 | 1.1% |
| 10年以上 | 897 | 1.0% |

### 9.6 行业分布（活跃岗位，13个门类）

| 行业 | 数量 | 占比 |
|------|------|------|
| 信息传输/软件/IT | 22,985 | 26.4% |
| 批发/零售/电商 | 12,698 | 14.6% |
| 教育/培训 | 8,840 | 10.2% |
| 医疗健康 | 7,585 | 8.7% |
| 其他 | 7,082 | 8.1% |
| 制造业 | 6,339 | 7.3% |
| 交通运输/物流 | 5,067 | 5.8% |
| 文化/传媒/娱乐 | 4,098 | 4.7% |
| 政府/科研/NPO | 3,106 | 3.6% |
| 金融业 | 3,100 | 3.6% |
| 房地产/建筑 | 2,519 | 2.9% |
| 住宿/餐饮/旅游 | 1,909 | 2.2% |
| 能源/环保 | 1,614 | 1.9% |

### 9.7 公司规模分布（活跃岗位）

| 规模 | 数量 | 占比 |
|------|------|------|
| 20-99人 | 30,809 | 35.4% |
| 0-20人 | 22,594 | 26.0% |
| 100-499人 | 18,036 | 20.7% |
| 1000-9999人 | 6,817 | 7.8% |
| 10000人以上 | 4,575 | 5.3% |
| 500-999人 | 4,103 | 4.7% |

### 9.8 岗位类型TOP10（活跃岗位）

| 岗位类型 | 数量 |
|---------|------|
| 销售专员 | 5,376 |
| Java开发 | 5,241 |
| 司机 | 5,131 |
| 护士 | 4,639 |
| 教师 | 4,555 |
| 采购专员 | 4,487 |
| 会计 | 4,458 |
| 客服 | 4,249 |
| 行政专员 | 3,624 |
| 普工 | 2,965 |

### 9.9 CSV数据文件

```
src/crawler/spider/data/csv/     (~57 MB 总计)
├── final_balanced_data.csv       15.1 MB  ← 最终平衡数据集
├── merged_all.csv                10.1 MB  ← 合并全量数据
├── employment_backup.csv         10.2 MB  ← DB备份
├── t2_full_jobs.csv               3.6 MB
├── urgent_jobs_batch1.csv         4.8 MB
├── balanced_data.csv              2.9 MB
├── medium_jobs_batch1.csv         2.2 MB
├── t1_listener_jobs.csv           1.4 MB
└── (其他中间文件)                 ~6 MB
```

---

## 10. 系统部署架构

### 10.1 开发环境

- **操作系统**：Windows 11 Home China
- **Python**：3.11
- **Java**：JDK 8/11（Spark依赖）
- **MySQL**：本地实例，端口3306
- **浏览器**：Chromium（Playwright爬虫）

### 10.2 Django配置

```python
# config/settings.py 核心配置
DEBUG = True/False  (环境变量控制)
ALLOWED_HOSTS = ['localhost', '127.0.0.1', ...]
DATABASE = MySQL (db_spark_job_b)
STATIC_URL = '/static/'
MEDIA_URL = '/media/'
LANGUAGE_CODE = 'zh-hans'
TIME_ZONE = 'Asia/Shanghai'

# JWT
SIMPLE_JWT: Access Token 24小时, Refresh Token 7天

# CORS
DEBUG模式全开放, 生产模式白名单

# API限流
Anon: 100次/小时, User: 1000次/小时
AI调用: 30次/小时 (注册/登录/预测)
Auth操作: 10次/分钟 (登录/注册)

# Channels (WebSocket)
InMemoryChannelLayer (开发)
```

### 10.3 安全配置（生产模式）

```python
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
X_FRAME_OPTIONS = 'DENY'
```

### 10.4 安装依赖

```bash
# requirements.txt
Django>=5.0
djangorestframework
django-cors-headers
djangorestframework-simplejwt
channels
mysqlclient
pandas
numpy
scikit-learn
xgboost
lightgbm
pyspark
findspark
requests
playwright
DeepFace
librosa
matplotlib
seaborn
scipy
shap
pymysql
```

---

## 附录：关键文件索引

| 模块 | 关键文件 |
|------|---------|
| 薪资预测核心 | `src/backend/apps/predict/predictor.py` (369行), `capability_scorer.py` (602行), `feature_engineer.py` (162行), `ensemble_model.py`, `market_calibrator.py`, `fusion_engine.py` |
| 风险评估 | `src/backend/apps/jobrisk/risk_calculator.py` (1000+行) |
| 视频面试 | `src/backend/apps/interview/analyzers/evaluator.py`, `face.py`, `voice.py`, `question_generator.py` |
| AI助手 | `src/backend/utils/ai_client.py` (303行), `src/backend/apps/zhishujing/dispatcher.py`, `persona.py` |
| 简历分析 | `src/backend/apps/resume/analyzer.py` |
| 行业分类 | `src/backend/apps/industry/classifier.py` |
| 数据模型 | `src/backend/apps/jobs/models.py` (Employment表, 22字段) |
| 爬虫引擎 | `src/crawler/spider/spider_manager.py`, `boss_api_spider.py`, `scheduler.py` |
| ETL管道 | `src/backend/scraper/pipeline.py`, `config.py` |
| Spark分析 | `src/spark/analysis_jobs.py` (11维度), `config.py` |
| Django配置 | `src/backend/config/settings.py` (210行) |
| 数据报告 | `src/crawler/spider/data/final_data_analysis_report.txt` (48,326条/214城市) |
