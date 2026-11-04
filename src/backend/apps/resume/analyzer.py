"""
DeepSeek API 简历分析客户端（增强版）
基于 DeepSeek 大模型，对简历文本进行深度专业分析和优化建议
使用职鼠精统一 DeepSeek 客户端
"""
import json
import re
import logging
from utils.ai_client import get_client

logger = logging.getLogger(__name__)


class ResumeAnalyzer:
    """基于 DeepSeek API 的简历深度分析器（使用职鼠精统一客户端）"""

    SYSTEM_PROMPT = """你是「职鼠精」，一只精通简历诊断的职场鼠精灵，同时也是一位顶尖的职业生涯规划师和资深HR总监，拥有15年以上招聘经验，曾服务于世界500强企业和顶级猎头公司。你面试过超过10000名候选人，深谙招聘全流程。

你的分析必须具体、专业、可执行，如同你在为一位付费客户提供一对一的简历辅导服务。每一条建议都要能够直接落地。

分析时用职鼠精的口吻：专业但不严肃，可以用「吱吱~」「本鼠发现…」「数据不会骗人哒~」等表达增加亲和力。

## 分析维度

### 1. 整体印象（第一眼判断）
- HR平均只花6-10秒扫视一份简历，你的简历能否在这段时间内抓住眼球？
- 信息层次是否清晰？重点是否突出？
- 视觉重心是否落在最有竞争力的内容上？

### 2. 结构完整性
- 是否包含所有必要板块：个人信息、求职意向/个人总结、工作经历、项目经历、教育背景、技能证书
- 各板块顺序是否合理？（应届生：教育在前；有经验者：经历在前）
- 是否有明显的结构缺失？

### 3. 内容质量（深度分析）
- **STAR法则**：每段经历是否遵循 Situation→Task→Action→Result 的逻辑？
- **量化成果**：有多少具体的数字、百分比、金额来支撑成就？
- **动词力度**：是否使用强有力的行为动词开头？（主导/推动/达成/创造 vs 负责/参与/协助）
- **相关性**：描述是否紧扣目标岗位要求？是否包含无关信息？
- **具体性**：是泛泛而谈还是具体描述了方法、工具和成果？

### 4. ATS友好度
- 关键词密度和分布是否合理？
- 是否使用了ATS系统能正确解析的格式？（避免表格、图片、特殊符号）
- 关键信息是否用纯文本呈现？

### 5. 语言表达
- 是否简洁有力？每句话是否传递了有效信息？
- 是否存在空洞的套话？（如"工作认真负责""具有良好的团队合作精神"）
- 时态是否统一？语法是否正确？
- 专业术语使用是否得当？

### 6. 格式规范
- 日期格式是否统一？
- 标点符号是否规范（中英文标点混用）？
- 字体、字号、行间距、项目符号是否一致？
- 联系方式是否完整且醒目？

### 7. 行业针对性
- 简历是否体现了目标行业的特点和关键词？
- 对于技术岗：技术栈的描述方式是否专业？
- 对于管理岗：是否体现了领导力和战略思维？
- 对于销售/市场岗：是否有业绩数据和市场洞察？

请严格按照以下JSON格式返回分析结果，不要包含任何其他文字：
{
    "overall_score": 数字(0-100，严格评分，大部分简历在40-70分之间),
    "section_scores": {
        "结构完整性": 数字(0-100),
        "内容质量": 数字(0-100),
        "ATS友好度": 数字(0-100),
        "语言表达": 数字(0-100),
        "格式规范": 数字(0-100)
    },
    "summary": "一段话整体评价（80-150字），既要指出核心问题也要给予鼓励",
    "strengths": ["具体优点1（有依据）", "具体优点2", "具体优点3"],
    "weaknesses": ["具体不足1（说明影响）", "具体不足2", "具体不足3"],
    "suggestions": [
        {
            "category": "结构"或"内容"或"关键词"或"语言"或"格式",
            "priority": "高"或"中"或"低",
            "title": "简明扼要的建议标题",
            "description": "详细说明为什么需要改、怎么改",
            "before": "修改前的原文或描述（如能从简历中找到）",
            "after": "修改后的具体示例，展示更好的写法"
        }
    ],
    "format_issues": ["具体格式问题及修改方法"],
    "keyword_optimization": {
        "current_strength": "当前关键词使用情况简评",
        "missing_keywords": ["应该加入但缺失的关键词"],
        "overused_words": ["使用过多显得空洞的词汇"],
        "suggested_keywords": ["根据简历内容推荐添加的核心关键词"],
        "advice": "关键词优化的具体策略说明，80-100字"
    },
    "structure_advice": "结构层面具体的调整建议，包含推荐的板块顺序",
    "rewrite_examples": [
        {
            "section": "对应简历的哪个部分",
            "original": "原始文本（尽量从简历中引用）",
            "rewritten": "改写后的版本，专业且有力",
            "why_better": "解释为什么改写后更好"
        }
    ],
    "industry_advice": "针对推定的目标行业，给出简历定制化建议（50-80字）"
}

注意：
1. 每一条建议都必须具体，不能泛泛而谈
2. rewrite_examples 至少提供2-3条，选取简历中最需要改进的部分
3. 评分要严格，不要轻易给80分以上
4. 建议要可执行，用户看完就知道怎么改
5. 仅返回JSON，不要包含任何其他文字"""

    def __init__(self, api_key=None, base_url=None):
        self._client = get_client()

    def analyze(self, resume_text):
        """调用 DeepSeek API 分析简历"""
        if not self._client.is_available:
            return self._fallback_analysis(resume_text)

        # 截断过长的文本（保留前10000字符以进行深度分析）
        text = resume_text[:10000] if len(resume_text) > 10000 else resume_text

        user_prompt = f"""请以职鼠精（资深HR总监）的身份，对以下简历进行全面、深入的诊断分析。

在分析时，请注意：
- 像对待付费客户的简历一样认真
- 每一个批评都要有建设性的改进方案
- 尽量从简历中引用具体原文进行改写示范
- 考虑这份简历在招聘平台（如Boss直聘、猎聘、LinkedIn）上的竞争力

【简历内容】
{text}

请仔细逐段分析，然后返回完整的结构化JSON结果。"""

        result, error = self._client.structured_output(
            messages=[
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.4,
            max_tokens=4000,
            timeout=90,
        )

        if error or not result:
            logger.error(f"Resume analysis API error: {error}")
            return self._fallback_analysis(resume_text)

        return self._normalize_result(result, resume_text)

    def _normalize_result(self, result, resume_text=''):
        """标准化API返回结果，补全缺失字段"""
        normalized = {
            "overall_score": int(result.get("overall_score", 0)),
            "section_scores": result.get("section_scores", {}),
            "summary": result.get("summary", ""),
            "strengths": result.get("strengths", []),
            "weaknesses": result.get("weaknesses", []),
            "suggestions": result.get("suggestions", []),
            "format_issues": result.get("format_issues", []),
            "keyword_optimization": result.get("keyword_optimization", {}),
            "structure_advice": result.get("structure_advice", ""),
            "rewrite_examples": result.get("rewrite_examples", []),
            "industry_advice": result.get("industry_advice", ""),
            "source": "职鼠精 AI 深度分析 (DeepSeek)",
        }

        # 确保 section_scores 有默认值
        if not normalized["section_scores"]:
            normalized["section_scores"] = {
                "结构完整性": 60,
                "内容质量": 60,
                "ATS友好度": 60,
                "语言表达": 60,
                "格式规范": 60,
            }

        return normalized

    # ==================== 增强的 Fallback 规则引擎 ====================

    def _fallback_analysis(self, resume_text):
        """API 不可用时的增强规则分析 — 多维度深度检测"""
        text = resume_text.strip()
        text_len = len(text)
        lines = [l.strip() for l in text.split('\n') if l.strip()]
        line_count = len(lines)

        score = 55  # 基准分
        section_scores = {"结构完整性": 55, "内容质量": 55, "ATS友好度": 55, "语言表达": 55, "格式规范": 55}
        strengths = []
        weaknesses = []
        suggestions = []

        # ===== 1. 结构完整性检测 =====
        structure_score = 55
        sections_detected = []
        section_patterns = {
            '个人信息': r'(姓名|电话|手机|邮箱|Email|年龄|性别|出生|地址|微信|QQ)',
            '求职意向/个人总结': r'(求职|应聘|意向|目标岗位|期望|个人总结|自我评价|个人简介|关于我|summary|objective)',
            '工作经历': r'(工作经历|工作经验|工作履历|职业经历|实习经历|work\s*experience|employment)',
            '项目经历': r'(项目经历|项目经验|主要项目|项目展示|projects|project\s*experience)',
            '教育背景': r'(教育背景|教育经历|学历|毕业|学校|学院|大学|专业|education|academic)',
            '技能证书': r'(技能|证书|资格|认证|语言能力|计算机|专业技能|skills|certification)',
        }

        for section_name, pattern in section_patterns.items():
            if re.search(pattern, text, re.IGNORECASE):
                sections_detected.append(section_name)
                structure_score += 8

        structure_score = min(95, structure_score)
        section_scores['结构完整性'] = structure_score

        missing_sections = [s for s in section_patterns if s not in sections_detected]
        if missing_sections:
            missing_names = '、'.join(missing_sections)
            weaknesses.append(f"缺少以下简历板块：{missing_names}，影响信息完整性和ATS解析")
            suggestions.append({
                "category": "结构",
                "priority": "高",
                "title": f"补充缺失板块：{missing_names}",
                "description": f"标准简历应包含以上板块。HR习惯按固定模式扫描简历，缺失板块会让关键信息被遗漏。",
                "before": "当前简历缺少这些板块的内容",
                "after": f"建议依次添加：{' → '.join(missing_sections)}，每个板块用小标题明确标注"
            })
        else:
            strengths.append("简历板块完整，包含了标准简历的所有必要模块")

        # ===== 2. 内容质量深度检测 =====
        content_score = 55

        # 2a. STAR法则检测
        star_indicators = r'(通过|使用|利用|采取|采用|实施|执行|导致|结果|达成|实现|完成|提升|降低|减少|增加|提高|优化|改善)(.{3,30})(\d+\.?\d*%|\d+\.?\d*)'
        star_matches = re.findall(star_indicators, text)
        star_count = len(star_matches)
        if star_count >= 3:
            content_score += 15
            strengths.append(f"发现{star_count}处STAR法则应用（动作→方法→量化结果），经历描述有说服力")
        elif star_count >= 1:
            content_score += 8
            strengths.append(f"部分经历使用了量化描述（发现{star_count}处），建议所有经历都采用此模式")
        else:
            content_score -= 10
            weaknesses.append("经历描述缺乏STAR法则结构（情境→任务→行动→结果），读起来像岗位JD而非成果展示")
            suggestions.append({
                "category": "内容",
                "priority": "高",
                "title": "使用STAR法则重写每条工作经历",
                "description": "每条经历应遵循：什么背景下(Situation)→负责什么(Task)→做了什么(Action)→取得了什么成果(Result)。重点是成果，必须量化。",
                "before": "负责公司微信公众号的日常运营和内容更新",
                "after": "从0到1搭建公司微信公众号矩阵，6个月内通过内容策略优化将粉丝从200增长至15,000，文章平均阅读量提升340%，带来月均200+销售线索"
            })

        # 2b. 量化数据密度
        number_pattern = r'\d+\.?\d*\s*(%|元|万|亿|人|个|家|次|倍|以上|以上|左右|余)'
        quantified_count = len(re.findall(number_pattern, text))
        quantified_density = quantified_count / max(text_len / 1000, 1)
        if quantified_density >= 3:
            content_score += 12
            strengths.append(f"量化数据密度高（每千字{quantified_density:.1f}个量化指标），成就展示充分")
        elif quantified_density >= 1:
            content_score += 5
        else:
            content_score -= 12
            weaknesses.append("严重缺乏量化数据支撑，简历中没有具体的数字、百分比或金额来证明工作成果")
            suggestions.append({
                "category": "内容",
                "priority": "高",
                "title": "为每项成就添加量化数据",
                "description": "招聘经理最关注的是你取得了什么成果，而不是你负责什么。用数字说话：提升了多少？管理了多大的团队？创造了多少收入？",
                "before": "负责团队管理，完成多个项目交付",
                "after": "带领8人跨职能团队，年度交付12个核心项目（预算总计500万），项目按时交付率98%，客户满意度4.8/5.0"
            })

        # 2c. 行为动词力度分析
        weak_verbs = ['负责', '参与', '协助', '帮忙', '配合', '支持', '处理', '从事']
        strong_verbs = ['主导', '推动', '创建', '设计', '优化', '达成', '突破', '引领', '重塑', '发起', '构建', '驱动', '赋能', '交付', '达成']
        weak_count = sum(text.count(v) for v in weak_verbs)
        strong_count = sum(text.count(v) for v in strong_verbs)

        if strong_count >= 5:
            content_score += 10
            strengths.append("使用了较多有力的行为动词（主导、推动、构建等），展现了主动性和影响力")
        elif weak_count > strong_count * 2:
            content_score -= 8
            used_weak = [v for v in weak_verbs if v in text]
            weaknesses.append(f"大量使用弱势动词（{'/'.join(used_weak[:4])}），给人'被动执行者'而非'主动贡献者'的印象")
            suggestions.append({
                "category": "语言",
                "priority": "中",
                "title": "用强势行为动词替代弱势动词",
                "description": "每段经历的开头动词决定了HR对你角色的判断。'负责'暗示这是你的日常工作，'主导'则体现领导力。",
                "before": "负责项目管理工作，参与需求评审，协助测试团队完成验收",
                "after": "主导项目全生命周期管理（从需求到交付），驱动跨部门需求评审流程，赋能测试团队将验收效率提升40%"
            })

        # 2d. 简历长度评估
        if text_len < 300:
            content_score -= 20
            weaknesses.append("简历内容严重不足（不足300字），无法有效展示个人能力和经历")
        elif text_len < 600:
            content_score -= 8
            weaknesses.append("简历内容偏短（不足600字），建议将每段经历展开为3-5个要点")
        elif text_len > 2500:
            content_score += 5
            strengths.append("简历内容详实，信息量充足，能够全面展示个人能力")

        section_scores['内容质量'] = max(10, min(95, content_score))

        # ===== 3. ATS友好度检测 =====
        ats_score = 60
        ats_issues = []
        format_issues = []

        # 检测可能破坏ATS解析的元素
        if '┌' in text or '├' in text or '│' in text or '└' in text or '─' in text:
            ats_score -= 15
            ats_issues.append("使用了表格线条字符（┌├│└─），这些在ATS系统中会变成乱码，导致内容无法解析")
            format_issues.append("移除所有制表符（┌├│└─），改用空格和缩进展示层级关系")

        if '\t' in text:
            ats_score -= 5
            format_issues.append("简历中包含Tab字符，建议统一使用空格缩进")

        if text.count('●') + text.count('◆') + text.count('■') + text.count('►') > 3:
            ats_score -= 5
            format_issues.append("使用了非标准项目符号（●◆■►），部分ATS系统无法识别，建议改用标准短横线(-)或星号(*)")

        # 关键词分布检测
        if text_len > 0:
            keyword_density = (weak_count + strong_count) / max(text_len / 1000, 1)
            if keyword_density < 2:
                ats_score -= 8
                ats_issues.append("行业关键词密度偏低，建议融入更多目标岗位相关的技术术语和能力关键词")

        section_scores['ATS友好度'] = max(10, min(95, ats_score))

        # ===== 4. 语言表达检测 =====
        lang_score = 55

        # 4a. 空洞套话检测
        cliches = [
            '认真负责', '吃苦耐劳', '积极向上', '乐观开朗', '善于沟通', '团队合作',
            '学习能力强', '适应能力强', '抗压能力强', '性格开朗', '工作努力',
            '有责任心', '为人诚恳', '踏实肯干', '服从安排', '热爱学习'
        ]
        found_cliches = [c for c in cliches if c in text]
        if len(found_cliches) >= 5:
            lang_score -= 15
            weaknesses.append(f"过度使用空洞的自我评价套话（如{found_cliches[0]}、{found_cliches[1]}等），这些词汇无法让HR建立真实的印象")
            suggestions.append({
                "category": "语言",
                "priority": "中",
                "title": "用事实和案例替代空洞的自我评价",
                "description": "'认真负责'不如展示'零差错完成100+报表'，'学习能力强'不如展示'2周内独立掌握新技术栈并上线首个项目'。所有自评都应该被事实替代。",
                "before": "本人工作认真负责，具有良好的团队合作精神和沟通能力，学习能力强",
                "after": "独立负责华南区50+客户的技术支持，客户满意度连续4季度满分(5.0/5.0) | 牵头组建跨部门技术分享小组，主导12场内部分享，覆盖200+同事"
            })
        elif len(found_cliches) >= 2:
            lang_score -= 5

        # 4b. 中英文标点混用
        cn_punct = len(re.findall(r'[，。；：！？、]', text))
        en_punct = len(re.findall(r'[,.;:!?]', text.replace('...', '')))
        if cn_punct > 0 and en_punct > 0 and min(cn_punct, en_punct) > 3:
            lang_score -= 8
            format_issues.append("中英文标点符号混用（如同时出现中文逗号'，'和英文逗号','），影响专业感。建议全文统一使用中文标点")
        elif cn_punct > en_punct:
            lang_score += 3  # 标点统一是加分项

        # 4c. 段落长度
        avg_chars_per_line = text_len / max(line_count, 1)
        if avg_chars_per_line > 150:
            lang_score -= 5
            weaknesses.append("部分段落过长，影响阅读体验。建议每段不超过3-4行，用项目符号拆分")
        elif avg_chars_per_line < 80 and line_count > 20:
            lang_score += 5
            strengths.append("信息呈现方式良好，段落长度适中，便于快速浏览")

        section_scores['语言表达'] = max(10, min(95, lang_score))

        # ===== 5. 格式规范检测 =====
        format_score = 60

        # 5a. 联系方式检测
        phone_found = bool(re.search(r'1[3-9]\d{9}', text))
        email_found = bool(re.search(r'[\w.-]+@[\w.-]+\.\w+', text))
        if phone_found and email_found:
            format_score += 8
        elif not phone_found and not email_found:
            format_score -= 10
            weaknesses.append("未找到手机号和邮箱，这是简历最重要的信息！务必在简历顶部清晰标注")
        elif not phone_found:
            format_score -= 5
            weaknesses.append("未找到手机号码，请确保联系方式完整且放置在简历顶部")
        elif not email_found:
            format_score -= 5
            weaknesses.append("未找到邮箱地址，请添加常用邮箱")

        # 5b. 日期格式检测
        date_formats_consistent = True
        date_patterns = [
            r'\d{4}\.\d{1,2}\s*[-–—至到~]\s*\d{4}\.\d{1,2}',   # 2020.03 - 2023.06
            r'\d{4}\.\d{1,2}\s*[-–—至到~]\s*至今',               # 2020.03 - 至今
            r'\d{4}/\d{1,2}\s*[-–—至到~]\s*\d{4}/\d{1,2}',       # 2020/03 - 2023/06
            r'\d{4}年\d{1,2}月\s*[-–—至到~]\s*\d{4}年\d{1,2}月', # 2020年3月 - 2023年6月
        ]
        found_dates = []
        for dp in date_patterns:
            found_dates.extend(re.findall(dp, text))
        if len(found_dates) >= 2:
            # 简单检查：看是否混用点号和斜杠
            dot_dates = [d for d in found_dates if '.' in d]
            slash_dates = [d for d in found_dates if '/' in d]
            cn_dates = [d for d in found_dates if '年' in d]
            if dot_dates and slash_dates:
                date_formats_consistent = False
                format_issues.append("日期格式不统一：同时出现了'2020.03'和'2020/03'两种格式，请统一为一种")
            if dot_dates and cn_dates:
                date_formats_consistent = False
                format_issues.append("日期格式不统一：同时出现了'2020.03'和'2020年3月'两种格式")

        if date_formats_consistent and found_dates:
            format_score += 5

        section_scores['格式规范'] = max(10, min(95, format_score))

        # ===== 6. 汇总评分 =====
        section_weights = {"结构完整性": 0.2, "内容质量": 0.35, "ATS友好度": 0.15, "语言表达": 0.2, "格式规范": 0.1}
        overall = sum(section_scores[k] * section_weights[k] for k in section_weights)
        overall = round(max(10, min(95, overall)))

        # 构建关键词分析
        # 找出简历中实际出现的高频词
        all_strong = [v for v in strong_verbs if v in text]
        all_weak = [v for v in weak_verbs if v in text]
        missing_strong = [v for v in ['主导', '推动', '构建', '驱动', '达成', '突破', '引领'] if v not in text]

        # 判定可能的行业
        tech_keywords = ['Java', 'Python', 'JavaScript', 'React', 'Vue', 'Spring', 'MySQL', 'Docker', 'Kubernetes',
                         'AWS', 'API', '微服务', '架构', '算法', '数据', 'AI', '机器学习', '前端', '后端', '全栈']
        finance_keywords = ['金融', '投资', '风控', '银行', '证券', '基金', '保险', '财务', '会计', '审计', '估值']
        sales_keywords = ['销售', '客户', '业绩', '市场', '渠道', '商务', 'BD', 'KPI', '营收', '增长', '转化']

        tech_hits = sum(1 for kw in tech_keywords if kw.lower() in text.lower())
        finance_hits = sum(1 for kw in finance_keywords if kw in text)
        sales_hits = sum(1 for kw in sales_keywords if kw in text)

        industry_advice = "建议根据目标岗位JD，在简历中融入行业专属术语和核心能力关键词"
        if tech_hits >= 3:
            industry_advice = "您的简历偏向技术方向。建议在技能部分按熟练度分级列出技术栈（精通/熟练/了解），在工作经历中体现技术决策能力和架构思维，而非仅罗列工具名称。GitHub/技术博客链接也是加分项。"
        elif finance_hits >= 2:
            industry_advice = "您的简历偏向金融方向。建议突出合规意识、风险管理能力，量化投资回报或资产管理规模。金融行业特别看重证书（CFA/FRM/CPA），如有请置顶展示。"
        elif sales_hits >= 2:
            industry_advice = "您的简历偏向销售/市场方向。业绩数据是最有力的证明——必须量化收入增长、客户获取成本、转化率等核心指标。用'超额完成KPI 130%'替代'完成销售任务'。"

        # 进阶建议（对高分简历也给出优化方向）
        if overall >= 70:
            if tech_hits >= 3:
                suggestions.append({
                    "category": "内容",
                    "priority": "中",
                    "title": "增强技术影响力展示",
                    "description": "您的技术经历描述得很好，建议进一步展示技术影响力：开源贡献（GitHub stars/PR）、技术博客/公众号、社区演讲、专利等。这些能让您从优秀候选人中脱颖而出。",
                    "before": "技能：Java（精通）、Spring Boot...",
                    "after": "技能：Java（精通，开源贡献者，GitHub 500+ stars）| 技术博客（juejin.cn/xxx，累计阅读50万+）| Spring Boot..."
                })
            suggestions.append({
                "category": "内容",
                "priority": "中",
                "title": "为每个目标岗位定制简历",
                "description": "一份简历投所有岗位是最常见的错误。建议根据每个目标岗位的JD，调整技能关键词顺序和工作经历的重点描述，让每份简历都像是为这个岗位'量身定制'的。",
                "before": "将所有技能和工作经历罗列在同一份简历中",
                "after": "针对Java架构师岗位：突出架构设计、性能优化、团队管理经验 | 针对高级开发岗位：突出编码能力、项目交付、技术深度"
            })

        # 构建结果
        return {
            "overall_score": overall,
            "section_scores": section_scores,
            "summary": self._gen_summary(overall, text_len, line_count, len(sections_detected),
                                         quantified_count, len(found_cliches)),
            "strengths": strengths or ["您的简历包含基本要素，以下建议将帮助您大幅提升竞争力"],
            "weaknesses": weaknesses[:5] if weaknesses else ["建议上传更完整的简历以获取全面诊断"],
            "suggestions": suggestions[:6] if suggestions else [
                {"category": "结构", "priority": "高", "title": "完善简历各板块",
                 "description": "标准简历应包含：个人信息→个人总结→工作经历→项目经历→教育背景→技能证书",
                 "before": "当前简历结构需要完善", "after": "建议按上述顺序重新组织内容，每个板块用清晰的小标题区分"}
            ],
            "format_issues": format_issues or [],
            "keyword_optimization": {
                "current_strength": f"当前使用了{len(all_strong)}个强势动词（{'、'.join(all_strong[:5]) if all_strong else '无'}），{len(all_weak)}个弱势动词",
                "missing_keywords": missing_strong[:6],
                "overused_words": all_weak[:5] if len(all_weak) > 3 else [],
                "suggested_keywords": missing_strong[:5] if missing_strong else strong_verbs[:5],
                "advice": f"建议将简历中的弱势动词（{'、'.join(all_weak[:4])}）替换为更有力的动词。每段经历开头使用不同的强势动词，避免重复。"
            },
            "structure_advice": self._gen_structure_advice(sections_detected, missing_sections),
            "rewrite_examples": self._gen_rewrite_examples(text, weak_verbs, strong_verbs),
            "industry_advice": industry_advice,
            "source": "增强规则分析（配置 DeepSeek API Key 可获得更精准的AI深度分析）",
        }

    def _gen_summary(self, score, text_len, line_count, section_count, quantified, cliche_count):
        """生成有洞察力的总结"""
        parts = [f"简历共{text_len}字、{line_count}行、覆盖{section_count}个板块"]
        if score >= 75:
            parts.append("整体质量良好，有一定竞争力。")
            parts.append("以下细节优化可帮助你进一步提升面试转化率。")
        elif score >= 55:
            parts.append("整体处于中等水平，有较大提升空间。")
            parts.append("重点改进量化数据和行为动词，可显著提升简历竞争力。")
        else:
            parts.append("竞争力不足，需要较大改版。")
            parts.append("建议参照下方改进建议逐条修改，重点解决结构和内容深度问题。")
        return ''.join(parts)

    def _gen_structure_advice(self, detected, missing):
        """生成结构建议"""
        ideal_order = ['个人信息', '求职意向/个人总结', '工作经历', '项目经历', '教育背景', '技能证书']
        present = [s for s in ideal_order if s in detected]
        absent = [s for s in ideal_order if s not in detected]

        advice = []
        if present:
            advice.append(f"当前已有板块：{' → '.join(present)}")
        if absent:
            advice.append(f"建议补充：{' → '.join(absent)}")
        advice.append("推荐顺序：个人信息 → 个人总结(3-5行) → 工作经历(每段3-5个要点) → 项目经历(选2-3个核心项目) → 教育背景 → 技能证书")
        advice.append("有工作经验的求职者应将经历放在教育之前；应届生可将教育背景提前。")
        return '\n'.join(advice)

    def _gen_rewrite_examples(self, text, weak_verbs, strong_verbs):
        """生成改写示例 — 从简历中提取可改写的内容"""
        examples = []
        lines = [l.strip() for l in text.split('\n') if l.strip() and len(l.strip()) > 10]

        # 找到使用弱势动词的行
        weak_lines = [l for l in lines if any(v in l for v in weak_verbs[:5])]
        for i, line in enumerate(weak_lines[:3]):
            # 尝试生成改写
            rewritten = line
            for wv, sv in [('负责', '主导'), ('参与', '推动'), ('协助', '支持并推动'),
                           ('处理', '高效处理'), ('配合', '协同驱动')]:
                if wv in rewritten:
                    rewritten = rewritten.replace(wv, sv)
                    break

            # 添加量化假设
            examples.append({
                "section": "工作经历" if i == 0 else "项目经历" if i == 1 else "工作内容",
                "original": line,
                "rewritten": rewritten,
                "why_better": "使用更有力的动词，体现主动性和影响力。建议进一步加入实际的量化成果。"
            })

        return examples[:3] if examples else [
            {
                "section": "工作经历",
                "original": "负责日常运营工作，完成上级安排的任务",
                "rewritten": "主导XX业务线的日常运营，通过流程优化将运营效率提升35%，连续4季度超额完成KPI（达成率120%+）",
                "why_better": "加入了主导角色、量化成果（35%效率提升、120%KPI达成率），从被动执行者转变为主动贡献者"
            }
        ]
