# 职瞰未来 · 招聘数据分析与 AI 薪资预测

上海大学通信与信息工程学院《认识实习》项目。系统提供招聘数据查询、就业市场分析、薪资预测、简历分析和模拟面试。

| 目录 | 内容 |
| --- | --- |
| `src/backend` | Django、Django REST Framework、Channels；页面由 Django 模板和 ECharts 渲染 |
| `src/crawler/spider` | 多平台招聘数据采集、清洗和入库脚本 |
| `src/spark` | PySpark 批量分析 |
| `docs` | 系统架构和功能设计文档 |
| `figures` | 报告使用的图表、架构图及生成源；分析图的 SVG/PDF 可在本地重生成 |

数据流程：采集 → CSV/HDFS 存储 → 清洗和统计 → MySQL → Django API 和看板。

## 本地运行

准备 Python 3.11 和 MySQL。以下命令以 Windows PowerShell 为例，在仓库根目录执行：

```powershell
python -m venv .venv
cd src/backend
..\..\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env # 仅在 .env 不存在时执行
```

在 `.env` 中配置 `DB_*` 和 `DJANGO_SECRET_KEY`，本地 HTTP 调试设为 `DJANGO_DEBUG=True`。需要调用 DeepSeek 的功能还需填写 `DEEPSEEK_API_KEY`。

创建配置指定的 MySQL 数据库。招聘查询和看板使用已有的 `employment` 表，其结构见 [招聘数据模型](src/backend/apps/jobs/models.py)。Django 迁移不会创建该表，也不会自动导入数据。

```powershell
..\..\.venv\Scripts\python.exe manage.py migrate
..\..\.venv\Scripts\python.exe manage.py collectstatic --noinput
..\..\.venv\Scripts\python.exe -m daphne -b 127.0.0.1 -p 8000 config.asgi:application
```

打开 [本地首页](http://127.0.0.1:8000)。Daphne 同时提供网页和模拟面试使用的 WebSocket。

## 招聘数据

[原始采集批次](src/crawler/spider/data/csv/README.md)包含 10 个 CSV、54,975 行记录。数据已遮盖两处联系电话，保留原始批次、字段和重复记录。导入 MySQL 前需统一字段并去重。数据库备份、HDFS 快照和加工中间文件不随仓库分发。

爬虫和 Spark 是独立工具，运行前请确认数据来源和连接配置。独立脚本可能不读取 Django 的 `.env`；依赖数据库的脚本需要设置相应的环境变量（包括 `DB_PASSWORD`）。模型训练和视频表情分析需要额外的依赖（如 `scikit-learn`、`shap` 和 `deepface`）；训练得到的模型文件保存在本地。

从仓库根目录运行 `python figures/analysis/generate_all_figures.py --input <清洗后的CSV>` 可重生成分析图。输入需包含标准化的职位字段及数值薪资。
