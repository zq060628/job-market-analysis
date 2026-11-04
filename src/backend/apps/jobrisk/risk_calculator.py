"""
核心算法引擎 — 岗位AI替代风险评分

实现设计文档第十二节的评分公式：
- 任务替代风险 = 重复性×0.20 + 规则明确性×0.15 + 数字化×0.15 + 文本/数据处理×0.20 + AI成熟度×0.20 - 人际沟通×0.05 - 线下依赖×0.05
- 岗位风险 = Σ(任务风险 × 任务权重) + 市场趋势调整
"""
import copy
import re
import logging

logger = logging.getLogger(__name__)


# ==================== 风险等级映射 ====================

def get_risk_level(score):
    """分数 → 风险等级"""
    if score <= 20:
        return '极低风险'
    elif score <= 40:
        return '低风险'
    elif score <= 60:
        return '中风险'
    elif score <= 80:
        return '较高风险'
    else:
        return '高风险'


def get_risk_level_color(level):
    """风险等级 → 颜色"""
    color_map = {
        '极低风险': '#22C55E',
        '低风险': '#60A5FA',
        '中风险': '#F59E0B',
        '较高风险': '#F97316',
        '高风险': '#DC2626',
    }
    return color_map.get(level, '#94A3B8')


# ==================== 任务拆解 ====================

# 可识别的职责动词及对应任务类型（中英文）
DUTY_VERBS = {
    # 中文
    '负责': '综合管理',
    '完成': '执行操作',
    '整理': '数据整理',
    '撰写': '文本生成',
    '起草': '文本生成',
    '编辑': '文本处理',
    '审核': '规则判断',
    '审批': '规则判断',
    '跟进': '流程协调',
    '跟踪': '流程协调',
    '维护': '系统维护',
    '分析': '数据分析',
    '统计': '数据统计',
    '录入': '数据录入',
    '输入': '数据录入',
    '回复': '沟通问答',
    '解答': '沟通问答',
    '沟通': '人际协作',
    '协调': '流程协调',
    '处理': '规则流程',
    '输出': '文本与数据总结',
    '汇报': '文本与数据总结',
    '总结': '文本与数据总结',
    '管理': '综合管理',
    '策划': '创意策划',
    '设计': '创意策划',
    '开发': '技术开发',
    '测试': '技术验证',
    '部署': '技术运维',
    '监控': '技术运维',
    '采购': '物资管理',
    '接待': '客户服务',
    '服务': '客户服务',
    '销售': '商务拓展',
    '谈判': '商务拓展',
    '培训': '知识传递',
    '指导': '知识传递',
    # 英文
    'responsible': '综合管理',
    'manage': '综合管理',
    'organize': '数据整理',
    'file': '数据整理',
    'draft': '文本生成',
    'write': '文本生成',
    'edit': '文本处理',
    'review': '规则判断',
    'approve': '规则判断',
    'follow up': '流程协调',
    'track': '流程协调',
    'maintain': '系统维护',
    'analyze': '数据分析',
    'analysis': '数据分析',
    'report': '文本与数据总结',
    'summarize': '文本与数据总结',
    'enter': '数据录入',
    'input': '数据录入',
    'reply': '沟通问答',
    'respond': '沟通问答',
    'communicate': '人际协作',
    'coordinate': '流程协调',
    'process': '规则流程',
    'handle': '规则流程',
    'design': '创意策划',
    'develop': '技术开发',
    'test': '技术验证',
    'deploy': '技术运维',
    'monitor': '技术运维',
    'purchase': '物资管理',
    'procure': '物资管理',
    'serve': '客户服务',
    'sell': '商务拓展',
    'negotiate': '商务拓展',
    'train': '知识传递',
    'mentor': '知识传递',
    'teach': '知识传递',
}

# 任务类型 → 默认维度评分
TASK_TYPE_DEFAULTS = {
    '数据录入': {'repetitive': 85, 'rule_based': 90, 'digital': 90, 'text_data_processing': 95, 'ai_maturity': 90, 'human_interaction': 10, 'offline_dependency': 5},
    '数据整理': {'repetitive': 75, 'rule_based': 70, 'digital': 85, 'text_data_processing': 85, 'ai_maturity': 80, 'human_interaction': 10, 'offline_dependency': 5},
    '数据统计': {'repetitive': 60, 'rule_based': 75, 'digital': 80, 'text_data_processing': 80, 'ai_maturity': 75, 'human_interaction': 15, 'offline_dependency': 5},
    '数据分析': {'repetitive': 30, 'rule_based': 40, 'digital': 70, 'text_data_processing': 60, 'ai_maturity': 60, 'human_interaction': 40, 'offline_dependency': 5},
    '文本生成': {'repetitive': 40, 'rule_based': 50, 'digital': 85, 'text_data_processing': 90, 'ai_maturity': 85, 'human_interaction': 20, 'offline_dependency': 5},
    '文本处理': {'repetitive': 50, 'rule_based': 60, 'digital': 80, 'text_data_processing': 85, 'ai_maturity': 80, 'human_interaction': 20, 'offline_dependency': 5},
    '文本与数据总结': {'repetitive': 50, 'rule_based': 55, 'digital': 80, 'text_data_processing': 80, 'ai_maturity': 80, 'human_interaction': 20, 'offline_dependency': 5},
    '沟通问答': {'repetitive': 70, 'rule_based': 60, 'digital': 60, 'text_data_processing': 50, 'ai_maturity': 75, 'human_interaction': 60, 'offline_dependency': 5},
    '人际协作': {'repetitive': 30, 'rule_based': 20, 'digital': 40, 'text_data_processing': 20, 'ai_maturity': 25, 'human_interaction': 90, 'offline_dependency': 10},
    '客户服务': {'repetitive': 55, 'rule_based': 50, 'digital': 55, 'text_data_processing': 40, 'ai_maturity': 60, 'human_interaction': 75, 'offline_dependency': 10},
    '商务拓展': {'repetitive': 25, 'rule_based': 20, 'digital': 40, 'text_data_processing': 25, 'ai_maturity': 25, 'human_interaction': 90, 'offline_dependency': 15},
    '规则流程': {'repetitive': 70, 'rule_based': 85, 'digital': 65, 'text_data_processing': 60, 'ai_maturity': 70, 'human_interaction': 25, 'offline_dependency': 10},
    '规则判断': {'repetitive': 60, 'rule_based': 85, 'digital': 60, 'text_data_processing': 60, 'ai_maturity': 65, 'human_interaction': 30, 'offline_dependency': 5},
    '流程协调': {'repetitive': 45, 'rule_based': 60, 'digital': 55, 'text_data_processing': 40, 'ai_maturity': 50, 'human_interaction': 60, 'offline_dependency': 15},
    '系统维护': {'repetitive': 55, 'rule_based': 65, 'digital': 80, 'text_data_processing': 50, 'ai_maturity': 60, 'human_interaction': 20, 'offline_dependency': 15},
    '技术开发': {'repetitive': 20, 'rule_based': 30, 'digital': 90, 'text_data_processing': 50, 'ai_maturity': 55, 'human_interaction': 30, 'offline_dependency': 5},
    '技术运维': {'repetitive': 55, 'rule_based': 70, 'digital': 85, 'text_data_processing': 45, 'ai_maturity': 60, 'human_interaction': 20, 'offline_dependency': 20},
    '技术验证': {'repetitive': 55, 'rule_based': 65, 'digital': 75, 'text_data_processing': 50, 'ai_maturity': 50, 'human_interaction': 25, 'offline_dependency': 10},
    '创意策划': {'repetitive': 15, 'rule_based': 10, 'digital': 45, 'text_data_processing': 30, 'ai_maturity': 35, 'human_interaction': 60, 'offline_dependency': 10},
    '知识传递': {'repetitive': 35, 'rule_based': 40, 'digital': 50, 'text_data_processing': 45, 'ai_maturity': 45, 'human_interaction': 80, 'offline_dependency': 15},
    '执行操作': {'repetitive': 65, 'rule_based': 55, 'digital': 45, 'text_data_processing': 35, 'ai_maturity': 40, 'human_interaction': 25, 'offline_dependency': 40},
    '物资管理': {'repetitive': 60, 'rule_based': 65, 'digital': 55, 'text_data_processing': 50, 'ai_maturity': 45, 'human_interaction': 30, 'offline_dependency': 50},
    '综合管理': {'repetitive': 35, 'rule_based': 40, 'digital': 50, 'text_data_processing': 35, 'ai_maturity': 35, 'human_interaction': 65, 'offline_dependency': 15},
}


