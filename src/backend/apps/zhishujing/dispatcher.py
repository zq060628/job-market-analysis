"""
职鼠精 — 能力分发器
根据用户意图自动路由到对应的专业处理能力
"""
import json
import re
import logging
from django.db.models import Avg, Count, Q

logger = logging.getLogger(__name__)

# ==================== 能力定义 ====================

ABILITY_DEFINITIONS = {
    "salary_prediction": {
        "name": "薪资预测",
        "icon": "dollar-sign",
        "keywords": [
            "薪资", "工资", "月薪", "年薪", "待遇", "收入", "报酬",
            "多少钱", "值多少", "能拿多少", "薪资范围", "工资水平",
            "预测", "估算", "定价", "市场价",
        ],
        "system_prompt_snippet": """
## 薪资预测能力
你现在需要帮用户预测薪资。注意：
1. 引导用户提供：城市、学历、经验、岗位类型、行业等关键信息
2. 如果信息不完整，友好地追问缺失的关键信息
3. 结合市场数据给出合理的薪资范围
4. 解释影响薪资的关键因素
5. 用「本鼠根据平台数据估算…」「吱吱~ 这个岗位在XX城市…」等口吻表达
""",
    },

    "resume_analysis": {
        "name": "简历分析",
        "icon": "file-text",
        "keywords": [
            "简历", "CV", "resume", "求职信", "履历",
            "改写", "修改", "优化", "完善", "改进",
            "分析", "诊断", "评估", "打分", "评分",
            "STAR", "ATS", "格式", "排版",
        ],
        "system_prompt_snippet": """
## 简历分析能力
用户需要简历方面的帮助。注意：
1. 如果用户提供了简历文本，逐段分析其优缺点
2. 检查：结构完整性、内容质量、ATS友好度、语言表达、格式规范
3. 每条建议都要有具体的before/after改写示例
4. 用「本鼠帮你仔细看了下这份简历…」「吱吱~ 这段经历可以写得更有力哦！」等口吻表达
""",
    },

    "interview_prep": {
        "name": "面试辅导",
        "icon": "target",
        "keywords": [
            "面试", "面经", "面试官", "HR面", "技术面", "群面",
            "反问", "自我介绍", "面试题", "面试技巧", "面试准备",
            "模拟面试", "压力面", "行为面试",
        ],
        "system_prompt_snippet": """
## 面试辅导能力
用户需要面试相关帮助。注意：
1. 了解目标岗位和面试阶段
2. 提供针对性的答题框架（STAR法则、3C原则等）
3. 给出具体的回答示例
4. 推荐使用平台的AI模拟面试功能进行实战
5. 用「本鼠面试过上千场…」「吱吱~ 这个问题HR最爱问了！」等口吻表达
""",
    },

    "career_planning": {
        "name": "职业规划",
        "icon": "map",
        "keywords": [
            "规划", "发展", "职业", "转行", "跳槽", "晋升",
            "前景", "趋势", "方向", "路径", "出路", "迷茫",
            "应届", "毕业", "第一份工作", "行业选择", "岗位选择",
            "未来", "升职", "瓶颈",
        ],
        "system_prompt_snippet": """
## 职业规划能力
用户需要职业规划方面的指导。注意：
1. 先了解用户的背景和现状
2. 给出分阶段的规划建议（短期1年、中期3年、长期5年）
3. 推荐具体的学习资源和成长路径
4. 帮助用户评估转行的可行性和代价
5. 用「本鼠帮你捋一捋…」「吱吱~ 你的背景很适合往XX方向发展！」等口吻表达
""",
    },

    "market_insight": {
        "name": "市场行情",
        "icon": "trending-up",
        "keywords": [
            "市场", "行情", "热门", "趋势", "需求", "行业",
            "排名", "对比", "哪个城市", "哪个行业", "哪个岗位",
            "缺口", "饱和", "前景", "增长", "下降",
        ],
        "system_prompt_snippet": """
## 市场行情能力
用户想了解招聘市场行情。注意：
1. 查询平台最新数据来支撑回答
2. 给出具体的数据对比（城市、行业、岗位）
3. 解释数据背后的趋势和原因
4. 用「根据平台最新数据…」「吱吱~ 目前最火的方向是…」等口吻表达
""",
    },

    "enterprise_recommend": {
        "name": "企业推荐",
        "icon": "building-2",
        "keywords": [
            "公司", "企业", "大厂", "独角兽", "外企", "国企",
            "推荐", "适合", "匹配", "投递", "内推",
            "BAT", "字节", "阿里", "腾讯", "华为",
        ],
        "system_prompt_snippet": """
## 企业推荐能力
用户想了解企业相关建议。注意：
1. 了解用户的专业背景和技能栈
2. 推荐匹配的企业类型和具体公司
3. 分析不同企业的优缺点（薪资、成长、稳定性、文化）
4. 给出投递策略建议
5. 用「本鼠帮你筛选了几家…」「吱吱~ 这家公司的技术栈和你很匹配！」等口吻表达
""",
    },

    "general": {
        "name": "通用对话",
        "icon": "message-circle",
        "keywords": [],  # 兜底匹配
        "system_prompt_snippet": "",
    },
}


