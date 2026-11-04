"""
AI职业风险雷达 API — 岗位替代风险评估、对比、转型建议
"""
import json
import logging
from datetime import datetime
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from apps.users.views import _require_login
from .models import JobRiskAnalysis, JobTask, CareerTransition
from .risk_calculator import (
    decompose_jd_to_tasks,
    calculate_task_risk,
    calculate_job_risk,
    get_risk_level,
    generate_explanation,
    calculate_market_trend,
    recommend_transitions,
    match_standard_job,
)
from .prompts import JOB_RISK_SYSTEM

logger = logging.getLogger(__name__)


# ==================== 核心接口：岗位风险分析 ====================

@api_view(['POST'])
@permission_classes([AllowAny])
def analyze_job_risk(request):
    """
    分析岗位AI替代风险
    POST /api/job-risk/analyze
    body: {job_name, jd_text?, city?, industry?, use_llm?}
    """
    job_name = (request.data.get('job_name', '') or '').strip()
    jd_text = (request.data.get('jd_text', '') or '').strip()
    city = (request.data.get('city', '') or '').strip()
    industry = (request.data.get('industry', '') or '').strip()
    use_llm = request.data.get('use_llm', False)

    if not job_name:
        return Response({'code': 400, 'msg': '请输入岗位名称', 'data': None})

    # 岗位名标准化
    standard_name = match_standard_job(job_name)

    # 1. 任务拆解
    if use_llm and jd_text:
        tasks = _decompose_with_llm(jd_text)
        if not tasks:
            tasks = decompose_jd_to_tasks(jd_text)
    elif jd_text:
        tasks = decompose_jd_to_tasks(jd_text)
    else:
        # 无JD文本时，从标准岗位库获取默认任务
        tasks = _get_default_tasks_for_job(standard_name)

    # JD拆解质量兜底：≤1个任务（即关键词/规则均未命中，仅靠兜底生成）时，
    # 回退到岗位任务画像库，避免因JD文本质量差导致分析结果失真
    if jd_text and (not tasks or len(tasks) <= 1):
        profile_tasks = _get_default_tasks_for_job(standard_name)
        if profile_tasks and len(profile_tasks) >= len(tasks):
            tasks = profile_tasks

    if not tasks:
        return Response({'code': 400, 'msg': '无法解析该岗位的任务结构，请提供岗位描述文本', 'data': None})

    # 2. 逐任务评分
    for task in tasks:
        task['risk_score'] = calculate_task_risk(task.get('dimensions', {}))
        task['risk_level'] = get_risk_level(task['risk_score'])
        task.setdefault('explanation', _task_explanation(task))

    # 3. 市场趋势（结合行业）
    trend_score, trend_label = calculate_market_trend(standard_name, industry)

    # 4. 综合评分
    jr = calculate_job_risk(tasks, market_trend_score=trend_score)

    # 5. 风险解释
    explanation = generate_explanation(
        jr['risk_score'], jr['risk_level'], tasks, jr['dimension_scores']
    )

    # 6. LLM增强解释（可选）
    if use_llm:
        llm_result = _llm_enhanced_analysis(job_name, jd_text, tasks, jr)
        if llm_result:
            explanation = llm_result.get('explanation', explanation)
            suggestions = llm_result.get('suggestions', [])
        else:
            suggestions = recommend_transitions(standard_name, tasks)
    else:
        suggestions = recommend_transitions(standard_name, tasks)

    # 7. 风险来源
    main_reasons = _extract_main_reasons(tasks, jr['dimension_scores'])

    # 8. 保存分析记录（如果用户已登录）
    user = _require_login(request)
    if user:
        try:
            analysis = JobRiskAnalysis.objects.create(
                user=user,
                job_name=standard_name,
                jd_text=jd_text,
                city=city,
                industry=industry,
                risk_score=jr['risk_score'],
                risk_level=jr['risk_level'],
                trend=trend_label,
                automation_ratio=jr['automation_ratio'],
                augmentation_ratio=jr['augmentation_ratio'],
                human_only_ratio=jr['human_only_ratio'],
                dimension_scores=jr['dimension_scores'],
                task_analysis=tasks,
                main_reasons=main_reasons,
                explanation=explanation,
                suggestions=suggestions,
            )
            # 保存任务明细
            for task in tasks:
                JobTask.objects.create(
                    analysis=analysis,
                    task_name=task['task_name'],
                    task_type=task['task_type'],
                    task_weight=task['weight'],
                    risk_score=task['risk_score'],
                    risk_level=task['risk_level'],
                    dimensions=task.get('dimensions', {}),
                    explanation=task.get('explanation', ''),
                )
        except Exception as e:
            logger.error(f"Failed to save analysis: {e}")

    return Response({
        'code': 200,
        'msg': 'success',
        'data': {
            'job_name': standard_name,
            'original_job_name': job_name,
            'city': city,
            'industry': industry,
            'risk_score': jr['risk_score'],
            'risk_level': jr['risk_level'],
            'trend': trend_label,
            'automation_ratio': jr['automation_ratio'],
            'augmentation_ratio': jr['augmentation_ratio'],
            'human_only_ratio': jr['human_only_ratio'],
            'dimension_scores': jr['dimension_scores'],
            'task_analysis': tasks,
            'main_reasons': main_reasons,
            'explanation': explanation,
            'suggestions': suggestions,
        }
    })