def decompose_jd_to_tasks(jd_text):
    """
    规则 + 关键词方式拆解JD文本为具体任务
    返回: [{task_name, task_type, weight, dimensions}]
    """
    if not jd_text or not jd_text.strip():
        return []

    # 分句
    sentences = _split_sentences(jd_text)
    tasks = []
    seen_types = set()

    for sent in sentences:
        task_info = _extract_task_from_sentence(sent)
        if task_info is None:
            continue

        task_name, task_type = task_info

        # 去重：同类型任务只保留最长的一条
        if task_type in seen_types:
            for existing in tasks:
                if existing['task_type'] == task_type and len(task_name) > len(existing['task_name']):
                    existing['task_name'] = task_name
            continue
        seen_types.add(task_type)

        # 获取该任务类型的默认维度评分
        dimensions = dict(TASK_TYPE_DEFAULTS.get(task_type, {
            'repetitive': 50, 'rule_based': 50, 'digital': 50,
            'text_data_processing': 50, 'ai_maturity': 50,
            'human_interaction': 50, 'offline_dependency': 50,
        }))

        tasks.append({
            'task_name': task_name,
            'task_type': task_type,
            'weight': 0,  # 稍后统一计算
            'dimensions': dimensions,
        })

    if not tasks:
        return _generate_default_tasks(jd_text)

    # 计算任务权重（均匀分布 + 微调）
    n = len(tasks)
    for i, task in enumerate(tasks):
        task['weight'] = round(1.0 / n, 3)

    # 归一化权重确保和为1
    total_weight = sum(t['weight'] for t in tasks)
    if total_weight > 0:
        for t in tasks:
            t['weight'] = round(t['weight'] / total_weight, 3)

    return tasks


def _split_sentences(text):
    """分句（中英文标点）"""
    sentences = re.split(r'[。！？；\n.!?;]', text)
    return [s.strip() for s in sentences if len(s.strip()) > 3]


def _extract_task_from_sentence(sentence):
    """从单句中提取任务名和类型（中英文动词匹配，不区分大小写）"""
    sentence_lower = sentence.lower()
    for verb, task_type in DUTY_VERBS.items():
        if verb in sentence_lower or verb in sentence:
            # 截取动词前后部分作为任务名
            idx_lower = sentence_lower.find(verb)
            idx = sentence.find(verb)
            if idx_lower != -1:
                idx = idx_lower
            if idx == -1:
                idx = 0
            start = max(0, idx - 2)
            end = min(len(sentence), idx + len(verb) + 10)
            task_name = sentence[start:end].strip()
            if len(task_name) > 25:
                task_name = task_name[:25] + '…'
            return task_name, task_type
    return None


def _generate_default_tasks(jd_text):
    """无法拆解时，根据文本内容生成默认任务（中英文关键词）"""
    tasks = []
    if any(kw in jd_text for kw in ['整理', '录入', '数据', '报表', '统计', '文档', '文件',
                                       'data', 'entry', 'record', 'filing', 'report', 'spreadsheet']):
        tasks.append({
            'task_name': '数据整理与录入',
            'task_type': '数据整理',
            'weight': 0,
            'dimensions': dict(TASK_TYPE_DEFAULTS['数据整理']),
        })
    if any(kw in jd_text for kw in ['撰写', '写作', '文档', '报告', '文案', '纪要', '总结',
                                       'write', 'writing', 'document', 'draft', 'summary', 'copywriting']):
        tasks.append({
            'task_name': '文档撰写与总结',
            'task_type': '文本生成',
            'weight': 0,
            'dimensions': dict(TASK_TYPE_DEFAULTS['文本生成']),
        })
    if any(kw in jd_text for kw in ['沟通', '协调', '对接', '会议', '客户', '回复',
                                       'communicate', 'coordinate', 'meeting', 'client', 'customer', 'reply', 'liaise']):
        tasks.append({
            'task_name': '沟通协调',
            'task_type': '人际协作',
            'weight': 0,
            'dimensions': dict(TASK_TYPE_DEFAULTS['人际协作']),
        })
    if any(kw in jd_text for kw in ['跟进', '处理', '流程', '审核', '审批',
                                       'process', 'review', 'approve', 'follow up', 'workflow', 'audit']):
        tasks.append({
            'task_name': '流程跟进与处理',
            'task_type': '流程协调',
            'weight': 0,
            'dimensions': dict(TASK_TYPE_DEFAULTS['流程协调']),
        })
    if any(kw in jd_text for kw in ['分析', '评估', '策划', '规划',
                                       'analyze', 'analysis', 'evaluate', 'plan', 'strategy', 'research']):
        tasks.append({
            'task_name': '分析与评估',
            'task_type': '数据分析',
            'weight': 0,
            'dimensions': dict(TASK_TYPE_DEFAULTS['数据分析']),
        })

    if not tasks:
        tasks.append({
            'task_name': '综合业务处理',
            'task_type': '综合管理',
            'weight': 0,
            'dimensions': dict(TASK_TYPE_DEFAULTS['综合管理']),
        })

    n = len(tasks)
    for t in tasks:
        t['weight'] = round(1.0 / n, 3)

    return tasks


# ==================== 任务风险评分 ====================

def calculate_task_risk(dimensions):
    """
    单任务替代风险评分
    公式：重复性×0.20 + 规则明确性×0.15 + 数字化×0.15 + 文本/数据处理×0.20 + AI成熟度×0.20 - 人际沟通×0.05 - 线下依赖×0.05
    返回: 0-100 的分数
    """
    risk = (
        dimensions.get('repetitive', 50) * 0.20 +
        dimensions.get('rule_based', 50) * 0.15 +
        dimensions.get('digital', 50) * 0.15 +
        dimensions.get('text_data_processing', 50) * 0.20 +
        dimensions.get('ai_maturity', 50) * 0.20 -
        dimensions.get('human_interaction', 50) * 0.05 -
        dimensions.get('offline_dependency', 50) * 0.05
    )
    return max(0, min(100, round(risk, 1)))


# ==================== 岗位综合风险评分 ====================

def calculate_job_risk(tasks, market_trend_score=None):
    """
    岗位综合风险评分
    公式：Σ(任务风险×权重) + 市场趋势调整
    返回: {risk_score, risk_level, dimension_scores, automation_ratio, augmentation_ratio, human_only_ratio}
    """
    if not tasks:
        return {
            'risk_score': 50,
            'risk_level': '中风险',
            'dimension_scores': {},
            'automation_ratio': 0,
            'augmentation_ratio': 0,
            'human_only_ratio': 100,
        }

    # 逐任务评分
    total_score = 0
    auto_count = 0
    aug_count = 0
    human_count = 0

    # 汇总各维度
    agg_dimensions = {
        'repetitive': 0, 'rule_based': 0, 'digital': 0,
        'text_data_processing': 0, 'ai_maturity': 0,
        'human_interaction': 0, 'offline_dependency': 0,
    }

    for task in tasks:
        task_weight = task.get('weight', 0.1)
        dims = task.get('dimensions', {})
        task_risk = calculate_task_risk(dims)
        total_score += task_risk * task_weight

        # 分类：AI替代(>65)、AI增强(40-65)、人类保留(<40)
        if task_risk >= 65:
            auto_count += task_weight
        elif task_risk >= 40:
            aug_count += task_weight
        else:
            human_count += task_weight

        # 加权汇总维度
        for key in agg_dimensions:
            agg_dimensions[key] += dims.get(key, 50) * task_weight

    risk_score = round(total_score, 1)

    # 市场趋势修正
    if market_trend_score is not None:
        # 市场趋势权重15% 融入综合分
        risk_score = round(risk_score * 0.85 + market_trend_score * 0.15, 1)

    risk_score = max(0, min(100, risk_score))
    risk_level = get_risk_level(risk_score)

    # 归一化比例（修正浮点舍入误差，确保总和100%）
    total_ratio = auto_count + aug_count + human_count
    if total_ratio > 0:
        auto_pct = round(auto_count / total_ratio * 100, 1)
        aug_pct = round(aug_count / total_ratio * 100, 1)
        human_pct = round(human_count / total_ratio * 100, 1)
        diff = round(100.0 - auto_pct - aug_pct - human_pct, 1)
        if diff != 0:
            parts = [auto_pct, aug_pct, human_pct]
            idx = parts.index(max(parts))
            parts[idx] = round(parts[idx] + diff, 1)
            auto_pct, aug_pct, human_pct = parts
        auto_count = auto_pct
        aug_count = aug_pct
        human_count = human_pct

    return {
        'risk_score': risk_score,
        'risk_level': risk_level,
        'dimension_scores': {
            k: round(v, 1) for k, v in agg_dimensions.items()
        },
        'automation_ratio': auto_count,
        'augmentation_ratio': aug_count,
        'human_only_ratio': human_count,
    }


# ==================== 市场趋势计算 ====================

