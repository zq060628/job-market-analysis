"""
公司信息 API：列表、详情、行业筛选、统计、搜索建议
"""
import logging
from django.db.models import Q, Count, Avg
from django.core.cache import cache
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from .models import Company
from .serializers import CompanyListSerializer, CompanyDetailSerializer

logger = logging.getLogger(__name__)

CACHE_TTL = 300  # 5分钟缓存


def _get_company_job_stats():
    """
    批量获取所有公司的岗位数和均薪。
    使用 Employment 表聚合数据后 Python 侧匹配，避免逐条 icontains 查询。
    返回 {normalized_name: {'count': int, 'avg_salary': float}}
    """
    try:
        from apps.jobs.models import Employment
        # 一次查询聚合所有公司名及岗位数据
        rows = (
            Employment.objects
            .exclude(Q(company='') | Q(company__isnull=True))
            .values('company')
            .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        )
        stats = {}
        for r in rows:
            comp_name = (r['company'] or '').strip()
            if comp_name:
                stats[comp_name] = {
                    'count': r['count'],
                    'avg_salary': round(float(r['avg_salary'] or 0), 0),
                }
        return stats
    except Exception as e:
        logger.error(f"Failed to get company job stats: {e}")
        return {}


def _match_company_job_stats(company, job_stats):
    """
    为单个 Company 匹配岗位统计数据。
    匹配策略: 1) 精确匹配  2) normalized_name 包含匹配  3) name 包含匹配
    """
    name = company.name or ''
    norm = company.normalized_name or ''

    # 1. 精确匹配
    if name in job_stats:
        return job_stats[name]

    # 2. 用 normalized_name 查找
    if norm:
        for comp_name, stats in job_stats.items():
            if norm in comp_name or comp_name in norm:
                return stats

    # 3. 用 name 关键词在 job_stats 中搜索
    for comp_name, stats in job_stats.items():
        if name in comp_name or comp_name in name:
            return stats

    return {'count': 0, 'avg_salary': 0}


@api_view(['GET'])
@permission_classes([AllowAny])
def company_list(request):
    """
    公司列表 — 支持行业筛选、上市状态、关键词搜索、排序、分页
    参数:
        - industry: 行业名（classifier_industry 或原 industry）
        - is_listed: true/false
        - keyword: 搜索关键词（公司名、简称、股票代码、描述）
        - sort_by: name | job_count | avg_salary | founded_year (默认 sort_order)
        - page: 页码 (默认1)
        - limit: 每页条数 (默认12, 最大50)
    """
    try:
        page = int(request.GET.get('page', 1))
        limit = min(int(request.GET.get('limit', 12)), 50)
        offset = (page - 1) * limit
        industry = request.GET.get('industry', '')
        is_listed = request.GET.get('is_listed', '')
        keyword = request.GET.get('keyword', '')
        sort_by = request.GET.get('sort_by', 'sort_order')

        qs = Company.objects.all()

        # 行业筛选：同时匹配 industry 和 classifier_industry
        if industry:
            qs = qs.filter(Q(industry=industry) | Q(classifier_industry=industry))

        if is_listed:
            qs = qs.filter(is_listed=(is_listed.lower() == 'true'))

        if keyword:
            qs = qs.filter(
                Q(name__icontains=keyword) |
                Q(short_name__icontains=keyword) |
                Q(stock_code__icontains=keyword) |
                Q(description__icontains=keyword) |
                Q(normalized_name__icontains=keyword)
            )

        # 排序
        sort_map = {
            'name': 'name',
            'founded_year': '-founded_year',
            'sort_order': 'sort_order',
        }
        if sort_by in sort_map:
            qs = qs.order_by(sort_map[sort_by])
        else:
            qs = qs.order_by('sort_order', '-is_listed', 'name')

        total = qs.count()
        companies = list(qs[offset:offset + limit])

        # 批量获取岗位统计（始终获取，用于卡片展示）
        job_stats = _get_company_job_stats()

        # 为每个公司附加岗位数据
        enriched = []
        for co in companies:
            stats = _match_company_job_stats(co, job_stats) if job_stats else {'count': 0, 'avg_salary': 0}
            data = CompanyListSerializer(co).data
            data['open_positions_count'] = stats['count']
            data['avg_salary'] = stats['avg_salary']
            enriched.append(data)

        # 如果按岗位数/薪资排序，在 Python 侧排序
        if sort_by == 'job_count':
            enriched.sort(key=lambda x: x['open_positions_count'], reverse=True)
        elif sort_by == 'avg_salary':
            enriched.sort(key=lambda x: x['avg_salary'] or 0, reverse=True)

        return Response({
            'code': 200,
            'msg': 'success',
            'data': {
                'total': total,
                'page': page,
                'limit': limit,
                'items': enriched,
            }
        })
    except Exception as e:
        logger.exception(f"company_list error: {e}")
        return Response({'code': 500, 'msg': f'服务器错误: {str(e)}', 'data': None})


