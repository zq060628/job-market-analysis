# 招聘数据原始采集批次

下表统计数据行，不含表头。不同批次可以包含相同职位。测试批次保留了实际采集的记录。

| 文件 | 行数 | 批次 |
| --- | ---: | --- |
| [job_data.csv](job_data.csv) | 600 | 早期采集 |
| [real_jobs_5000.csv](real_jobs_5000.csv) | 5,040 | BOSS 直聘采集 |
| [t1_jobs.csv](t1_jobs.csv) | 1,110 | T1 早期采集 |
| [t1_full_jobs.csv](t1_full_jobs.csv) | 2,400 | T1 扩展采集 |
| [t1_listener_jobs.csv](t1_listener_jobs.csv) | 4,320 | T1 监听采集 |
| [t2_full_jobs.csv](t2_full_jobs.csv) | 11,775 | T2 扩展采集 |
| [urgent_jobs_batch1.csv](urgent_jobs_batch1.csv) | 17,640 | 第一批重点城市采集 |
| [medium_jobs_batch1.csv](medium_jobs_batch1.csv) | 7,590 | 第一批其他城市采集 |
| [batch3_cities.csv](batch3_cities.csv) | 3,720 | 第三批城市补采 |
| [test_hybrid.csv](test_hybrid.csv) | 780 | 混合爬虫试采 |
| **合计** | **54,975** | |

CSV 使用 UTF-8 编码。早期的 `job_data.csv` 表头为 12 列，其中 15 行额外带有行业和来源字段，读取时需兼容两种行宽。其他批次均为 15 列。

`urgent_jobs_batch1.csv` 的职位描述中有两处联系电话以 `[已遮盖]` 替换，未移除对应的招聘记录。