def calculate_market_trend(job_name, industry=''):
    """
    从 Employment 表 + 行业趋势偏差综合计算市场需求趋势
    返回: trend_score (0-100, 越高风险越大), trend_label
    """
    trend_score = 50
    trend_label = '风险稳定'

    # 1. 尝试从数据库获取真实数据
    try:
        from apps.jobs.models import Employment
        from django.db.models import Q
        from datetime import date, timedelta

        total = Employment.objects.filter(
            Q(name__icontains=job_name) | Q(type__icontains=job_name)
        ).count()

        if total > 0:
            six_months_ago = date.today() - timedelta(days=180)
            recent = Employment.objects.filter(
                Q(name__icontains=job_name) | Q(type__icontains=job_name),
                post_time__gte=six_months_ago,
            ).count()

            recent_ratio = recent / total if recent > 0 else 0.5
            if recent_ratio > 0.6:
                trend_score = 30
                trend_label = '风险下降'
            elif recent_ratio > 0.4:
                trend_score = 50
                trend_label = '风险稳定'
            else:
                trend_score = 75
                trend_label = '风险上升'

            # 即使有DB数据，也叠加行业偏差（小幅调整）
            if industry and industry in INDUSTRY_TREND_BIAS:
                bias = INDUSTRY_TREND_BIAS[industry]['bias']
                trend_score = max(10, min(90, trend_score + bias * 0.5))
            return trend_score, trend_label

    except Exception as e:
        logger.warning(f"Market trend DB query failed for '{job_name}': {e}")

    # 2. 无DB数据：基于行业偏差 + 岗位类别模拟
    # 行业偏差
    if industry and industry in INDUSTRY_TREND_BIAS:
        info = INDUSTRY_TREND_BIAS[industry]
        trend_score = 50 + info['bias']
        trend_label = info['trend']
    else:
        # 根据岗位类别推测
        cat = _guess_job_category(job_name)
        cat_trends = {
            '技术': (-5, '风险下降'), '医疗': (-8, '风险下降'),
            '教育': (-5, '风险稳定'), '销售': (-3, '风险稳定'),
            '管理': (-5, '风险稳定'), '法律': (-5, '风险稳定'),
            '咨询': (-3, '风险稳定'),
            '客服': (+8, '风险上升'), '行政': (+5, '风险上升'),
            '财务': (+8, '风险上升'), '物流': (+5, '风险上升'),
            '制造': (+3, '风险上升'),
        }
        bias, label = cat_trends.get(cat, (0, '风险稳定'))
        trend_score = 50 + bias
        trend_label = label

    # 加入基于job_name的小幅抖动，确保同岗位结果一致
    seed = sum(ord(c) for c in job_name)
    jitter = (seed % 11) - 5  # -5 ~ +5
    trend_score = max(10, min(90, trend_score + jitter))

    return trend_score, trend_label


# ==================== 风险解释生成 ====================

def generate_explanation(risk_score, risk_level, tasks, dimension_scores):
    """生成风险解释文案"""
    if not tasks:
        return '暂无足够数据生成风险分析。'

    # 找出高风险和低风险任务
    high_risk_tasks = []
    low_risk_tasks = []
    for task in tasks:
        tr = task.get('risk_score', calculate_task_risk(task.get('dimensions', {})))
        if tr >= 65:
            high_risk_tasks.append(task['task_name'])
        elif tr < 40:
            low_risk_tasks.append(task['task_name'])

    # 找出最高和最低维度
    if dimension_scores:
        sorted_dims = sorted(dimension_scores.items(), key=lambda x: x[1], reverse=True)
        highest_dim = sorted_dims[0] if sorted_dims else ('', 50)
        lowest_dim = sorted_dims[-1] if sorted_dims else ('', 50)
    else:
        highest_dim = ('', 50)
        lowest_dim = ('', 50)

    dim_labels = {
        'repetitive': '重复性任务',
        'rule_based': '规则化流程',
        'digital': '数字化程度',
        'text_data_processing': '文本/数据处理',
        'ai_maturity': 'AI技术成熟度',
        'human_interaction': '人际交互依赖',
        'offline_dependency': '线下操作依赖',
    }

    parts = [f'该岗位被评估为**{risk_level}**（{risk_score}分）。']

    if risk_score >= 60:
        if high_risk_tasks:
            parts.append(f'主要风险来源于：{"、".join(high_risk_tasks[:4])}等任务。')
        if highest_dim[1] >= 70:
            parts.append(
                f'其中「{dim_labels.get(highest_dim[0], highest_dim[0])}」维度得分较高（{highest_dim[1]}分），'
                f'表明当前AI/自动化技术已具备较强的替代能力。'
            )
    else:
        if low_risk_tasks:
            parts.append(f'其中{"、".join(low_risk_tasks[:4])}等任务需要较强的人类能力。')
        if lowest_dim[1] <= 30:
            parts.append(
                f'「{dim_labels.get(lowest_dim[0], lowest_dim[0])}」维度得分较低（{lowest_dim[1]}分），'
                f'表明该岗位在人际沟通或线下操作方面具有人类优势。'
            )

    if risk_score >= 60:
        parts.append(
            '建议关注AI工具对该岗位的影响，积极学习数字化技能，逐步向人机协作型角色转型。'
        )
    else:
        parts.append(
            '该岗位整体替代风险可控，但仍需关注AI工具的辅助增强作用，保持技能更新。'
        )

    return '\n\n'.join(parts)


# ==================== 转型建议推荐 ====================

# 岗位 → 推荐转型方向（规则库）
TRANSITION_RULES = {
    '行政专员': [
        {'target_job': 'HR专员', 'similarity': 75, 'missing_skills': ['招聘流程', '员工关系', '劳动法'], 'learning_path': '学习人力资源管理基础→考取人力资源管理师→积累招聘实务经验'},
        {'target_job': '运营专员', 'similarity': 70, 'missing_skills': ['活动策划', '数据分析', '用户运营'], 'learning_path': '学习基础数据分析工具(Excel/SQL)→了解用户运营框架→参与活动策划执行'},
        {'target_job': '项目助理', 'similarity': 65, 'missing_skills': ['项目管理', '流程管理', '沟通协调'], 'learning_path': '学习PMP基础知识→掌握项目管理工具(Jira/Trello)→积累跨部门协调经验'},
    ],
    '客服专员': [
        {'target_job': '客户成功经理', 'similarity': 72, 'missing_skills': ['客户关系管理', '数据分析', '产品知识'], 'learning_path': '深入学习CRM系统→学习客户成功方法论→积累行业产品知识'},
        {'target_job': '用户运营', 'similarity': 68, 'missing_skills': ['用户分层', '活动策划', '数据分析'], 'learning_path': '学习用户运营理论→掌握数据分析工具→从客服转运营助理岗'},
        {'target_job': '售后管理', 'similarity': 70, 'missing_skills': ['团队管理', '流程优化', '质量管理'], 'learning_path': '承担团队小组长角色→学习服务流程优化→向售后主管晋升'},
    ],
    '数据录入员': [
        {'target_job': '数据分析师', 'similarity': 55, 'missing_skills': ['统计学', 'SQL', 'BI工具', 'Python'], 'learning_path': '学习SQL和Excel高级功能→掌握BI工具(Tableau/帆软)→学习Python数据分析→积累业务分析经验'},
        {'target_job': '数据库管理员', 'similarity': 50, 'missing_skills': ['数据库原理', 'SQL优化', '运维'], 'learning_path': '学习数据库基础知识→掌握MySQL/PostgreSQL→了解备份恢复和安全策略'},
    ],
    '会计': [
        {'target_job': '财务分析师', 'similarity': 72, 'missing_skills': ['财务建模', '数据分析', 'BI工具'], 'learning_path': '提升Excel建模能力→学习BI工具→考取CFA/CMA→积累行业财务分析经验'},
        {'target_job': '财务BP', 'similarity': 68, 'missing_skills': ['业务理解', '沟通汇报', '预算管理'], 'learning_path': '深入了解业务逻辑→参与业务部门预算编制→提升跨部门沟通和展示能力'},
    ],
    '初级程序员': [
        {'target_job': 'AI应用开发工程师', 'similarity': 65, 'missing_skills': ['大模型API使用', 'Prompt Engineering', 'AI产品思维'], 'learning_path': '学习大模型API调用→掌握LangChain/LlamaIndex框架→了解AI产品设计范式'},
        {'target_job': '技术产品经理', 'similarity': 55, 'missing_skills': ['产品设计', '需求分析', '项目管理'], 'learning_path': '学习产品方法论→参与需求评审→积累跨部门协调经验→逐步转向产品角色'},
    ],
}

# 通用转型建议
DEFAULT_TRANSITIONS = [
    {'target_job': '数字化运营岗', 'similarity': 50, 'missing_skills': ['数据分析', '数字工具使用', '流程自动化'], 'learning_path': '学习基础数据分析工具→了解RPA和自动化工具→提升数字化办公能力'},
    {'target_job': 'AI工具应用岗', 'similarity': 45, 'missing_skills': ['AI工具使用', 'Prompt Engineering', '自动化思维'], 'learning_path': '熟练使用主流AI工具→学习Prompt设计→培养AI辅助工作流的思维'},
]


def recommend_transitions(job_name, tasks=None, top_k=4):
    """
    基于岗位名匹配转型建议
    返回: [{target_job, similarity_score, missing_skills, learning_path}]
    """
    # 模糊匹配岗位
    best_match = None
    for key in TRANSITION_RULES:
        if key in job_name or job_name in key:
            best_match = key
            break

    suggestions = []
    if best_match:
        suggestions = list(TRANSITION_RULES[best_match])
    else:
        suggestions = list(DEFAULT_TRANSITIONS)

    # 根据任务分析调整建议
    if tasks:
        has_high_ai = any(
            t.get('risk_score', calculate_task_risk(t.get('dimensions', {}))) >= 65
            for t in tasks
        )
        if has_high_ai:
            # 加入AI方向建议
            suggestions.insert(0, {
                'target_job': 'AI增强型' + job_name,
                'similarity': 85,
                'missing_skills': ['AI工具使用', 'Prompt Engineering', '自动化流程设计'],
                'learning_path': '学习主流AI工具→应用AI提升工作效率→成为AI增强型专业人才→主导团队AI应用推广',
            })

    # 去重并按相似度排序
    seen = set()
    result = []
    for s in suggestions:
        if s['target_job'] not in seen:
            seen.add(s['target_job'])
            result.append({
                'target_job': s['target_job'],
                'similarity_score': s['similarity'],
                'missing_skills': s['missing_skills'],
                'learning_path': s['learning_path'],
            })

    return result[:top_k]