class IntentDetector:
    """基于关键词的意图识别器（轻量级，不需要额外API调用）"""

    def __init__(self):
        # 预编译正则
        self._compiled_patterns = {}
        for ability_id, ability_def in ABILITY_DEFINITIONS.items():
            if ability_def["keywords"]:
                pattern = '|'.join(re.escape(kw) for kw in ability_def["keywords"])
                self._compiled_patterns[ability_id] = re.compile(pattern, re.IGNORECASE)

    def detect(self, user_message: str) -> list:
        """
        检测用户意图，返回匹配的能力列表（按匹配度排序）
        Args:
            user_message: 用户输入的消息
        Returns:
            [{"ability_id": "salary_prediction", "score": 3, "name": "薪资预测"}, ...]
        """
        scores = []
        for ability_id, pattern in self._compiled_patterns.items():
            matches = pattern.findall(user_message)
            if matches:
                # 唯一关键词数量作为分数
                unique_matches = len(set(m.lower() for m in matches))
                ability_def = ABILITY_DEFINITIONS[ability_id]
                scores.append({
                    "ability_id": ability_id,
                    "score": unique_matches,
                    "name": ability_def["name"],
                    "icon": ability_def["icon"],
                })

        # 按分数降序排列
        scores.sort(key=lambda x: x["score"], reverse=True)

        # 如果没有任何匹配，返回 general
        if not scores:
            scores.append({
                "ability_id": "general",
                "score": 0,
                "name": "通用对话",
                "icon": "message-circle",
            })

        return scores

    def get_top_ability(self, user_message: str) -> dict:
        """获取最匹配的单一能力"""
        results = self.detect(user_message)
        return results[0] if results else {
            "ability_id": "general",
            "score": 0,
            "name": "通用对话",
            "icon": "message-circle",
        }

    def get_ability_prompt(self, ability_id: str) -> str:
        """获取指定能力的专业提示词片段"""
        ability = ABILITY_DEFINITIONS.get(ability_id, ABILITY_DEFINITIONS["general"])
        return ability.get("system_prompt_snippet", "")


class MarketDataProvider:
    """市场数据提供器 — 为对话注入实时数据上下文"""

    @staticmethod
    def build_context(industry: str = '') -> str:
        """
        构建市场数据上下文（自然语言）
        只查询关键数据，避免上下文过长
        """
        try:
            from apps.jobs.models import Employment

            parts = []
            base_qs = Employment.objects.exclude(avg_salary__isnull=True)

            # 1. 全国概览
            overall = base_qs.aggregate(avg=Avg('avg_salary'), cnt=Count('id'))
            if overall['avg']:
                parts.append(
                    f"【全国概况】共{overall['cnt']:,}条岗位数据，"
                    f"整体平均月薪{int(overall['avg']):,}元"
                )

            # 2. 热门岗位 TOP5
            hot_jobs = (
                base_qs.exclude(type='')
                .values('type')
                .annotate(cnt=Count('id'), avg=Avg('avg_salary'))
                .order_by('-cnt')[:5]
            )
            if hot_jobs:
                lines = ['【热门岗位TOP5】']
                for i, j in enumerate(hot_jobs, 1):
                    lines.append(
                        f"  {i}. {j['type']} — {j['cnt']}个岗位, "
                        f"均薪{int(j['avg'] or 0):,}元/月"
                    )
                parts.append('\n'.join(lines))

            # 3. 热门城市 TOP5
            hot_cities = (
                base_qs.exclude(city='')
                .values('city')
                .annotate(cnt=Count('id'), avg=Avg('avg_salary'))
                .order_by('-cnt')[:5]
            )
            if hot_cities:
                lines = ['【热门城市TOP5】']
                for i, c in enumerate(hot_cities, 1):
                    lines.append(
                        f"  {i}. {c['city']} — {c['cnt']}个岗位, "
                        f"均薪{int(c['avg'] or 0):,}元/月"
                    )
                parts.append('\n'.join(lines))

            # 4. 行业概览
            industries = (
                base_qs.exclude(Q(industry_category='') | Q(industry_category__isnull=True))
                .values('industry_category')
                .annotate(cnt=Count('id'), avg=Avg('avg_salary'))
                .order_by('-cnt')[:5]
            )
            if industries:
                lines = ['【热门行业TOP5】']
                for i, ind in enumerate(industries, 1):
                    lines.append(
                        f"  {i}. {ind['industry_category']} — {ind['cnt']}个岗位, "
                        f"均薪{int(ind['avg'] or 0):,}元/月"
                    )
                parts.append('\n'.join(lines))

            # 5. 学历-薪资关系
            edu_salary = (
                base_qs.exclude(education='')
                .values('education')
                .annotate(avg=Avg('avg_salary'), cnt=Count('id'))
                .order_by('-avg')
            )
            if edu_salary:
                lines = ['【学历薪资梯度】']
                for e in edu_salary:
                    lines.append(
                        f"  {e['education']} — 均薪{int(e['avg'] or 0):,}元/月 "
                        f"({e['cnt']}个岗位)"
                    )
                parts.append('\n'.join(lines))

            return '\n\n'.join(parts) if parts else '暂无市场数据'

        except Exception as e:
            logger.error(f"Build market context error: {e}")
            return '市场数据暂不可用'


# 全局单例
_detector = None
_market_provider = None


def get_detector():
    global _detector
    if _detector is None:
        _detector = IntentDetector()
    return _detector


def get_market_provider():
    global _market_provider
    if _market_provider is None:
        _market_provider = MarketDataProvider()
    return _market_provider
