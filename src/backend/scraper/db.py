"""
数据库操作模块 — MySQL读取/写入/去重
"""
import pymysql
import logging
from datetime import date
from .config import DB_CONFIG

logger = logging.getLogger('scraper.db')


class Database:
    """招聘数据库管理"""

    def __init__(self):
        self.conn = pymysql.connect(**DB_CONFIG)
        self.cursor = self.conn.cursor()

    def close(self):
        self.cursor.close()
        self.conn.close()

    # ==================== 清理 ====================

    def delete_synthetic_data(self):
        """删除综合生成的数据"""
        sql = "DELETE FROM employment WHERE data_source = '综合生成'"
        self.cursor.execute(sql)
        deleted = self.cursor.rowcount
        self.conn.commit()
        logger.info(f"已删除 {deleted} 条综合生成数据")
        return deleted

    def deactivate_synthetic_backup(self):
        """将综合生成数据标记为不活跃（软删除备份）"""
        sql = "UPDATE employment SET is_active = 0 WHERE data_source = '综合生成'"
        self.cursor.execute(sql)
        updated = self.cursor.rowcount
        self.conn.commit()
        logger.info(f"已标记 {updated} 条综合生成数据为不活跃")
        return updated

    # ==================== 查询 ====================

    def get_city_counts(self):
        """获取各城市岗位数量分布"""
        sql = """
            SELECT city, COUNT(*) as cnt
            FROM employment
            WHERE is_active = 1
            GROUP BY city
            ORDER BY cnt DESC
        """
        self.cursor.execute(sql)
        return {row[0]: row[1] for row in self.cursor.fetchall()}

    def get_total_count(self):
        self.cursor.execute("SELECT COUNT(*) FROM employment WHERE is_active = 1")
        return self.cursor.fetchone()[0]

    def get_industry_counts(self):
        sql = """
            SELECT industry_category, COUNT(*) as cnt
            FROM employment
            WHERE is_active = 1
            GROUP BY industry_category
        """
        self.cursor.execute(sql)
        return {row[0]: row[1] for row in self.cursor.fetchall()}

    def exists(self, name, company, city):
        """检查岗位是否已存在（去重）"""
        sql = """
            SELECT COUNT(*) FROM employment
            WHERE name = %s AND company = %s AND city = %s AND is_active = 1
        """
        self.cursor.execute(sql, (name, company, city))
        return self.cursor.fetchone()[0] > 0

    def get_existing_keys(self):
        """获取所有已有岗位的去重键集合"""
        sql = """
            SELECT CONCAT(name, '||', company, '||', city)
            FROM employment WHERE is_active = 1
        """
        self.cursor.execute(sql)
        return set(row[0] for row in self.cursor.fetchall())

    # ==================== 写入 ====================

    def insert_job(self, job: dict):
        """插入单条岗位数据"""
        sql = """
            INSERT INTO employment
            (name, region, company, scale, min_salary, max_salary, avg_salary,
             education, experience, label, skill, welfare, city, type,
             industry_category, industry_sub, data_source, post_time, job_tags)
            VALUES
            (%(name)s, %(region)s, %(company)s, %(scale)s,
             %(min_salary)s, %(max_salary)s, %(avg_salary)s,
             %(education)s, %(experience)s, %(label)s, %(skill)s, %(welfare)s,
             %(city)s, %(type)s, %(industry_category)s, %(industry_sub)s,
             %(data_source)s, %(post_time)s, %(job_tags)s)
        """
        try:
            self.cursor.execute(sql, job)
            self.conn.commit()
            return self.cursor.lastrowid
        except Exception as e:
            self.conn.rollback()
            logger.error(f"插入失败: {e} | {job.get('name')} - {job.get('company')}")
            return None

    def insert_batch(self, jobs: list):
        """批量插入岗位数据"""
        if not jobs:
            return 0
        sql = """
            INSERT INTO employment
            (name, region, company, scale, min_salary, max_salary, avg_salary,
             education, experience, label, skill, welfare, city, type,
             industry_category, industry_sub, data_source, post_time, job_tags)
            VALUES
            (%(name)s, %(region)s, %(company)s, %(scale)s,
             %(min_salary)s, %(max_salary)s, %(avg_salary)s,
             %(education)s, %(experience)s, %(label)s, %(skill)s, %(welfare)s,
             %(city)s, %(type)s, %(industry_category)s, %(industry_sub)s,
             %(data_source)s, %(post_time)s, %(job_tags)s)
        """
        inserted = 0
        for job in jobs:
            try:
                self.cursor.execute(sql, job)
                self.conn.commit()
                inserted += 1
            except Exception as e:
                self.conn.rollback()
                logger.warning(f"批量插入跳过: {e}")
        logger.info(f"批量插入: {inserted}/{len(jobs)} 条成功")
        return inserted

    # ==================== 统计 ====================

    def stats(self):
        return {
            'total': self.get_total_count(),
            'cities': self.get_city_counts(),
            'industries': self.get_industry_counts(),
        }