# ==================== 岗位名标准化 ====================

# 岗位别名映射
JOB_ALIAS_MAP = {
    '行政': '行政专员',
    '文员': '行政专员',
    '行政助理': '行政专员',
    '行政专员': '行政专员',
    '客服': '客服专员',
    '在线客服': '客服专员',
    '客户服务': '客服专员',
    '电商客服': '客服专员',
    '售前客服': '客服专员',
    '售后客服': '客服专员',
    '数据录入': '数据录入员',
    '数据录入员': '数据录入员',
    '信息录入': '数据录入员',
    '会计': '会计',
    '财务会计': '会计',
    '出纳': '会计',
    '开发': '初级程序员',
    '程序员': '初级程序员',
    '软件工程师': '初级程序员',
    'Python': '初级程序员',
    'Java': '初级程序员',
    '前端': '初级程序员',
    '数据分析': '数据分析师',
    '数据分析师': '数据分析师',
    'BI分析师': '数据分析师',
    'HR': 'HR专员',
    '人力资源': 'HR专员',
    '人事': 'HR专员',
    '运营': '运营专员',
    '新媒体运营': '运营专员',
    '内容运营': '运营专员',
    # 英文别名
    'admin': '行政专员',
    'administrative assistant': '行政专员',
    'office clerk': '行政专员',
    'customer service': '客服专员',
    'call center': '客服专员',
    'support agent': '客服专员',
    'data entry': '数据录入员',
    'data entry clerk': '数据录入员',
    'accountant': '会计',
    'accounting': '会计',
    'bookkeeper': '会计',
    'programmer': '初级程序员',
    'software engineer': '初级程序员',
    'software developer': '初级程序员',
    'developer': '初级程序员',
    'frontend': '初级程序员',
    'backend': '初级程序员',
    'coder': '初级程序员',
    'data analyst': '数据分析师',
    'bi analyst': '数据分析师',
    'hr': 'HR专员',
    'human resources': 'HR专员',
    'operations': '运营专员',
    'sales representative': '销售代表',
    'sales': '销售代表',
    'ui designer': 'UI设计师',
    'ux designer': 'UI设计师',
    'designer': 'UI设计师',
    'product manager': '产品经理',
    'marketing': '市场营销',
    'translator': '翻译',
    'interpreter': '翻译',
    'teacher': '教师',
    'nurse': '护士',
    'registered nurse': '护士',
    'lawyer': '律师',
    'attorney': '律师',
    'driver': '司机',
    'chef': '厨师',
    'cook': '厨师',
    'courier': '快递员',
    'delivery driver': '快递员',
    'construction worker': '建筑工人',
    'builder': '建筑工人',
}


def match_standard_job(job_name):
    """岗位名标准化匹配（不区分大小写）"""
    if not job_name:
        return job_name

    job_lower = job_name.lower()

    # 精确匹配（原文 + 小写）
    if job_name in JOB_ALIAS_MAP:
        return JOB_ALIAS_MAP[job_name]
    if job_lower in JOB_ALIAS_MAP:
        return JOB_ALIAS_MAP[job_lower]

    # 模糊匹配（不区分大小写）
    for alias, standard in JOB_ALIAS_MAP.items():
        if alias in job_lower or job_lower in alias:
            return standard

    return job_name


# ==================== 岗位任务画像库 ====================
# 每个标准岗位 → 典型任务列表（含差异化维度评分）
# 格式: [{task_name, task_type, weight, dimensions: {7维度}}]

