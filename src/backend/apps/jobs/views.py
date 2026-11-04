"""
招聘数据 API：岗位列表、搜索、城市列表
"""
from django.db.models import Count, Avg, Q
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from .models import Employment


@api_view(['GET'])
@permission_classes([AllowAny])
def job_list(request):
    """分页查询岗位列表 — 支持多维度筛选"""
    try: page = int(request.GET.get('page', 1))
    except (ValueError, TypeError): page = 1
    try: limit = min(int(request.GET.get('limit', 20)), 100)
    except (ValueError, TypeError): limit = 20
    offset = (page - 1) * limit
    keyword = request.GET.get('keyword', '')
    city = request.GET.get('city', '')
    jtype = request.GET.get('type', '')
    education = request.GET.get('education', '')
    experience = request.GET.get('experience', '')
    salary_min = request.GET.get('salary_min', '')
    salary_max = request.GET.get('salary_max', '')
    industry = request.GET.get('industry', '')

    qs = Employment.objects.filter(is_active=True)
    if keyword:
        qs = qs.filter(Q(name__icontains=keyword) | Q(company__icontains=keyword))
    if city:
        qs = qs.filter(city=city)
    if jtype:
        qs = qs.filter(type=jtype)
    if education:
        qs = qs.filter(education=education)
    if experience:
        qs = qs.filter(experience=experience)
    if salary_min:
        try: qs = qs.filter(avg_salary__gte=float(salary_min))
        except (ValueError, TypeError): pass
    if salary_max:
        try: qs = qs.filter(avg_salary__lte=float(salary_max))
        except (ValueError, TypeError): pass
    if industry:
        qs = qs.filter(industry_category=industry)

    total = qs.count()
    items = list(
        qs.values('id', 'name', 'company', 'city', 'avg_salary', 'education', 'experience', 'type', 'industry_category')
        .order_by('-avg_salary')[offset:offset + limit]
    )

    return Response({
        'code': 200,
        'msg': 'success',
        'data': {'total': total, 'page': page, 'limit': limit, 'items': items}
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def city_list(request):
    """城市列表（含岗位数量）"""
    rows = (
        Employment.objects.filter(is_active=True)
        .exclude(city='')
        .values('city')
        .annotate(count=Count('id'))
        .order_by('-count')
    )
    return Response({'code': 200, 'msg': 'success', 'data': list(rows)})


@api_view(['GET'])
@permission_classes([AllowAny])
def type_list(request):
    """岗位类型列表"""
    rows = (
        Employment.objects.filter(is_active=True)
        .exclude(type='')
        .values('type')
        .annotate(count=Count('id'))
        .order_by('-count')
    )
    return Response({'code': 200, 'msg': 'success', 'data': list(rows)})