# ==================== 岗位对比 ====================

@api_view(['GET'])
@permission_classes([AllowAny])
def compare_jobs(request):
    """
    多岗位风险对比
    GET /api/job-risk/compare?jobs=行政专员,客服专员,数据分析师
    """
    jobs_param = request.GET.get('jobs', '')
    if not jobs_param:
        return Response({'code': 400, 'msg': '请提供待对比的岗位（逗号分隔）', 'data': None})

    job_names = [j.strip() for j in jobs_param.split(',') if j.strip()]
    if len(job_names) < 2:
        return Response({'code': 400, 'msg': '请至少提供2个岗位进行对比', 'data': None})
    if len(job_names) > 8:
        return Response({'code': 400, 'msg': '最多同时对比8个岗位', 'data': None})

    results = []
    for job_name in job_names:
        standard_name = match_standard_job(job_name)
        tasks = _get_default_tasks_for_job(standard_name)

        for task in tasks:
            task['risk_score'] = calculate_task_risk(task.get('dimensions', {}))
            task['risk_level'] = get_risk_level(task['risk_score'])

        trend_score, trend_label = calculate_market_trend(standard_name)
        jr = calculate_job_risk(tasks, market_trend_score=trend_score)

        results.append({
            'job_name': standard_name,
            'original_job_name': job_name,
            'risk_score': jr['risk_score'],
            'risk_level': jr['risk_level'],
            'trend': trend_label,
            'automation_ratio': jr['automation_ratio'],
            'augmentation_ratio': jr['augmentation_ratio'],
            'human_only_ratio': jr['human_only_ratio'],
            'dimension_scores': jr['dimension_scores'],
        })

    return Response({
        'code': 200,
        'msg': 'success',
        'data': {
            'jobs': results,
        }
    })


# ==================== 转型推荐 ====================