JOB_TASK_PROFILES = {
    '行政专员': [
        {'task_name': '文件整理与归档', 'task_type': '数据整理', 'weight': 0.25,
         'dimensions': {'repetitive': 85, 'rule_based': 90, 'digital': 70, 'text_data_processing': 80, 'ai_maturity': 85, 'human_interaction': 10, 'offline_dependency': 15}},
        {'task_name': '会议安排与纪要', 'task_type': '文本生成', 'weight': 0.20,
         'dimensions': {'repetitive': 65, 'rule_based': 70, 'digital': 80, 'text_data_processing': 85, 'ai_maturity': 80, 'human_interaction': 30, 'offline_dependency': 10}},
        {'task_name': '行政报表统计', 'task_type': '数据统计', 'weight': 0.20,
         'dimensions': {'repetitive': 75, 'rule_based': 80, 'digital': 85, 'text_data_processing': 85, 'ai_maturity': 80, 'human_interaction': 15, 'offline_dependency': 5}},
        {'task_name': '跨部门沟通协调', 'task_type': '人际协作', 'weight': 0.20,
         'dimensions': {'repetitive': 30, 'rule_based': 20, 'digital': 35, 'text_data_processing': 20, 'ai_maturity': 20, 'human_interaction': 90, 'offline_dependency': 15}},
        {'task_name': '办公用品采购管理', 'task_type': '物资管理', 'weight': 0.15,
         'dimensions': {'repetitive': 55, 'rule_based': 60, 'digital': 45, 'text_data_processing': 40, 'ai_maturity': 40, 'human_interaction': 40, 'offline_dependency': 55}},
    ],
    '客服专员': [
        {'task_name': '常见问题回复', 'task_type': '沟通问答', 'weight': 0.30,
         'dimensions': {'repetitive': 90, 'rule_based': 85, 'digital': 75, 'text_data_processing': 60, 'ai_maturity': 88, 'human_interaction': 45, 'offline_dependency': 5}},
        {'task_name': '订单查询与处理', 'task_type': '规则流程', 'weight': 0.20,
         'dimensions': {'repetitive': 85, 'rule_based': 90, 'digital': 80, 'text_data_processing': 70, 'ai_maturity': 85, 'human_interaction': 25, 'offline_dependency': 5}},
        {'task_name': '客户信息登记', 'task_type': '数据录入', 'weight': 0.15,
         'dimensions': {'repetitive': 90, 'rule_based': 95, 'digital': 85, 'text_data_processing': 90, 'ai_maturity': 90, 'human_interaction': 10, 'offline_dependency': 5}},
        {'task_name': '复杂投诉处理', 'task_type': '客户服务', 'weight': 0.20,
         'dimensions': {'repetitive': 35, 'rule_based': 25, 'digital': 40, 'text_data_processing': 30, 'ai_maturity': 35, 'human_interaction': 90, 'offline_dependency': 10}},
        {'task_name': '客服日报输出', 'task_type': '文本与数据总结', 'weight': 0.15,
         'dimensions': {'repetitive': 70, 'rule_based': 75, 'digital': 80, 'text_data_processing': 85, 'ai_maturity': 82, 'human_interaction': 15, 'offline_dependency': 5}},
    ],
    '数据录入员': [
        {'task_name': '数据采集与录入', 'task_type': '数据录入', 'weight': 0.35,
         'dimensions': {'repetitive': 95, 'rule_based': 95, 'digital': 95, 'text_data_processing': 95, 'ai_maturity': 92, 'human_interaction': 5, 'offline_dependency': 5}},
        {'task_name': '数据核对与校验', 'task_type': '规则判断', 'weight': 0.25,
         'dimensions': {'repetitive': 85, 'rule_based': 90, 'digital': 80, 'text_data_processing': 85, 'ai_maturity': 82, 'human_interaction': 10, 'offline_dependency': 5}},
        {'task_name': '报表整理与导出', 'task_type': '数据整理', 'weight': 0.25,
         'dimensions': {'repetitive': 80, 'rule_based': 85, 'digital': 85, 'text_data_processing': 85, 'ai_maturity': 85, 'human_interaction': 10, 'offline_dependency': 5}},
        {'task_name': '异常数据反馈', 'task_type': '流程协调', 'weight': 0.15,
         'dimensions': {'repetitive': 50, 'rule_based': 55, 'digital': 60, 'text_data_processing': 55, 'ai_maturity': 45, 'human_interaction': 50, 'offline_dependency': 10}},
    ],
    '会计': [
        {'task_name': '日常账务处理', 'task_type': '规则流程', 'weight': 0.25,
         'dimensions': {'repetitive': 75, 'rule_based': 90, 'digital': 75, 'text_data_processing': 80, 'ai_maturity': 78, 'human_interaction': 15, 'offline_dependency': 10}},
        {'task_name': '发票管理与审核', 'task_type': '规则判断', 'weight': 0.20,
         'dimensions': {'repetitive': 85, 'rule_based': 90, 'digital': 70, 'text_data_processing': 75, 'ai_maturity': 80, 'human_interaction': 15, 'offline_dependency': 20}},
        {'task_name': '税务申报', 'task_type': '规则流程', 'weight': 0.15,
         'dimensions': {'repetitive': 60, 'rule_based': 85, 'digital': 70, 'text_data_processing': 75, 'ai_maturity': 65, 'human_interaction': 25, 'offline_dependency': 15}},
        {'task_name': '财务报表编制', 'task_type': '文本与数据总结', 'weight': 0.20,
         'dimensions': {'repetitive': 50, 'rule_based': 75, 'digital': 80, 'text_data_processing': 80, 'ai_maturity': 70, 'human_interaction': 25, 'offline_dependency': 5}},
        {'task_name': '财务分析与建议', 'task_type': '数据分析', 'weight': 0.20,
         'dimensions': {'repetitive': 25, 'rule_based': 35, 'digital': 60, 'text_data_processing': 55, 'ai_maturity': 50, 'human_interaction': 65, 'offline_dependency': 5}},
    ],
    '初级程序员': [
        {'task_name': '业务代码编写', 'task_type': '技术开发', 'weight': 0.30,
         'dimensions': {'repetitive': 25, 'rule_based': 35, 'digital': 95, 'text_data_processing': 55, 'ai_maturity': 60, 'human_interaction': 20, 'offline_dependency': 5}},
        {'task_name': 'Bug修复与调试', 'task_type': '技术验证', 'weight': 0.15,
         'dimensions': {'repetitive': 45, 'rule_based': 55, 'digital': 85, 'text_data_processing': 45, 'ai_maturity': 55, 'human_interaction': 20, 'offline_dependency': 5}},
        {'task_name': 'CRUD接口开发', 'task_type': '技术开发', 'weight': 0.20,
         'dimensions': {'repetitive': 55, 'rule_based': 65, 'digital': 90, 'text_data_processing': 50, 'ai_maturity': 65, 'human_interaction': 15, 'offline_dependency': 5}},
        {'task_name': '技术文档编写', 'task_type': '文本生成', 'weight': 0.10,
         'dimensions': {'repetitive': 40, 'rule_based': 55, 'digital': 85, 'text_data_processing': 80, 'ai_maturity': 75, 'human_interaction': 20, 'offline_dependency': 5}},
        {'task_name': '需求评审与沟通', 'task_type': '人际协作', 'weight': 0.15,
         'dimensions': {'repetitive': 20, 'rule_based': 15, 'digital': 40, 'text_data_processing': 20, 'ai_maturity': 20, 'human_interaction': 85, 'offline_dependency': 10}},
        {'task_name': '代码审查', 'task_type': '规则判断', 'weight': 0.10,
         'dimensions': {'repetitive': 40, 'rule_based': 55, 'digital': 80, 'text_data_processing': 45, 'ai_maturity': 55, 'human_interaction': 40, 'offline_dependency': 5}},
    ],
    '数据分析师': [
        {'task_name': '数据清洗与预处理', 'task_type': '数据整理', 'weight': 0.20,
         'dimensions': {'repetitive': 60, 'rule_based': 65, 'digital': 90, 'text_data_processing': 85, 'ai_maturity': 75, 'human_interaction': 10, 'offline_dependency': 5}},
        {'task_name': '统计分析与建模', 'task_type': '数据分析', 'weight': 0.25,
         'dimensions': {'repetitive': 20, 'rule_based': 35, 'digital': 85, 'text_data_processing': 75, 'ai_maturity': 60, 'human_interaction': 25, 'offline_dependency': 5}},
        {'task_name': '数据可视化报表', 'task_type': '文本与数据总结', 'weight': 0.20,
         'dimensions': {'repetitive': 45, 'rule_based': 55, 'digital': 85, 'text_data_processing': 75, 'ai_maturity': 70, 'human_interaction': 30, 'offline_dependency': 5}},
        {'task_name': '业务洞察与建议', 'task_type': '数据分析', 'weight': 0.20,
         'dimensions': {'repetitive': 15, 'rule_based': 20, 'digital': 55, 'text_data_processing': 40, 'ai_maturity': 40, 'human_interaction': 75, 'offline_dependency': 5}},
        {'task_name': '数据需求沟通', 'task_type': '人际协作', 'weight': 0.15,
         'dimensions': {'repetitive': 20, 'rule_based': 15, 'digital': 40, 'text_data_processing': 25, 'ai_maturity': 20, 'human_interaction': 85, 'offline_dependency': 10}},
    ],
    'HR专员': [
        {'task_name': '简历筛选与邀约', 'task_type': '规则判断', 'weight': 0.20,
         'dimensions': {'repetitive': 75, 'rule_based': 80, 'digital': 75, 'text_data_processing': 70, 'ai_maturity': 78, 'human_interaction': 25, 'offline_dependency': 5}},
        {'task_name': '面试安排与协调', 'task_type': '流程协调', 'weight': 0.15,
         'dimensions': {'repetitive': 65, 'rule_based': 60, 'digital': 65, 'text_data_processing': 45, 'ai_maturity': 55, 'human_interaction': 60, 'offline_dependency': 10}},
        {'task_name': '员工关系维护', 'task_type': '人际协作', 'weight': 0.20,
         'dimensions': {'repetitive': 20, 'rule_based': 15, 'digital': 30, 'text_data_processing': 20, 'ai_maturity': 15, 'human_interaction': 95, 'offline_dependency': 20}},
        {'task_name': '薪酬数据核算', 'task_type': '数据统计', 'weight': 0.15,
         'dimensions': {'repetitive': 70, 'rule_based': 85, 'digital': 80, 'text_data_processing': 80, 'ai_maturity': 75, 'human_interaction': 15, 'offline_dependency': 5}},
        {'task_name': '招聘数据报表', 'task_type': '文本与数据总结', 'weight': 0.15,
         'dimensions': {'repetitive': 55, 'rule_based': 60, 'digital': 75, 'text_data_processing': 75, 'ai_maturity': 65, 'human_interaction': 25, 'offline_dependency': 5}},
        {'task_name': '员工面谈与沟通', 'task_type': '人际协作', 'weight': 0.15,
         'dimensions': {'repetitive': 20, 'rule_based': 15, 'digital': 25, 'text_data_processing': 15, 'ai_maturity': 10, 'human_interaction': 95, 'offline_dependency': 20}},
    ],
    '运营专员': [
        {'task_name': '活动策划与执行', 'task_type': '创意策划', 'weight': 0.25,
         'dimensions': {'repetitive': 20, 'rule_based': 25, 'digital': 55, 'text_data_processing': 35, 'ai_maturity': 40, 'human_interaction': 65, 'offline_dependency': 25}},
        {'task_name': '用户数据分析', 'task_type': '数据分析', 'weight': 0.20,
         'dimensions': {'repetitive': 35, 'rule_based': 45, 'digital': 80, 'text_data_processing': 75, 'ai_maturity': 65, 'human_interaction': 30, 'offline_dependency': 5}},
        {'task_name': '内容发布与管理', 'task_type': '文本生成', 'weight': 0.20,
         'dimensions': {'repetitive': 55, 'rule_based': 60, 'digital': 80, 'text_data_processing': 75, 'ai_maturity': 70, 'human_interaction': 25, 'offline_dependency': 5}},
        {'task_name': '跨部门协作推进', 'task_type': '人际协作', 'weight': 0.20,
         'dimensions': {'repetitive': 25, 'rule_based': 20, 'digital': 40, 'text_data_processing': 25, 'ai_maturity': 20, 'human_interaction': 85, 'offline_dependency': 15}},
        {'task_name': '运营数据周报', 'task_type': '文本与数据总结', 'weight': 0.15,
         'dimensions': {'repetitive': 50, 'rule_based': 55, 'digital': 75, 'text_data_processing': 75, 'ai_maturity': 65, 'human_interaction': 25, 'offline_dependency': 5}},
    ],
    '销售代表': [
        {'task_name': '客户开发与拜访', 'task_type': '商务拓展', 'weight': 0.30,
         'dimensions': {'repetitive': 20, 'rule_based': 15, 'digital': 30, 'text_data_processing': 20, 'ai_maturity': 20, 'human_interaction': 95, 'offline_dependency': 35}},
        {'task_name': '商务谈判与签约', 'task_type': '商务拓展', 'weight': 0.25,
         'dimensions': {'repetitive': 15, 'rule_based': 20, 'digital': 30, 'text_data_processing': 20, 'ai_maturity': 15, 'human_interaction': 95, 'offline_dependency': 25}},
        {'task_name': '客户信息录入', 'task_type': '数据录入', 'weight': 0.15,
         'dimensions': {'repetitive': 80, 'rule_based': 85, 'digital': 75, 'text_data_processing': 70, 'ai_maturity': 75, 'human_interaction': 15, 'offline_dependency': 5}},
        {'task_name': '销售报表制作', 'task_type': '文本与数据总结', 'weight': 0.15,
         'dimensions': {'repetitive': 50, 'rule_based': 55, 'digital': 70, 'text_data_processing': 70, 'ai_maturity': 60, 'human_interaction': 25, 'offline_dependency': 5}},
        {'task_name': '售后关系维护', 'task_type': '客户服务', 'weight': 0.15,
         'dimensions': {'repetitive': 35, 'rule_based': 30, 'digital': 40, 'text_data_processing': 25, 'ai_maturity': 30, 'human_interaction': 85, 'offline_dependency': 15}},
    ],
    '市场营销': [
        {'task_name': '营销方案策划', 'task_type': '创意策划', 'weight': 0.25,
         'dimensions': {'repetitive': 15, 'rule_based': 20, 'digital': 50, 'text_data_processing': 35, 'ai_maturity': 40, 'human_interaction': 70, 'offline_dependency': 15}},
        {'task_name': '广告投放优化', 'task_type': '数据分析', 'weight': 0.20,
         'dimensions': {'repetitive': 40, 'rule_based': 50, 'digital': 85, 'text_data_processing': 75, 'ai_maturity': 70, 'human_interaction': 20, 'offline_dependency': 5}},
        {'task_name': '竞品分析报告', 'task_type': '数据分析', 'weight': 0.15,
         'dimensions': {'repetitive': 30, 'rule_based': 35, 'digital': 75, 'text_data_processing': 65, 'ai_maturity': 55, 'human_interaction': 35, 'offline_dependency': 10}},
        {'task_name': '社交媒体运营', 'task_type': '文本生成', 'weight': 0.20,
         'dimensions': {'repetitive': 50, 'rule_based': 55, 'digital': 80, 'text_data_processing': 75, 'ai_maturity': 72, 'human_interaction': 30, 'offline_dependency': 5}},
        {'task_name': '品牌合作洽谈', 'task_type': '商务拓展', 'weight': 0.20,
         'dimensions': {'repetitive': 20, 'rule_based': 15, 'digital': 35, 'text_data_processing': 20, 'ai_maturity': 20, 'human_interaction': 90, 'offline_dependency': 20}},
    ],
    'UI设计师': [
        {'task_name': '界面视觉设计', 'task_type': '创意策划', 'weight': 0.30,
         'dimensions': {'repetitive': 15, 'rule_based': 20, 'digital': 90, 'text_data_processing': 25, 'ai_maturity': 40, 'human_interaction': 50, 'offline_dependency': 5}},
        {'task_name': '设计规范维护', 'task_type': '规则流程', 'weight': 0.15,
         'dimensions': {'repetitive': 60, 'rule_based': 75, 'digital': 85, 'text_data_processing': 45, 'ai_maturity': 55, 'human_interaction': 25, 'offline_dependency': 5}},
        {'task_name': '切图与标注交付', 'task_type': '执行操作', 'weight': 0.15,
         'dimensions': {'repetitive': 70, 'rule_based': 80, 'digital': 85, 'text_data_processing': 45, 'ai_maturity': 60, 'human_interaction': 15, 'offline_dependency': 5}},
        {'task_name': '用户需求沟通', 'task_type': '人际协作', 'weight': 0.20,
         'dimensions': {'repetitive': 20, 'rule_based': 15, 'digital': 35, 'text_data_processing': 20, 'ai_maturity': 15, 'human_interaction': 90, 'offline_dependency': 10}},
        {'task_name': '设计趋势研究', 'task_type': '创意策划', 'weight': 0.20,
         'dimensions': {'repetitive': 15, 'rule_based': 10, 'digital': 60, 'text_data_processing': 30, 'ai_maturity': 35, 'human_interaction': 45, 'offline_dependency': 10}},
    ],
    '产品经理': [
        {'task_name': '需求调研与分析', 'task_type': '数据分析', 'weight': 0.20,
         'dimensions': {'repetitive': 20, 'rule_based': 25, 'digital': 60, 'text_data_processing': 50, 'ai_maturity': 40, 'human_interaction': 70, 'offline_dependency': 10}},
        {'task_name': 'PRD文档撰写', 'task_type': '文本生成', 'weight': 0.15,
         'dimensions': {'repetitive': 35, 'rule_based': 50, 'digital': 85, 'text_data_processing': 80, 'ai_maturity': 65, 'human_interaction': 25, 'offline_dependency': 5}},
        {'task_name': '项目进度跟进', 'task_type': '流程协调', 'weight': 0.15,
         'dimensions': {'repetitive': 45, 'rule_based': 50, 'digital': 55, 'text_data_processing': 35, 'ai_maturity': 40, 'human_interaction': 60, 'offline_dependency': 10}},
        {'task_name': '跨团队协调沟通', 'task_type': '人际协作', 'weight': 0.25,
         'dimensions': {'repetitive': 20, 'rule_based': 15, 'digital': 35, 'text_data_processing': 20, 'ai_maturity': 15, 'human_interaction': 95, 'offline_dependency': 10}},
        {'task_name': '竞品与市场分析', 'task_type': '数据分析', 'weight': 0.15,
         'dimensions': {'repetitive': 25, 'rule_based': 30, 'digital': 65, 'text_data_processing': 55, 'ai_maturity': 45, 'human_interaction': 50, 'offline_dependency': 10}},
        {'task_name': '数据埋点与复盘', 'task_type': '数据统计', 'weight': 0.10,
         'dimensions': {'repetitive': 50, 'rule_based': 55, 'digital': 80, 'text_data_processing': 75, 'ai_maturity': 60, 'human_interaction': 25, 'offline_dependency': 5}},
    ],
    '翻译': [
        {'task_name': '文档笔译', 'task_type': '文本生成', 'weight': 0.35,
         'dimensions': {'repetitive': 40, 'rule_based': 55, 'digital': 85, 'text_data_processing': 95, 'ai_maturity': 88, 'human_interaction': 10, 'offline_dependency': 5}},
        {'task_name': '口译与同传', 'task_type': '知识传递', 'weight': 0.25,
         'dimensions': {'repetitive': 20, 'rule_based': 25, 'digital': 30, 'text_data_processing': 35, 'ai_maturity': 30, 'human_interaction': 90, 'offline_dependency': 25}},
        {'task_name': '术语库维护', 'task_type': '数据整理', 'weight': 0.15,
         'dimensions': {'repetitive': 70, 'rule_based': 75, 'digital': 75, 'text_data_processing': 80, 'ai_maturity': 65, 'human_interaction': 15, 'offline_dependency': 5}},
        {'task_name': '译后审校', 'task_type': '文本处理', 'weight': 0.15,
         'dimensions': {'repetitive': 45, 'rule_based': 60, 'digital': 80, 'text_data_processing': 85, 'ai_maturity': 75, 'human_interaction': 25, 'offline_dependency': 5}},
        {'task_name': '客户沟通确认', 'task_type': '沟通问答', 'weight': 0.10,
         'dimensions': {'repetitive': 40, 'rule_based': 35, 'digital': 50, 'text_data_processing': 40, 'ai_maturity': 35, 'human_interaction': 75, 'offline_dependency': 10}},
    ],
    '教师': [
        {'task_name': '课堂教学授课', 'task_type': '知识传递', 'weight': 0.30,
         'dimensions': {'repetitive': 25, 'rule_based': 30, 'digital': 40, 'text_data_processing': 35, 'ai_maturity': 30, 'human_interaction': 95, 'offline_dependency': 45}},
        {'task_name': '备课与教案撰写', 'task_type': '文本生成', 'weight': 0.15,
         'dimensions': {'repetitive': 45, 'rule_based': 55, 'digital': 70, 'text_data_processing': 80, 'ai_maturity': 65, 'human_interaction': 25, 'offline_dependency': 10}},
        {'task_name': '作业批改', 'task_type': '规则判断', 'weight': 0.15,
         'dimensions': {'repetitive': 75, 'rule_based': 80, 'digital': 55, 'text_data_processing': 60, 'ai_maturity': 65, 'human_interaction': 20, 'offline_dependency': 15}},
        {'task_name': '学生个别辅导', 'task_type': '知识传递', 'weight': 0.15,
         'dimensions': {'repetitive': 20, 'rule_based': 20, 'digital': 30, 'text_data_processing': 20, 'ai_maturity': 15, 'human_interaction': 95, 'offline_dependency': 30}},
        {'task_name': '考试成绩统计', 'task_type': '数据统计', 'weight': 0.10,
         'dimensions': {'repetitive': 65, 'rule_based': 75, 'digital': 75, 'text_data_processing': 80, 'ai_maturity': 70, 'human_interaction': 15, 'offline_dependency': 5}},
        {'task_name': '教研活动参与', 'task_type': '人际协作', 'weight': 0.15,
         'dimensions': {'repetitive': 20, 'rule_based': 20, 'digital': 30, 'text_data_processing': 20, 'ai_maturity': 15, 'human_interaction': 90, 'offline_dependency': 30}},
    ],
    '护士': [
        {'task_name': '患者生命体征监测', 'task_type': '执行操作', 'weight': 0.20,
         'dimensions': {'repetitive': 60, 'rule_based': 70, 'digital': 50, 'text_data_processing': 40, 'ai_maturity': 40, 'human_interaction': 65, 'offline_dependency': 65}},
        {'task_name': '护理记录撰写', 'task_type': '文本生成', 'weight': 0.15,
         'dimensions': {'repetitive': 55, 'rule_based': 65, 'digital': 70, 'text_data_processing': 75, 'ai_maturity': 60, 'human_interaction': 20, 'offline_dependency': 15}},
        {'task_name': '药物配给与管理', 'task_type': '执行操作', 'weight': 0.15,
         'dimensions': {'repetitive': 55, 'rule_based': 85, 'digital': 50, 'text_data_processing': 40, 'ai_maturity': 40, 'human_interaction': 35, 'offline_dependency': 75}},
        {'task_name': '患者心理安抚', 'task_type': '客户服务', 'weight': 0.20,
         'dimensions': {'repetitive': 20, 'rule_based': 15, 'digital': 15, 'text_data_processing': 10, 'ai_maturity': 10, 'human_interaction': 95, 'offline_dependency': 55}},
        {'task_name': '跨科室沟通协作', 'task_type': '人际协作', 'weight': 0.15,
         'dimensions': {'repetitive': 25, 'rule_based': 30, 'digital': 35, 'text_data_processing': 25, 'ai_maturity': 20, 'human_interaction': 85, 'offline_dependency': 35}},
        {'task_name': '医疗器械操作', 'task_type': '技术运维', 'weight': 0.15,
         'dimensions': {'repetitive': 45, 'rule_based': 60, 'digital': 60, 'text_data_processing': 35, 'ai_maturity': 35, 'human_interaction': 30, 'offline_dependency': 80}},
    ],
    '司机': [
        {'task_name': '线路驾驶运输', 'task_type': '执行操作', 'weight': 0.40,
         'dimensions': {'repetitive': 55, 'rule_based': 60, 'digital': 35, 'text_data_processing': 15, 'ai_maturity': 45, 'human_interaction': 25, 'offline_dependency': 95}},
        {'task_name': '车辆日常检查', 'task_type': '技术运维', 'weight': 0.15,
         'dimensions': {'repetitive': 65, 'rule_based': 70, 'digital': 35, 'text_data_processing': 25, 'ai_maturity': 35, 'human_interaction': 15, 'offline_dependency': 90}},
        {'task_name': '行车记录填写', 'task_type': '数据录入', 'weight': 0.15,
         'dimensions': {'repetitive': 75, 'rule_based': 80, 'digital': 45, 'text_data_processing': 50, 'ai_maturity': 50, 'human_interaction': 10, 'offline_dependency': 15}},
        {'task_name': '客户接送服务', 'task_type': '客户服务', 'weight': 0.15,
         'dimensions': {'repetitive': 35, 'rule_based': 30, 'digital': 25, 'text_data_processing': 15, 'ai_maturity': 20, 'human_interaction': 70, 'offline_dependency': 80}},
        {'task_name': '路线规划优化', 'task_type': '数据分析', 'weight': 0.15,
         'dimensions': {'repetitive': 40, 'rule_based': 50, 'digital': 55, 'text_data_processing': 45, 'ai_maturity': 55, 'human_interaction': 15, 'offline_dependency': 10}},
    ],
    '律师': [
        {'task_name': '法律文书撰写', 'task_type': '文本生成', 'weight': 0.25,
         'dimensions': {'repetitive': 25, 'rule_based': 50, 'digital': 80, 'text_data_processing': 85, 'ai_maturity': 65, 'human_interaction': 30, 'offline_dependency': 5}},
        {'task_name': '案件法律研究', 'task_type': '数据分析', 'weight': 0.20,
         'dimensions': {'repetitive': 20, 'rule_based': 45, 'digital': 75, 'text_data_processing': 75, 'ai_maturity': 60, 'human_interaction': 25, 'offline_dependency': 5}},
        {'task_name': '客户咨询与沟通', 'task_type': '人际协作', 'weight': 0.25,
         'dimensions': {'repetitive': 15, 'rule_based': 20, 'digital': 30, 'text_data_processing': 25, 'ai_maturity': 15, 'human_interaction': 95, 'offline_dependency': 15}},
        {'task_name': '庭审与辩护', 'task_type': '人际协作', 'weight': 0.20,
         'dimensions': {'repetitive': 10, 'rule_based': 25, 'digital': 20, 'text_data_processing': 20, 'ai_maturity': 10, 'human_interaction': 95, 'offline_dependency': 40}},
        {'task_name': '合同审查', 'task_type': '规则判断', 'weight': 0.10,
         'dimensions': {'repetitive': 40, 'rule_based': 75, 'digital': 65, 'text_data_processing': 80, 'ai_maturity': 60, 'human_interaction': 30, 'offline_dependency': 5}},
    ],
    '建筑工人': [
        {'task_name': '现场施工作业', 'task_type': '执行操作', 'weight': 0.40,
         'dimensions': {'repetitive': 40, 'rule_based': 50, 'digital': 10, 'text_data_processing': 5, 'ai_maturity': 15, 'human_interaction': 20, 'offline_dependency': 100}},
        {'task_name': '材料搬运与整理', 'task_type': '物资管理', 'weight': 0.20,
         'dimensions': {'repetitive': 70, 'rule_based': 45, 'digital': 10, 'text_data_processing': 5, 'ai_maturity': 15, 'human_interaction': 15, 'offline_dependency': 100}},
        {'task_name': '施工日志记录', 'task_type': '数据录入', 'weight': 0.10,
         'dimensions': {'repetitive': 60, 'rule_based': 65, 'digital': 40, 'text_data_processing': 50, 'ai_maturity': 45, 'human_interaction': 15, 'offline_dependency': 25}},
        {'task_name': '安全规范执行', 'task_type': '规则判断', 'weight': 0.15,
         'dimensions': {'repetitive': 45, 'rule_based': 75, 'digital': 20, 'text_data_processing': 15, 'ai_maturity': 25, 'human_interaction': 30, 'offline_dependency': 80}},
        {'task_name': '班组协作配合', 'task_type': '人际协作', 'weight': 0.15,
         'dimensions': {'repetitive': 25, 'rule_based': 20, 'digital': 15, 'text_data_processing': 10, 'ai_maturity': 10, 'human_interaction': 70, 'offline_dependency': 80}},
    ],
    '厨师': [
        {'task_name': '菜品烹饪制作', 'task_type': '执行操作', 'weight': 0.35,
         'dimensions': {'repetitive': 30, 'rule_based': 35, 'digital': 15, 'text_data_processing': 10, 'ai_maturity': 20, 'human_interaction': 30, 'offline_dependency': 95}},
        {'task_name': '食材采购与验收', 'task_type': '物资管理', 'weight': 0.15,
         'dimensions': {'repetitive': 55, 'rule_based': 60, 'digital': 30, 'text_data_processing': 35, 'ai_maturity': 30, 'human_interaction': 40, 'offline_dependency': 75}},
        {'task_name': '菜单研发创新', 'task_type': '创意策划', 'weight': 0.20,
         'dimensions': {'repetitive': 10, 'rule_based': 15, 'digital': 25, 'text_data_processing': 15, 'ai_maturity': 20, 'human_interaction': 55, 'offline_dependency': 60}},
        {'task_name': '厨房卫生管理', 'task_type': '执行操作', 'weight': 0.15,
         'dimensions': {'repetitive': 60, 'rule_based': 70, 'digital': 15, 'text_data_processing': 10, 'ai_maturity': 15, 'human_interaction': 20, 'offline_dependency': 90}},
        {'task_name': '成本核算与控制', 'task_type': '数据统计', 'weight': 0.15,
         'dimensions': {'repetitive': 50, 'rule_based': 60, 'digital': 50, 'text_data_processing': 60, 'ai_maturity': 50, 'human_interaction': 25, 'offline_dependency': 20}},
    ],
    '快递员': [
        {'task_name': '包裹分拣与装车', 'task_type': '执行操作', 'weight': 0.25,
         'dimensions': {'repetitive': 80, 'rule_based': 70, 'digital': 25, 'text_data_processing': 20, 'ai_maturity': 35, 'human_interaction': 15, 'offline_dependency': 90}},
        {'task_name': '路线派送投递', 'task_type': '执行操作', 'weight': 0.35,
         'dimensions': {'repetitive': 55, 'rule_based': 60, 'digital': 30, 'text_data_processing': 15, 'ai_maturity': 35, 'human_interaction': 35, 'offline_dependency': 95}},
        {'task_name': '客户签收沟通', 'task_type': '沟通问答', 'weight': 0.20,
         'dimensions': {'repetitive': 60, 'rule_based': 50, 'digital': 30, 'text_data_processing': 25, 'ai_maturity': 30, 'human_interaction': 65, 'offline_dependency': 55}},
        {'task_name': '异常件处理上报', 'task_type': '流程协调', 'weight': 0.10,
         'dimensions': {'repetitive': 40, 'rule_based': 45, 'digital': 45, 'text_data_processing': 35, 'ai_maturity': 35, 'human_interaction': 55, 'offline_dependency': 30}},
        {'task_name': '揽收信息录入', 'task_type': '数据录入', 'weight': 0.10,
         'dimensions': {'repetitive': 75, 'rule_based': 80, 'digital': 70, 'text_data_processing': 70, 'ai_maturity': 65, 'human_interaction': 15, 'offline_dependency': 10}},
    ],
}