@api_view(['GET'])
@permission_classes([AllowAny])
def company_detail(request, company_id):
    """公司详情 — 含在招岗位"""
    try:
        company = Company.objects.get(pk=company_id)
    except Company.DoesNotExist:
        return Response({'code': 404, 'msg': '公司不存在', 'data': None})

    try:
        serializer = CompanyDetailSerializer(company)
        return Response({'code': 200, 'msg': 'success', 'data': serializer.data})
    except Exception as e:
        logger.exception(f"company_detail error: {e}")
        return Response({'code': 500, 'msg': f'服务器错误: {str(e)}', 'data': None})


@api_view(['GET'])
@permission_classes([AllowAny])
def company_industries(request):
    """行业筛选列表 — 返回所有行业及公司数量（5分钟缓存）"""
    cache_key = 'company_industries_list'
    cached = cache.get(cache_key)
    if cached is not None:
        return Response({'code': 200, 'msg': 'success (cached)', 'data': cached})

    try:
        rows = (
            Company.objects
            .values('industry')
            .annotate(count=Count('id'))
            .order_by('industry')
        )
        data = list(rows)
        cache.set(cache_key, data, CACHE_TTL)
        return Response({'code': 200, 'msg': 'success', 'data': data})
    except Exception as e:
        logger.exception(f"company_industries error: {e}")
        return Response({'code': 500, 'msg': f'服务器错误: {str(e)}', 'data': None})


@api_view(['GET'])
@permission_classes([AllowAny])
def company_stats(request):
    """
    公司模块 KPI 统计（5分钟缓存）。
    使用批量聚合替代逐条 icontains，O(n) 性能。
    """
    cache_key = 'company_stats_kpi'
    cached = cache.get(cache_key)
    if cached is not None:
        return Response({'code': 200, 'msg': 'success (cached)', 'data': cached})

    try:
        total_companies = Company.objects.count()
        listed_companies = Company.objects.filter(is_listed=True).count()
        total_industries = Company.objects.values('industry').distinct().count()

        # 批量获取岗位统计
        job_stats = _get_company_job_stats()

        # 匹配 Company 与 Employment 岗位数
        total_positions = 0
        matched_companies = set()
        companies = Company.objects.all()
        for co in companies:
            stats = _match_company_job_stats(co, job_stats)
            if stats['count'] > 0:
                total_positions += stats['count']
                matched_companies.add(co.name)

        data = {
            'total_companies': total_companies,
            'listed_companies': listed_companies,
            'total_industries': total_industries,
            'total_open_positions': total_positions,
            'companies_with_positions': len(matched_companies),
        }
        cache.set(cache_key, data, CACHE_TTL)
        return Response({'code': 200, 'msg': 'success', 'data': data})
    except Exception as e:
        logger.exception(f"company_stats error: {e}")
        return Response({'code': 500, 'msg': f'服务器错误: {str(e)}', 'data': None})


@api_view(['GET'])
@permission_classes([AllowAny])
def company_suggest(request):
    """
    搜索自动补全 — 轻量级，只返回 id + name + logo。
    用于前端搜索框输入联想。
    参数: q (搜索关键词)
    """
    q = request.GET.get('q', '').strip()
    if not q or len(q) < 1:
        return Response({'code': 200, 'msg': 'success', 'data': []})

    try:
        companies = Company.objects.filter(
            Q(name__icontains=q) |
            Q(short_name__icontains=q) |
            Q(normalized_name__icontains=q) |
            Q(stock_code__icontains=q)
        )[:10]

        data = [{
            'id': co.id,
            'name': co.name,
            'logo': co.logo.url if co.logo else None,
            'industry': co.industry,
            'is_listed': co.is_listed,
        } for co in companies]
        return Response({'code': 200, 'msg': 'success', 'data': data})
    except Exception as e:
        logger.exception(f"company_suggest error: {e}")
        return Response({'code': 500, 'msg': f'服务器错误: {str(e)}', 'data': None})
