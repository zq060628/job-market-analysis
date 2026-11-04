"""
文本处理工具函数 — 跨模块共享
"""
import re


def parse_skills(text):
    """
    解析技能字段为集合。
    输入格式: "Python, Java, 机器学习, 数据分析"
    返回: {'Python', 'Java', '机器学习', '数据分析'}
    """
    if not text:
        return set()
    skills = set()
    for s in str(text).split(','):
        s = s.strip()
        if s and len(s) < 60:
            skills.add(s)
    return skills


def parse_skills_list(text):
    """解析技能字段为有序列表（去重、排序）"""
    return sorted(parse_skills(text))


def normalize_company_name(name):
    """
    规范化公司名称 — 去除常见后缀。
    例如: "阿里巴巴（中国）有限公司" → "阿里巴巴"
    """
    if not name:
        return ''
    result = str(name)
    suffixes = [
        '股份有限公司', '有限责任公司', '有限公司',
        '（中国）', '(中国)', '（北京）', '(北京)',
        '（上海）', '(上海)', '（深圳）', '(深圳)',
        '（杭州）', '(杭州)', '（广州）', '(广州)',
        '（集团）', '(集团)',
    ]
    for suffix in sorted(suffixes, key=len, reverse=True):
        result = result.replace(suffix, '')
    # 去除末尾括号
    result = re.sub(r'（[^）]*）$', '', result)
    result = re.sub(r'\([^)]*\)$', '', result)
    return result.strip()