# 岗位类别 → 通用特征（用于未匹配岗位的合理估算）
JOB_CATEGORY_FALLBACK = {
    '管理': {'repetitive_base': 35, 'human_base': 70, 'offline_base': 15},
    '技术': {'repetitive_base': 30, 'human_base': 35, 'offline_base': 10},
    '销售': {'repetitive_base': 25, 'human_base': 85, 'offline_base': 30},
    '客服': {'repetitive_base': 70, 'human_base': 50, 'offline_base': 8},
    '行政': {'repetitive_base': 65, 'human_base': 40, 'offline_base': 15},
    '财务': {'repetitive_base': 55, 'human_base': 30, 'offline_base': 10},
    '运营': {'repetitive_base': 40, 'human_base': 55, 'offline_base': 15},
    '设计': {'repetitive_base': 25, 'human_base': 50, 'offline_base': 8},
    '医疗': {'repetitive_base': 40, 'human_base': 75, 'offline_base': 60},
    '教育': {'repetitive_base': 30, 'human_base': 85, 'offline_base': 40},
    '物流': {'repetitive_base': 65, 'human_base': 35, 'offline_base': 75},
    '制造': {'repetitive_base': 60, 'human_base': 25, 'offline_base': 80},
    '餐饮': {'repetitive_base': 45, 'human_base': 40, 'offline_base': 80},
    '建筑': {'repetitive_base': 45, 'human_base': 25, 'offline_base': 90},
    '法律': {'repetitive_base': 25, 'human_base': 80, 'offline_base': 15},
    '金融': {'repetitive_base': 35, 'human_base': 55, 'offline_base': 10},
    '传媒': {'repetitive_base': 40, 'human_base': 60, 'offline_base': 15},
    '咨询': {'repetitive_base': 25, 'human_base': 85, 'offline_base': 15},
}

