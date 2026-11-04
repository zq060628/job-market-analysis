"""
岗位推荐引擎 API
基于技能、城市、行业的相似岗位推荐 + 智能企业推荐
"""
import json
import logging
from django.db.models import Count, Avg, Q
from django.conf import settings
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from apps.jobs.models import Employment
from apps.companies.models import Company
from utils.text_utils import parse_skills, normalize_company_name

logger = logging.getLogger(__name__)


@api_view(['GET'])
@permission_classes([AllowAny])
def recommend_jobs(request):
    """
    基于技能的岗位推荐
    参数: job_id (当前岗位ID) 或 city + skills + industry
    """
    job_id = request.GET.get('job_id', '')
    city = request.GET.get('city', '')
    target_skills_str = request.GET.get('skills', '')
    industry = request.GET.get('industry', '')
    limit = min(int(request.GET.get('limit', 10)), 50)

    if job_id:
        try:
            job = Employment.objects.get(id=job_id)
            target_skills = parse_skills(job.skill)
            city = job.city
            industry = job.industry_category
        except Employment.DoesNotExist:
            return Response({'code': 404, 'msg': '岗位不存在', 'data': None})
    elif target_skills_str:
        target_skills = parse_skills(target_skills_str)
    else:
        return Response({'code': 400, 'msg': '请提供 job_id 或 skills 参数', 'data': None})

    if not target_skills:
        # 无技能数据，回退到同类型热门推荐
        base_qs = Employment.objects.exclude(avg_salary__isnull=True).order_by('-avg_salary')
        if industry:
            base_qs = base_qs.filter(industry_category=industry)
        if city:
            base_qs = base_qs.filter(city=city)
        if job_id:
            base_qs = base_qs.exclude(id=job_id)
        items = list(base_qs.values(
            'id', 'name', 'company', 'city', 'avg_salary', 'industry_category'
        )[:limit])
        return Response({'code': 200, 'msg': 'success', 'data': {'recommendations': items, 'method': 'popular'}})

    # 按技能匹配度排序
    base_qs = Employment.objects.exclude(skill='').exclude(avg_salary__isnull=True)
    if job_id:
        base_qs = base_qs.exclude(id=job_id)
    if city:
        base_qs = base_qs.filter(city=city)

    candidates = list(base_qs.values('id', 'name', 'company', 'city', 'avg_salary', 'skill', 'industry_category', 'type')[:200])

    # 计算技能相似度
    scored = []
    for c in candidates:
        c_skills = parse_skills(c.get('skill', ''))
        if not c_skills:
            continue
        overlap = len(target_skills & c_skills)
        if overlap > 0:
            # Jaccard + overlap bonus
            jaccard = overlap / len(target_skills | c_skills)
            score = overlap * 10 + jaccard * 5
            c['match_skills'] = list(target_skills & c_skills)
            c['match_count'] = overlap
            c['score'] = round(score, 2)
            scored.append(c)

    scored.sort(key=lambda x: x['score'], reverse=True)

    return Response({
        'code': 200, 'msg': 'success',
        'data': {
            'target_skills': list(target_skills),
            'recommendations': scored[:limit],
            'method': 'skill_match',
        }
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def similar_jobs(request):
    """相似岗位推荐 — 基于岗位类型+行业+城市"""
    job_id = request.GET.get('job_id', '')
    limit = min(int(request.GET.get('limit', 10)), 50)

    if not job_id:
        return Response({'code': 400, 'msg': '请提供 job_id 参数', 'data': None})

    try:
        job = Employment.objects.get(id=job_id)
    except Employment.DoesNotExist:
        return Response({'code': 404, 'msg': '岗位不存在', 'data': None})

    # 同行业同类型优先，不同城市
    qs = Employment.objects.exclude(id=job.id).exclude(avg_salary__isnull=True)

    # 按行业、类型、薪资区间相似度排序
    candidates = list(qs.values('id', 'name', 'company', 'city', 'avg_salary', 'type', 'industry_category', 'education', 'experience')[:300])

    scored = []
    target_salary = float(job.avg_salary or 0)
    for c in candidates:
        score = 0
        if c['industry_category'] == job.industry_category:
            score += 30
        if c['type'] == job.type:
            score += 20
        if c['city'] == job.city:
            score += 10
        if c['education'] == job.education:
            score += 5
        # 薪资越接近越好
        c_salary = float(c['avg_salary'] or 0)
        if target_salary > 0 and c_salary > 0:
            salary_diff_ratio = abs(c_salary - target_salary) / target_salary
            if salary_diff_ratio < 0.2:
                score += 15
            elif salary_diff_ratio < 0.5:
                score += 5
        c['score'] = score
        scored.append(c)

    scored.sort(key=lambda x: x['score'], reverse=True)

    return Response({
        'code': 200, 'msg': 'success',
        'data': {
            'source_job': {
                'id': job.id, 'name': job.name, 'company': job.company,
                'city': job.city, 'type': job.type, 'industry': job.industry_category,
            },
            'recommendations': scored[:limit],
        }
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def hot_jobs_by_industry(request):
    """各行业热门岗位"""
    industry = request.GET.get('industry', '')
    rows = (
        Employment.objects
        .exclude(type='')
        .values('industry_category', 'type')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
    )
    if industry:
        rows = rows.filter(industry_category=industry)

    # 按行业分组，取各行业 top 5
    result = {}
    for r in rows.order_by('industry_category', '-count'):
        cat = r['industry_category']
        if cat not in result:
            result[cat] = []
        result[cat].append({
            'type': r['type'], 'count': r['count'],
            'avg_salary': round(float(r['avg_salary'] or 0), 0),
        })

    # 每个行业只保留 top 5
    for cat in result:
        result[cat] = result[cat][:5]

    if industry and industry in result:
        return Response({'code': 200, 'msg': 'success', 'data': result[industry]})
    return Response({'code': 200, 'msg': 'success', 'data': result})


# ==================== 智能企业推荐 ====================

# 专业 → 行业映射表（行业名与数据库 industry_category 字段一致）
MAJOR_INDUSTRY_MAP = {
    '计算机科学': ['信息传输/软件/IT'],
    '计算机科学与技术': ['信息传输/软件/IT'],
    '软件工程': ['信息传输/软件/IT'],
    '人工智能': ['信息传输/软件/IT'],
    '数据科学': ['信息传输/软件/IT', '金融业'],
    '大数据': ['信息传输/软件/IT', '金融业'],
    '信息管理': ['信息传输/软件/IT', '金融业'],
    '电子信息': ['信息传输/软件/IT', '制造业', '能源/环保'],
    '通信工程': ['信息传输/软件/IT', '制造业'],
    '自动化': ['信息传输/软件/IT', '制造业', '能源/环保'],
    '电气工程': ['制造业', '能源/环保'],
    '机械工程': ['制造业', '能源/环保'],
    '土木工程': ['房地产/建筑', '制造业'],
    '建筑学': ['房地产/建筑', '制造业'],
    '金融学': ['金融业', '信息传输/软件/IT'],
    '金融工程': ['金融业', '信息传输/软件/IT'],
    '会计学': ['金融业', '制造业'],
    '财务管理': ['金融业', '制造业', '信息传输/软件/IT'],
    '经济学': ['金融业', '政府/非营利/科研'],
    '市场营销': ['批发/零售/电商', '文化/传媒/娱乐', '信息传输/软件/IT'],
    '工商管理': ['制造业', '批发/零售/电商', '金融业'],
    '人力资源': ['制造业', '信息传输/软件/IT', '金融业'],
    '心理学': ['教育/培训', '医疗健康', '信息传输/软件/IT'],
    '法学': ['金融业', '政府/非营利/科研'],
    '英语': ['教育/培训', '文化/传媒/娱乐', '信息传输/软件/IT'],
    '新闻传播': ['文化/传媒/娱乐', '信息传输/软件/IT'],
    '广告学': ['文化/传媒/娱乐', '批发/零售/电商'],
    '设计学': ['信息传输/软件/IT', '文化/传媒/娱乐', '批发/零售/电商'],
    '数字媒体': ['信息传输/软件/IT', '文化/传媒/娱乐', '批发/零售/电商'],
    '临床医学': ['医疗健康'],
    '药学': ['医疗健康'],
    '生物医学工程': ['医疗健康', '制造业'],
    '护理学': ['医疗健康'],
    '生物科学': ['医疗健康', '制造业'],
    '化学': ['制造业', '医疗健康', '能源/环保'],
    '物理学': ['制造业', '能源/环保', '教育/培训'],
    '数学': ['金融业', '信息传输/软件/IT', '教育/培训'],
    '统计学': ['金融业', '信息传输/软件/IT', '医疗健康'],
    '物流管理': ['交通运输/物流', '批发/零售/电商'],
    '供应链管理': ['交通运输/物流', '制造业', '批发/零售/电商'],
    '电子商务': ['信息传输/软件/IT', '批发/零售/电商'],
    '旅游管理': ['住宿/餐饮/旅游'],
    '酒店管理': ['住宿/餐饮/旅游'],
    '环境工程': ['能源/环保', '制造业'],
    '新能源': ['能源/环保', '制造业'],
}


def _extract_major_keywords(major):
    """从专业名称中提取关键词"""
    keywords = set()
    for known_major, industries in MAJOR_INDUSTRY_MAP.items():
        if known_major in major or major in known_major:
            keywords.update(industries)
    # 也做模糊匹配
    if not keywords:
        for known_major, industries in MAJOR_INDUSTRY_MAP.items():
            # 检查是否有共同字符
            common = set(major) & set(known_major)
            if len(common) >= 3:
                keywords.update(industries)
    return list(keywords) if keywords else []


@api_view(['POST', 'GET'])
@permission_classes([AllowAny])
def recommend_enterprises(request):
    """
    智能企业推荐 — 根据专业、经历、兴趣匹配适合的企业

    参数 (POST JSON 或 GET query):
        - major: 专业 (如: 计算机科学、软件工程)
        - skills: 技能 (逗号分隔, 如: Python,Java,机器学习)
        - experience: 经验水平 (如: 应届生、1-3年、3-5年、5-10年)
        - preferred_city: 意向城市
        - preferred_industry: 意向行业
        - interests: 个人兴趣 (如: 人工智能,后端开发,数据分析)
        - resume_id: 简历ID (可选, 传入后自动提取简历分析结果)
        - use_ai: 是否使用AI增强 (true/false, 默认false)
        - limit: 返回数量 (默认10, 最大30)
    """
    try:
        return _recommend_enterprises_impl(request)
    except Exception as e:
        logger.exception(f"Enterprise recommendation error: {e}")
        import traceback
        return Response({
            'code': 500,
            'msg': f'服务器内部错误: {str(e)}',
            'data': {'detail': traceback.format_exc() if settings.DEBUG else str(e)},
        })


def _recommend_enterprises_impl(request):
    # 解析参数
    if request.method == 'POST':
        data = request.data
        major = data.get('major', '')
        skills_str = data.get('skills', '')
        experience = data.get('experience', '')
        preferred_city = data.get('preferred_city', '')
        preferred_industry = data.get('preferred_industry', '')
        interests = data.get('interests', '')
        resume_id = data.get('resume_id', '')
        use_ai = str(data.get('use_ai', 'false')).lower() == 'true'
        limit = min(int(data.get('limit', 10)), 30)
    else:
        major = request.GET.get('major', '')
        skills_str = request.GET.get('skills', '')
        experience = request.GET.get('experience', '')
        preferred_city = request.GET.get('preferred_city', '')
        preferred_industry = request.GET.get('preferred_industry', '')
        interests = request.GET.get('interests', '')
        resume_id = request.GET.get('resume_id', '')
        use_ai = str(request.GET.get('use_ai', 'false')).lower() == 'true'
        limit = min(int(request.GET.get('limit', 10)), 30)

    # 如果有 resume_id，尝试从简历中提取信息
    resume_info = {}
    if resume_id:
        try:
            from apps.resume.models import Resume
            resume = Resume.objects.get(id=resume_id)
            if resume.analysis_result:
                ar = resume.analysis_result
                # 从简历分析结果中提取关键词和行业建议
                kw = ar.get('keyword_optimization', {})
                if kw.get('suggested_keywords'):
                    if not skills_str:
                        skills_str = ','.join(kw['suggested_keywords'][:8])
                    else:
                        skills_str = skills_str + ',' + ','.join(kw['suggested_keywords'][:5])
                resume_info['industry_advice'] = ar.get('industry_advice', '')
                resume_info['score'] = ar.get('overall_score', 0)
                # 从原始文本中推断专业方向
                raw = resume.raw_text or ''
                for known_major in MAJOR_INDUSTRY_MAP:
                    if known_major in raw:
                        if not major:
                            major = known_major
                        break
        except Exception as e:
            logger.warning(f"Failed to extract resume info: {e}")

    # 解析技能
    user_skills = set()
    if skills_str:
        user_skills = {s.strip() for s in skills_str.split(',') if s.strip() and len(s.strip()) < 60}
    if interests:
        interest_skills = {s.strip() for s in interests.replace('，', ',').split(',') if s.strip() and len(s.strip()) < 60}
        user_skills |= interest_skills

    # 从专业推断意向行业
    major_industries = _extract_major_keywords(major) if major else []
    if preferred_industry:
        target_industries = [preferred_industry]
    elif major_industries:
        target_industries = major_industries
    else:
        target_industries = []

    # ===== 核心匹配逻辑 =====
    if not user_skills and not target_industries and not preferred_city and not experience:
        # 无任何筛选条件，返回各行业热门企业
        return _recommend_popular_companies(limit)

    # 查询候选企业（不过滤 avg_salary 为空的记录，允许薪资面议）
    base_qs = Employment.objects.exclude(Q(company='') | Q(company__isnull=True))
    if preferred_city:
        # 使用模糊匹配以兼容"北京"/"北京市"等变体
        city_qs = base_qs.filter(city__icontains=preferred_city)
        if city_qs.exists():
            base_qs = city_qs
        else:
            # 城市精确匹配无结果时，尝试 region 字段匹配
            city_qs = Employment.objects.exclude(Q(company='') | Q(company__isnull=True)).filter(region__icontains=preferred_city)
            if city_qs.exists():
                base_qs = city_qs
            # 如果还是没有，回退到不限城市（保留原有 base_qs）

    # 获取所有候选数据（限制3000条防止内存溢出）
    candidates = list(base_qs.values(
        'id', 'name', 'company', 'city', 'avg_salary', 'min_salary', 'max_salary',
        'skill', 'type', 'industry_category', 'industry_sub', 'education',
        'experience', 'scale', 'welfare', 'label', 'region'
    )[:3000])

    if not candidates:
        # 严格筛选无结果时，回退到热门推荐
        return _recommend_popular_companies(limit)

    # 按企业聚合评分
    company_scores = {}  # company_name -> {score, jobs, ...}

    for c in candidates:
        company = c['company']
        if not company:
            continue

        # 初始化企业条目
        if company not in company_scores:
            company_scores[company] = {
                'company': company,
                'city': c['city'],
                'scale': c.get('scale', ''),
                'industry_categories': set(),
                'matched_jobs': [],
                'total_jobs': 0,
                'total_score': 0,
                'max_job_score': 0,
                'avg_salary': 0,
                'salary_sum': 0,
                'salary_count': 0,
                'match_reasons': set(),
            }

        entry = company_scores[company]
        entry['total_jobs'] += 1
        if c['industry_category']:
            entry['industry_categories'].add(c['industry_category'])
        if c['avg_salary']:
            entry['salary_sum'] += float(c['avg_salary'])
            entry['salary_count'] += 1

        # === 单岗位匹配评分 ===
        job_score = 0
        reasons = set()

        # 1. 技能匹配 (权重: 40)
        c_skills = parse_skills(c.get('skill') or '')
        if user_skills and c_skills:
            skill_overlap = user_skills & c_skills
            if skill_overlap:
                # 技能匹配度越高分越多
                overlap_ratio = len(skill_overlap) / max(len(user_skills), 1)
                job_score += int(overlap_ratio * 40)
                if overlap_ratio >= 0.5:
                    reasons.add(f"技能高度匹配({len(skill_overlap)}项)")

        # 2. 行业匹配 (权重: 25)
        c_industry = c.get('industry_category') or ''
        if target_industries and c_industry:
            if c_industry in target_industries:
                job_score += 25
                reasons.add(f"行业匹配({c_industry})")
            else:
                # 检查是否为相关行业（双向包含匹配）
                for ti in target_industries:
                    if ti in c_industry or c_industry in ti:
                        job_score += 15
                        reasons.add(f"相关行业({c_industry})")
                        break

        # 3. 经验匹配 (权重: 15)
        c_exp = c.get('experience') or ''
        if experience and c_exp:
            exp_match = _match_experience(experience, c_exp)
            job_score += int(exp_match * 15)
            if exp_match >= 0.7:
                reasons.add(f"经验要求匹配")

        # 4. 学历匹配 (权重: 10)
        c_edu = c.get('education') or ''
        user_edu_level = _infer_education(major, experience)
        if user_edu_level and c_edu:
            edu_match = _match_education(user_edu_level, c_edu)
            job_score += int(edu_match * 10)

        # 5. 薪资竞争力 (权重: 10)
        c_salary = float(c.get('avg_salary') or 0)
        if c_salary > 0:
            salary_score = min(c_salary / 30000, 1.0) * 10
            job_score += salary_score

        # 6. 公司规模加分 (权重: 5)
        c_scale = c.get('scale') or ''
        scale_score = _score_company_scale(c_scale)
        job_score += scale_score

        # 7. 福利加分
        c_welfare = c.get('welfare') or ''
        if c_welfare:
            welfare_keywords = ['五险一金', '六险一金', '年终奖', '股票期权', '带薪年假', '补充医疗',
                               '弹性工作', '健身房', '餐补', '房补', '交通补贴']
            welfare_count = sum(1 for wk in welfare_keywords if wk in str(c_welfare))
            job_score += min(welfare_count * 2, 10)

        job_score = round(job_score, 1)

        entry['total_score'] += job_score
        entry['max_job_score'] = max(entry['max_job_score'], job_score)
        for r in reasons:
            entry['match_reasons'].add(r)

        # 保留高分岗位
        if len(entry['matched_jobs']) < 5:
            entry['matched_jobs'].append({
                'job_id': c.get('id', 0),
                'job_name': c.get('name', ''),
                'type': c.get('type', ''),
                'avg_salary': c_salary,
                'education': c_edu,
                'experience': c_exp,
                'score': job_score,
            })
            entry['matched_jobs'].sort(key=lambda x: x['score'], reverse=True)

    # 计算企业综合得分
    for company, entry in company_scores.items():
        if entry['salary_count'] > 0:
            entry['avg_salary'] = round(entry['salary_sum'] / entry['salary_count'], 0)
        # 综合得分 = 岗位平均分 * 0.6 + 最高岗位分 * 0.3 + 岗位数量分 * 0.1
        avg_job_score = entry['total_score'] / max(entry['total_jobs'], 1)
        quantity_bonus = min(entry['total_jobs'] / 20, 1.0) * 10
        entry['comprehensive_score'] = round(
            avg_job_score * 0.6 + entry['max_job_score'] * 0.3 + quantity_bonus, 1
        )
        entry['industry_categories'] = list(entry['industry_categories'])[:5]
        entry['match_reasons'] = list(entry['match_reasons'])[:6]
        # 清理内存
        del entry['salary_sum']
        del entry['salary_count']

    # 按综合得分排序
    ranked = sorted(company_scores.values(), key=lambda x: x['comprehensive_score'], reverse=True)
    top_enterprises = ranked[:limit]

    # 可选：AI增强推荐理由
    if use_ai and top_enterprises and settings.DEEPSEEK_API_KEY:
        try:
            top_enterprises = _ai_enhance_recommendations(
                top_enterprises, major, skills_str, experience, interests, preferred_city
            )
        except Exception as e:
            logger.error(f"AI enhance failed: {e}")

    # 如果规则匹配结果为空，回退到热门推荐
    if not top_enterprises:
        return _recommend_popular_companies(limit)

    return Response({
        'code': 200,
        'msg': 'success',
        'data': {
            'user_profile': {
                'major': major,
                'skills': list(user_skills)[:15],
                'experience': experience,
                'preferred_city': preferred_city,
                'target_industries': target_industries,
                'resume_info': resume_info,
            },
            'enterprises': top_enterprises,
            'total_matched': len(ranked),
            'method': 'ai_enhanced' if use_ai else 'rule_based',
        }
    })


def _recommend_popular_companies(limit=10):
    """无筛选条件时，推荐热门企业 — 优先从 Company 表获取，结合 Employment 岗位数据"""
    # 先从 Company 表获取优质企业
    companies_qs = list(
        Company.objects.filter(is_listed=True).order_by('-sort_order')[:limit * 2]
    )
    # 再补充未上市高价值公司
    if len(companies_qs) < limit * 2:
        unlisted = list(
            Company.objects.filter(is_listed=False).order_by('-sort_order')[:limit]
        )
        companies_qs.extend(unlisted)

    # 批量获取这些公司的岗位数据
    company_names = {co.name: co for co in companies_qs}
    norm_names = {co.normalized_name: co for co in companies_qs if co.normalized_name}

    # 批量查询岗位统计
    job_agg = {}
    if company_names:
        agg_qs = (
            Employment.objects
            .exclude(Q(company='') | Q(company__isnull=True))
            .values('company')
            .annotate(job_count=Count('id'), avg_salary=Avg('avg_salary'))
        )
        for r in agg_qs:
            emp_company = (r['company'] or '').strip()
            # 尝试匹配 Company 表
            matched = None
            if emp_company in company_names:
                matched = company_names[emp_company]
            else:
                for norm, co in norm_names.items():
                    if norm and (norm in emp_company or emp_company in norm):
                        matched = co
                        break
            if matched:
                key = matched.name
                if key not in job_agg or r['job_count'] > job_agg[key]['job_count']:
                    job_agg[key] = {
                        'job_count': r['job_count'],
                        'avg_salary': round(float(r['avg_salary'] or 0), 0),
                    }

    # 构建结果 — 保证行业多样性
    companies = []
    seen_industries = set()
    for co in companies_qs:
        stats = job_agg.get(co.name, {'job_count': 0, 'avg_salary': 0})
        cls_ind = co.classifier_industry or co.industry

        # 行业多样性：前 limit/2 个每个行业只取一个
        if len(companies) < limit // 2 and cls_ind in seen_industries:
            continue

        entry = {
            'company': co.name,
            'city': co.headquarters or '',
            'scale': co.employee_count or '',
            'industry_categories': [cls_ind] if cls_ind else [],
            'matched_jobs': [],
            'total_jobs': stats['job_count'],
            'comprehensive_score': round(min(stats['job_count'] / 10, 10.0) + (5 if co.is_listed else 0), 1),
            'avg_salary': stats['avg_salary'],
            'match_reasons': ['知名企业'] + (['上市公司'] if co.is_listed else ['行业领先']),
        }
        companies.append(entry)
        if cls_ind:
            seen_industries.add(cls_ind)

        if len(companies) >= limit:
            break

    return Response({
        'code': 200, 'msg': 'success',
        'data': {
            'user_profile': {},
            'enterprises': companies,
            'total_matched': len(companies),
            'method': 'popular',
        }
    })


def _match_experience(user_exp, job_exp):
    """经验匹配度计算"""
    # 标准化经验级别
    exp_levels = {
        '应届生': 0, '在校生': 0, '应届毕业生': 0,
        '1年以下': 1, '1年以内': 1,
        '1-3年': 2, '1-3': 2,
        '3-5年': 3, '3-5': 3,
        '5-10年': 4, '5-10': 4,
        '10年以上': 5,
        '不限': -1,
    }

    user_level = -1
    job_level = -1

    for k, v in exp_levels.items():
        if k in user_exp:
            user_level = v
            break

    for k, v in exp_levels.items():
        if k in job_exp:
            job_level = v
            break

    if user_level == -1 or job_level == -1:
        return 0.5  # 无法判断时给中等分
    if job_exp == '不限' or '不限' in job_exp:
        return 0.8

    diff = abs(user_level - job_level)
    if diff == 0:
        return 1.0
    elif diff == 1:
        return 0.7
    elif diff == 2:
        return 0.4
    else:
        return 0.2


def _infer_education(major, experience):
    """根据专业和经验推断学历层次"""
    # 硕士研究生常见专业
    grad_majors = ['人工智能', '数据科学', '金融工程', '生物医学工程', '临床医学']
    if any(gm in major for gm in grad_majors):
        return '硕士'
    # 有经验的可能已工作
    if experience and any(e in experience for e in ['3-5', '5-10', '10年']):
        return '本科'
    return '本科'


def _match_education(user_edu, job_edu):
    """学历匹配度"""
    edu_levels = {
        '不限': 0, '学历不限': 0,
        '高中': 1, '中专': 2, '大专': 3,
        '本科': 4, '学士': 4,
        '硕士': 5, '硕士研究生': 5,
        '博士': 6, '博士研究生': 6,
    }

    user_level = 4  # 默认本科
    job_level = 0

    for k, v in edu_levels.items():
        if k in user_edu:
            user_level = v
            break

    for k, v in edu_levels.items():
        if k in job_edu:
            job_level = v
            break

    if job_level == 0:
        return 0.8  # 不限学历

    if user_level >= job_level:
        return 1.0  # 满足或超出
    elif user_level == job_level - 1:
        return 0.6  # 差一档
    else:
        return 0.3


def _score_company_scale(scale_text):
    """公司规模评分"""
    if not scale_text:
        return 3
    scale_str = str(scale_text)
    # 大公司加分
    large_patterns = ['1000人以上', '500-999人', '10000人以上', '2000人以上', '5000人以上',
                      '10000', '5000', '大型', '上市', '集团']
    medium_patterns = ['100-499人', '500-999人', '200-499人', '中型']
    small_patterns = ['1-49人', '50-99人', '20-99人', '小微', '初创']

    for p in large_patterns:
        if p in scale_str:
            return 5
    for p in medium_patterns:
        if p in scale_str:
            return 4
    for p in small_patterns:
        if p in scale_str:
            return 2
    return 3


def _ai_enhance_recommendations(enterprises, major, skills, experience, interests, city):
    """使用 DeepSeek AI 增强推荐理由（统一客户端）"""
    from utils.ai_client import get_client

    client = get_client()
    if not client.is_available:
        return enterprises

    # 简化企业列表用于AI分析
    simplified = []
    for ent in enterprises[:10]:
        simplified.append({
            'company': ent['company'],
            'industry': ', '.join(ent.get('industry_categories', [])),
            'scale': ent.get('scale', ''),
            'avg_salary': ent.get('avg_salary', 0),
            'job_count': ent.get('total_jobs', 0),
            'match_reasons': ent.get('match_reasons', []),
            'score': ent.get('comprehensive_score', 0),
        })

    prompt = f"""你是一位资深职业规划师。请根据以下用户背景和匹配的企业列表，为每个企业生成一条个性化的推荐理由（20-40字）。

【用户背景】
- 专业：{major or '未指定'}
- 技能：{skills or '未指定'}
- 经验：{experience or '未指定'}
- 兴趣：{interests or '未指定'}
- 意向城市：{city or '未指定'}

【匹配企业】
{json.dumps(simplified, ensure_ascii=False, indent=2)}

请严格返回JSON数组，每个元素包含 company 和 ai_reason 两个字段：
[{{"company": "企业名", "ai_reason": "个性化推荐理由"}}, ...]

仅返回JSON数组，不要包含其他文字。"""

    try:
        messages = [
            {"role": "system", "content": "你是一位资深职业规划师，擅长为学生和求职者推荐适合的企业。请简洁、专业、有温度。"},
            {"role": "user", "content": prompt},
        ]
        result, error = client.structured_output(messages, temperature=0.5, max_tokens=1000, timeout=30)
        if error or not result:
            logger.error(f"AI enhance failed: {error}")
            return enterprises

        # 处理AI返回（可能是 {reasons: [...]} 或直接数组）
        ai_reasons = result if isinstance(result, list) else result.get('reasons', result.get('companies', []))

        # 合并AI理由到企业列表
        reason_map = {item['company']: item.get('ai_reason', '') for item in ai_reasons}
        for ent in enterprises:
            if ent['company'] in reason_map and reason_map[ent['company']]:
                ent['ai_reason'] = reason_map[ent['company']]

    except Exception as e:
        logger.error(f"AI enhance error: {e}")

    return enterprises
