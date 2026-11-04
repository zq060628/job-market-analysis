-- ============================================================
-- employment 表增量调度所需字段的 DDL
-- ============================================================
-- 说明: employment 表使用 Django managed=False，
--       因此不能通过 migrate 添加字段，需手动执行此 SQL。
--
-- 执行方式:
--   mysql -u root -p db_spark_job_b < migration_add_version.sql
--
-- 安全说明:
--   - 所有 ALTER 均使用 IF NOT EXISTS 语义（通过 information_schema 检查）
--   - 默认值不会影响已有数据
-- ============================================================

-- 1. 检查 data_version 列是否存在，不存在则添加
--    用于标记每条数据的入库批次，支持版本追溯和回滚
SET @exist := (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = 'db_spark_job_b'
      AND TABLE_NAME = 'employment'
      AND COLUMN_NAME = 'data_version');

SET @sql := IF(@exist = 0,
    'ALTER TABLE employment ADD COLUMN data_version VARCHAR(50) DEFAULT '''' COMMENT ''数据版本标识(批次run_id)'' AFTER data_source',
    'SELECT ''data_version 列已存在，跳过'' AS msg');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 2. 检查 is_active 列是否存在，不存在则添加
--    用于软删除/下架标记（1=在招, 0=可能已下架）
SET @exist := (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = 'db_spark_job_b'
      AND TABLE_NAME = 'employment'
      AND COLUMN_NAME = 'is_active');

SET @sql := IF(@exist = 0,
    'ALTER TABLE employment ADD COLUMN is_active TINYINT(1) DEFAULT 1 COMMENT ''是否仍在招聘(1=是 0=已下架)'' AFTER data_version',
    'SELECT ''is_active 列已存在，跳过'' AS msg');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 3. 检查 post_time 列是否存在，不存在则添加
SET @exist := (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = 'db_spark_job_b'
      AND TABLE_NAME = 'employment'
      AND COLUMN_NAME = 'post_time');

SET @sql := IF(@exist = 0,
    'ALTER TABLE employment ADD COLUMN post_time DATE DEFAULT NULL COMMENT ''岗位发布时间'' AFTER is_active',
    'SELECT ''post_time 列已存在，跳过'' AS msg');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 4. 为 data_version 添加索引（加速版本查询和回滚操作）
SET @exist := (SELECT COUNT(*) FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = 'db_spark_job_b'
      AND TABLE_NAME = 'employment'
      AND INDEX_NAME = 'idx_data_version');

SET @sql := IF(@exist = 0,
    'ALTER TABLE employment ADD INDEX idx_data_version (data_version)',
    'SELECT ''idx_data_version 索引已存在，跳过'' AS msg');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 5. 为 business key (name+company+city) 添加联合索引（加速 Upsert 查重）
SET @exist := (SELECT COUNT(*) FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = 'db_spark_job_b'
      AND TABLE_NAME = 'employment'
      AND INDEX_NAME = 'idx_name_company_city');

SET @sql := IF(@exist = 0,
    'ALTER TABLE employment ADD INDEX idx_name_company_city (name(100), company(100), city(50))',
    'SELECT ''idx_name_company_city 索引已存在，跳过'' AS msg');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- ============================================================
-- 验证迁移结果
-- ============================================================
SELECT '[OK] 迁移执行完成，当前 employment 表结构:' AS '';
SHOW COLUMNS FROM employment;
SHOW INDEX FROM employment;