# 行业 → 市场需求趋势（基于现实趋势模拟）
INDUSTRY_TREND_BIAS = {
    '互联网': {'trend': '风险上升', 'bias': +5},
    '电商': {'trend': '风险上升', 'bias': +5},
    '金融': {'trend': '风险上升', 'bias': +8},
    '财务': {'trend': '风险上升', 'bias': +10},
    '客服外包': {'trend': '风险上升', 'bias': +12},
    '制造业': {'trend': '风险上升', 'bias': +3},
    '物流': {'trend': '风险上升', 'bias': +5},
    '零售': {'trend': '风险上升', 'bias': +5},
    '教育': {'trend': '风险稳定', 'bias': -5},
    '医疗': {'trend': '风险下降', 'bias': -10},
    '新能源': {'trend': '风险下降', 'bias': -8},
    'AI': {'trend': '风险下降', 'bias': -15},
    '人工智能': {'trend': '风险下降', 'bias': -15},
    '半导体': {'trend': '风险下降', 'bias': -10},
    '农业': {'trend': '风险稳定', 'bias': -3},
    '建筑': {'trend': '风险稳定', 'bias': -3},
    '法律': {'trend': '风险稳定', 'bias': -5},
    '咨询': {'trend': '风险稳定', 'bias': -5},
}