@api_view(['GET'])
@permission_classes([AllowAny])
def recommend_transition(request):
    """
    职业转型建议
    GET /api/job-risk/transition?job=行政专员
    """
    job_name = (request.GET.get('job', '') or '').strip()
    if not job_name:
        return Response({'code': 400, 'msg': '请提供岗位名称', 'data': None})

    standard_name = match_standard_job(job_name)
    tasks = _get_default_tasks_for_job(standard_name)

    for task in tasks:
        task['risk_score'] = calculate_task_risk(task.get('dimensions', {}))
        task['risk_level'] = get_risk_level(task['risk_score'])

    jr = calculate_job_risk(tasks)
    suggestions = recommend_transitions(standard_name, tasks)

    # 检查数据库中是否有更多建议
    try:
        db_suggestions = CareerTransition.objects.filter(source_job__icontains=standard_name)[:5]
        if db_suggestions.exists():
            # 合并数据库建议（不覆盖规则库建议）
            existing_targets = {s['target_job'] for s in suggestions}
            for s in db_suggestions:
                if s.target_job not in existing_targets:
                    suggestions.append(s.to_dict())
    except Exception:
        pass

    return Response({
        'code': 200,
        'msg': 'success',
        'data': {
            'job_name': standard_name,
            'risk_score': jr['risk_score'],
            'risk_level': jr['risk_level'],
            'suggestions': suggestions[:5],
        }
    })


# ==================== 历史记录 ====================

