"""
行业维度 API
"""
from django.db.models import Count, Avg, Q
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from apps.jobs.models import Employment
from .classifier import get_all_categories, get_category_keywords


@api_view(['GET'])
@permission_classes([AllowAny])
def industry_categories(request):
    """行业分类树 — 门类+子类"""
    categories = get_all_categories()
    # 合并数据库中的实际数据量
    for cat in categories:
        cat_name = cat['name']
        agg = Employment.objects.filter(is_active=True).filter(industry_category=cat_name).aggregate(
            count=Count('id'), avg_salary=Avg('avg_salary')
        )
        cat['job_count'] = agg['count'] or 0
        cat['avg_salary'] = round(float(agg['avg_salary'] or 0), 0)
    return Response({'code': 200, 'msg': 'success', 'data': categories})


@api_view(['GET'])
@permission_classes([AllowAny])
def industry_stats(request):
    """行业总览统计 — 各门类岗位数、均薪、占比"""
    total = Employment.objects.filter(is_active=True).count()
    rows = (
        Employment.objects.filter(is_active=True)
        .exclude(industry_category='')
        .values('industry_category')
        .annotate(
            count=Count('id'),
            avg_salary=Avg('avg_salary'),
            companies=Count('company', distinct=True),
        )
        .order_by('-count')
    )
    data = []
    for r in rows:
        data.append({
            'industry': r['industry_category'],
            'count': r['count'],
            'percentage': round(r['count'] / total * 100, 1) if total > 0 else 0,
            'avg_salary': round(float(r['avg_salary'] or 0), 0),
            'companies': r['companies'],
        })
    return Response({'code': 200, 'msg': 'success', 'data': data})


@api_view(['GET'])
@permission_classes([AllowAny])
def industry_salary_ranking(request):
    """各行业薪资排行"""
    rows = (
        Employment.objects.filter(is_active=True)
        .exclude(industry_category='')
        .exclude(avg_salary__isnull=True)
        .values('industry_category')
        .annotate(
            count=Count('id'),
            avg_salary=Avg('avg_salary'),
            max_salary=Avg('max_salary'),
            min_salary=Avg('min_salary'),
        )
        .order_by('-avg_salary')
    )
    data = [{
        'industry': r['industry_category'],
        'count': r['count'],
        'avg_salary': round(float(r['avg_salary'] or 0), 0),
        'max_salary': round(float(r['max_salary'] or 0), 0),
        'min_salary': round(float(r['min_salary'] or 0), 0),
    } for r in rows]
    return Response({'code': 200, 'msg': 'success', 'data': data})


@api_view(['GET'])
@permission_classes([AllowAny])
def industry_trend(request):
    """行业招聘趋势 — 按行业统计月度岗位数量"""
    industry = request.GET.get('industry', '')
    rows = (
        Employment.objects.filter(is_active=True)
        .exclude(post_time__isnull=True)
        .values('industry_category', 'post_time')
        .annotate(count=Count('id'))
        .order_by('post_time')
    )
    # 按行业+月份聚合
    trend = {}
    for r in rows:
        cat = r['industry_category'] or '未分类'
        month = r['post_time'].strftime('%Y-%m')
        if cat not in trend:
            trend[cat] = {}
        trend[cat][month] = trend[cat].get(month, 0) + r['count']

    if industry and industry in trend:
        return Response({'code': 200, 'msg': 'success', 'data': {industry: trend[industry]}})
    return Response({'code': 200, 'msg': 'success', 'data': trend})


@api_view(['GET'])
@permission_classes([AllowAny])
def industry_skill_demand(request):
    """各行业热门技能需求"""
    industry = request.GET.get('industry', '')
    from collections import Counter

    qs = Employment.objects.filter(is_active=True).exclude(skill='')
    if industry:
        qs = qs.filter(industry_category=industry)

    rows = qs.values('industry_category', 'skill')
    industry_skills = {}
    for r in rows:
        cat = r['industry_category'] or '未分类'
        if cat not in industry_skills:
            industry_skills[cat] = Counter()
        for s in str(r['skill']).split(','):
            s = s.strip()
            if s and len(s) < 50:
                industry_skills[cat][s] += 1

    result = {}
    for cat, counter in industry_skills.items():
        result[cat] = [{'name': k, 'value': v} for k, v in counter.most_common(20)]

    if industry and industry in result:
        return Response({'code': 200, 'msg': 'success', 'data': {industry: result[industry]}})
    return Response({'code': 200, 'msg': 'success', 'data': result})


@api_view(['GET'])
@permission_classes([AllowAny])
def city_industry_heatmap(request):
    """城市×行业交叉热力图数据"""
    rows = (
        Employment.objects.filter(is_active=True)
        .exclude(city='')
        .exclude(industry_category='')
        .values('city', 'industry_category')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
    )

    cities = set()
    industries = set()
    heat_data = []
    for r in rows:
        cities.add(r['city'])
        industries.add(r['industry_category'])
        heat_data.append({
            'city': r['city'],
            'industry': r['industry_category'],
            'count': r['count'],
            'avg_salary': round(float(r['avg_salary'] or 0), 0),
        })

    return Response({
        'code': 200, 'msg': 'success',
        'data': {
            'cities': sorted(cities),
            'industries': sorted(industries),
            'heatmap': heat_data,
        }
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def industry_keywords(request):
    """获取某行业的关键词列表"""
    category = request.GET.get('category', '')
    kw = get_category_keywords(category) if category else []
    return Response({'code': 200, 'msg': 'success', 'data': kw})