def get_job_tasks_from_profile(job_name):
    """从岗位任务画像库获取该岗位的典型任务，未匹配时按类别智能估算"""
    # 精确匹配（深拷贝避免污染原始画像数据）
    if job_name in JOB_TASK_PROFILES:
        return copy.deepcopy(JOB_TASK_PROFILES[job_name])

    # 模糊匹配
    for key in JOB_TASK_PROFILES:
        if key in job_name or job_name in key:
            return copy.deepcopy(JOB_TASK_PROFILES[key])

    # 按类别匹配fallback
    category = _guess_job_category(job_name)
    fb = JOB_CATEGORY_FALLBACK.get(category, {'repetitive_base': 50, 'human_base': 50, 'offline_base': 30})

    return _build_fallback_tasks(job_name, fb)


def _guess_job_category(job_name):
    """根据岗位名猜测类别（中英文关键词，不区分大小写）"""
    job_lower = job_name.lower()
    category_keywords = {
        '管理': ['经理', '主管', '总监', '管理', '负责人', '主任',
                 'manager', 'director', 'supervisor', 'lead', 'head'],
        '技术': ['工程师', '开发', '程序员', '架构', '测试', '运维', '算法', 'Python', 'Java', '前端', '后端', '数据',
                 'engineer', 'developer', 'programmer', 'architect', 'devops', 'sre', 'software', 'coder'],
        '销售': ['销售', '客户经理', '商务', 'BD', '渠道', '招商',
                 'sales', 'account executive', 'account manager', 'bd'],
        '客服': ['客服', '售后', '呼叫', '热线', '投诉',
                 'support', 'customer service', 'call center', 'help desk', 'helpline'],
        '行政': ['行政', '文员', '助理', '秘书', '前台', '后勤',
                 'admin', 'clerk', 'assistant', 'secretary', 'receptionist', 'office'],
        '财务': ['财务', '会计', '出纳', '审计', '税务', '结算',
                 'accountant', 'auditor', 'bookkeeper', 'finance', 'treasurer', 'cpa'],
        '运营': ['运营', '策划', '推广', '社群', '新媒体', '内容',
                 'operations', 'community', 'content', 'social media', 'marketing'],
        '设计': ['设计', '美工', 'UI', 'UX', '平面', '原画',
                 'designer', 'design', 'ui/', 'ux/', 'graphic'],
        '医疗': ['医生', '护士', '护理', '药剂', '临床', '康复', '医学',
                 'doctor', 'nurse', 'physician', 'surgeon', 'clinical', 'medical', 'pharmacist', 'caregiver'],
        '教育': ['教师', '老师', '教授', '讲师', '培训', '教务',
                 'teacher', 'professor', 'instructor', 'lecturer', 'trainer', 'educator', 'tutor'],
        '物流': ['物流', '仓储', '配送', '快递', '供应链', '运输',
                 'logistics', 'warehouse', 'delivery', 'courier', 'supply chain', 'driver', 'shipping'],
        '制造': ['工人', '操作工', '技工', '质检', '生产', '流水线',
                 'worker', 'operator', 'technician', 'assembler', 'machinist', 'factory', 'manufacturing'],
        '餐饮': ['厨师', '服务员', '餐饮', '烘焙', '调酒',
                 'chef', 'cook', 'waiter', 'waitress', 'bartender', 'barista', 'restaurant', 'kitchen', 'baker'],
        '建筑': ['建筑', '施工', '工地', '装修', '土木',
                 'construction', 'builder', 'carpenter', 'electrician', 'plumber', 'mason', 'laborer'],
        '法律': ['律师', '法务', '法律', '合规', '知识产权',
                 'lawyer', 'attorney', 'legal', 'paralegal', 'compliance', 'counsel'],
        '金融': ['投资', '理财', '风控', '交易', '基金经理', '保险', '信贷',
                 'banker', 'analyst', 'trader', 'broker', 'advisor', 'insurance', 'underwriter', 'portfolio'],
        '传媒': ['记者', '编辑', '编导', '主播', '导演', '摄影',
                 'journalist', 'editor', 'reporter', 'writer', 'photographer', 'director', 'producer', 'anchor'],
        '咨询': ['咨询', '顾问', '规划',
                 'consultant', 'advisor', 'coach', 'strategist'],
    }
    for cat, keywords in category_keywords.items():
        for kw in keywords:
            if kw in job_lower or kw in job_name:
                return cat
    return '行政'  # 默认按行政类估算


def _build_fallback_tasks(job_name, fb):
    """根据类别特征构建差异化任务"""
    r = fb['repetitive_base']
    h = fb['human_base']
    o = fb['offline_base']

    # 加入随机抖动（基于job_name hash，确保同岗位结果一致）
    seed = sum(ord(c) for c in job_name)
    jitter = lambda base, amp: max(0, min(100, base + (seed % (amp * 2 + 1)) - amp))

    return [
        {
            'task_name': '核心业务处理',
            'task_type': '综合管理',
            'weight': 0.35,
            'dimensions': {
                'repetitive': jitter(r, 10), 'rule_based': jitter(r + 5, 10),
                'digital': jitter(100 - o, 10), 'text_data_processing': jitter(r + 5, 10),
                'ai_maturity': jitter(r, 10), 'human_interaction': jitter(h, 10),
                'offline_dependency': jitter(o, 10),
            },
        },
        {
            'task_name': '数据与文档处理',
            'task_type': '数据整理',
            'weight': 0.30,
            'dimensions': {
                'repetitive': jitter(r + 10, 8), 'rule_based': jitter(r + 15, 8),
                'digital': jitter(100 - o + 5, 8), 'text_data_processing': jitter(r + 15, 8),
                'ai_maturity': jitter(r + 10, 8), 'human_interaction': jitter(max(0, h - 20), 8),
                'offline_dependency': jitter(max(0, o - 10), 5),
            },
        },
        {
            'task_name': '内外部沟通协调',
            'task_type': '人际协作',
            'weight': 0.20,
            'dimensions': {
                'repetitive': jitter(max(0, r - 15), 8), 'rule_based': jitter(max(0, r - 10), 8),
                'digital': jitter(30, 10), 'text_data_processing': jitter(max(0, r - 10), 8),
                'ai_maturity': jitter(max(0, r - 10), 8), 'human_interaction': jitter(h + 10, 8),
                'offline_dependency': jitter(o, 10),
            },
        },
        {
            'task_name': '流程跟进与汇报',
            'task_type': '流程协调',
            'weight': 0.15,
            'dimensions': {
                'repetitive': jitter(r, 10), 'rule_based': jitter(r + 10, 10),
                'digital': jitter(50, 10), 'text_data_processing': jitter(r, 10),
                'ai_maturity': jitter(r, 10), 'human_interaction': jitter(h, 10),
                'offline_dependency': jitter(max(0, o - 5), 10),
            },
        },
    ]