@api_view(['GET'])
def analysis_history(request):
    """获取当前用户的历史分析记录"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    try:
        page = int(request.GET.get('page', 1))
        limit = int(request.GET.get('limit', 20))
    except ValueError:
        return Response({'code': 400, 'msg': '分页参数格式错误', 'data': None})
    page = max(page, 1)
    limit = min(max(limit, 1), 50)
    offset = (page - 1) * limit

    qs = JobRiskAnalysis.objects.filter(user=user).order_by('-created_at')
    total = qs.count()
    items = [a.to_dict() for a in qs[offset:offset + limit]]

    return Response({
        'code': 200,
        'msg': 'success',
        'data': {
            'total': total,
            'page': page,
            'limit': limit,
            'items': items,
        }
    })


# ==================== 辅助函数 ====================

def _decompose_with_llm(jd_text):
    """使用 DeepSeek LLM 拆解任务"""
    try:
        from utils.ai_client import get_client
        client = get_client()
        if not client.is_available:
            return []

        messages = [
            {"role": "system", "content": JOB_RISK_SYSTEM},
            {"role": "user", "content": f"请分析以下岗位的替代风险（直接输出JSON，不要有其他文字）：\n\n岗位名称：未知\n岗位描述：{jd_text}\n\n请输出完整的JSON分析结果。"},
        ]
        result, error = client.structured_output(messages, temperature=0.3, max_tokens=3000, timeout=60)
        if error or not result:
            return []

        # 从LLM结果中提取任务列表
        llm_tasks = result.get('task_analysis', [])
        tasks = []
        for t in llm_tasks:
            tasks.append({
                'task_name': t.get('task_name', ''),
                'task_type': t.get('task_type', '综合管理'),
                'weight': t.get('weight', 0.1),
                'dimensions': t.get('dimensions', {}),
                'risk_score': t.get('risk_score', 50),
                'risk_level': t.get('risk_level', '中风险'),
                'explanation': t.get('explanation', ''),
            })
        return tasks
    except Exception as e:
        logger.error(f"LLM task decompose error: {e}")
        return []


def _llm_enhanced_analysis(job_name, jd_text, tasks, jr):
    """使用LLM增强分析和解释"""
    try:
        from utils.ai_client import get_client
        client = get_client()
        if not client.is_available:
            return None

        task_summary = []
        for t in tasks:
            task_summary.append(f"- {t['task_name']}（{t['task_type']}）: 风险{t['risk_score']}分")

        user_msg = (
            f"岗位：{job_name}\n"
            f"描述：{jd_text or '无'}\n"
            f"规则评分结果：综合风险{jr['risk_score']}分（{jr['risk_level']}）\n\n"
            f"任务分析：\n" + '\n'.join(task_summary) + '\n\n'
            f"自动化比例：{jr['automation_ratio']}%\n"
            f"AI增强比例：{jr['augmentation_ratio']}%\n"
            f"人类优势比例：{jr['human_only_ratio']}%\n\n"
            f"请输出完整JSON分析结果。"
        )

        messages = [
            {"role": "system", "content": JOB_RISK_SYSTEM},
            {"role": "user", "content": user_msg},
        ]
        result, error = client.structured_output(messages, temperature=0.5, max_tokens=3000, timeout=90)
        if error or not result:
            return None

        return {
            'explanation': result.get('explanation', ''),
            'suggestions': result.get('suggestions', []),
            'risk_score': result.get('risk_score', jr['risk_score']),
            'trend': result.get('trend', '风险稳定'),
        }
    except Exception as e:
        logger.error(f"LLM enhanced analysis error: {e}")
        return None


def _get_default_tasks_for_job(standard_name):
    """从岗位任务画像库获取该岗位的典型任务（含差异化维度评分）"""
    from .risk_calculator import get_job_tasks_from_profile

    # 先用标准岗位库（如有seed数据）
    try:
        from .models import StandardJob
        sj = StandardJob.objects.filter(standard_name=standard_name).first()
        if sj and sj.typical_tasks:
            from .risk_calculator import TASK_TYPE_DEFAULTS
            tasks = []
            for tt in sj.typical_tasks:
                task_type = tt.get('task_type', '综合管理')
                dims = dict(TASK_TYPE_DEFAULTS.get(task_type, {
                    'repetitive': 50, 'rule_based': 50, 'digital': 50,
                    'text_data_processing': 50, 'ai_maturity': 50,
                    'human_interaction': 50, 'offline_dependency': 50,
                }))
                tasks.append({
                    'task_name': tt.get('task_name', ''),
                    'task_type': task_type,
                    'weight': tt.get('typical_weight', 0.1),
                    'dimensions': dims,
                })
            total_w = sum(t['weight'] for t in tasks)
            if total_w > 0:
                for t in tasks:
                    t['weight'] = round(t['weight'] / total_w, 3)
            return tasks
    except Exception:
        pass

    # 核心路径：使用岗位任务画像库（20+岗位 + 类别fallback）
    return get_job_tasks_from_profile(standard_name)


def _extract_main_reasons(tasks, dimension_scores):
    """从任务和维度评分中提取主要风险来源"""
    reasons = []

    # 从维度中找高分项
    high_dim_items = sorted(dimension_scores.items(), key=lambda x: x[1], reverse=True)
    dim_labels = {
        'repetitive': '重复性任务占比较高',
        'rule_based': '标准化流程任务较多',
        'digital': '数字化工作程度高',
        'text_data_processing': '文本和数据处理任务为主',
        'ai_maturity': '当前AI技术已能胜任大部分任务',
        'human_interaction': '人际沟通复杂度较低，较易被替代',
        'offline_dependency': '线下操作依赖度低，远程和AI可替代性强',
    }

    for key, score in high_dim_items[:4]:
        if score >= 65 and key in dim_labels:
            reasons.append(dim_labels[key])

    if not reasons:
        reasons.append('各维度风险较为均衡')

    return reasons[:4]


def _task_explanation(task):
    """为单个任务生成简短说明"""
    dims = task.get('dimensions', {})
    risk = task.get('risk_score', 50)

    high_dims = []
    low_dims = []
    for key, label in {
        'repetitive': '重复性高',
        'rule_based': '规则明确',
        'digital': '高度数字化',
        'text_data_processing': '文本/数据处理密集',
        'ai_maturity': 'AI技术成熟',
    }.items():
        if dims.get(key, 50) >= 70:
            high_dims.append(label)
    for key, label in {
        'human_interaction': '依赖人际沟通',
        'offline_dependency': '依赖线下操作',
    }.items():
        if dims.get(key, 50) >= 60:
            low_dims.append(label)

    if risk >= 65:
        return f"该任务{'、'.join(high_dims[:3])}，容易被AI或自动化工具替代"
    elif risk >= 40:
        return f"该任务部分可自动化，但{'、'.join(low_dims or ['仍需一定人工参与'])}"
    else:
        return f"该任务{'、'.join(low_dims or ['需要复杂的人类能力'])}，AI难以替代"
