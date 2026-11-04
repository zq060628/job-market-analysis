"""
统一 API 响应格式
"""
from rest_framework.response import Response
from rest_framework import status


def success(data=None, msg='success'):
    """成功响应"""
    return Response({
        'code': 200,
        'msg': msg,
        'data': data,
    }, status=status.HTTP_200_OK)


def fail(msg='error', code=400, http_status=None):
    """失败响应"""
    return Response({
        'code': code,
        'msg': msg,
        'data': None,
    }, status=http_status or code)


def paginated(total, page, limit, items):
    """分页响应"""
    return Response({
        'code': 200,
        'msg': 'success',
        'data': {
            'total': total,
            'page': page,
            'limit': limit,
            'items': items,
        },
    }, status=status.HTTP_200_OK)
