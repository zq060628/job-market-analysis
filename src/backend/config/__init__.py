import pymysql
pymysql.install_as_MySQLdb()

# 绕过 MySQL 版本检查，兼容 MySQL 5.7
from django.db.backends.mysql.base import DatabaseWrapper as MySQLDatabaseWrapper
MySQLDatabaseWrapper.check_database_version_supported = lambda self: None
