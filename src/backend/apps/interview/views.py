"""
面试 API 端点 — REST 接口
创建会话、历史列表、详情、删除、WS Token
"""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from apps.users.views import _require_login
from .models import InterviewSession
from .serializers import CreateSessionSerializer


@api_view(['POST'])
def create_session(request):
    """创建新的面试会话"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    serializer = CreateSessionSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({'code': 400, 'msg': '请填写应聘岗位', 'data': None})

    session = InterviewSession.objects.create(
        user=user,
        position=serializer.validated_data['position'],
        industry=serializer.validated_data.get('industry', ''),
        difficulty=serializer.validated_data.get('difficulty', 'medium'),
        status='pending',
    )

    return Response({
        'code': 200,
        'msg': '面试会话已创建',
        'data': session.to_dict(),
    })


@api_view(['GET'])
def session_list(request):
    """获取用户的面试历史列表（分页）"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    try:
        page = int(request.GET.get('page', 1))
        limit = int(request.GET.get('limit', 10))
    except ValueError:
        return Response({'code': 400, 'msg': '分页参数格式错误', 'data': None})
    page = max(page, 1)
    limit = min(max(limit, 1), 50)
    offset = (page - 1) * limit

    qs = InterviewSession.objects.filter(user=user).order_by('-created_at')
    total = qs.count()
    items = [s.to_dict() for s in qs[offset:offset + limit]]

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


@api_view(['GET'])
def session_detail(request, session_id):
    """获取单次面试详情（含评估报告）"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    try:
        session = InterviewSession.objects.get(id=session_id, user=user)
    except InterviewSession.DoesNotExist:
        return Response({'code': 404, 'msg': '面试记录不存在', 'data': None})

    return Response({
        'code': 200,
        'msg': 'success',
        'data': session.to_dict(),
    })


@api_view(['POST', 'DELETE'])
def delete_session(request, session_id):
    """删除面试记录"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    try:
        session = InterviewSession.objects.get(id=session_id, user=user)
    except InterviewSession.DoesNotExist:
        return Response({'code': 404, 'msg': '面试记录不存在', 'data': None})

    session.delete()
    return Response({'code': 200, 'msg': '删除成功', 'data': None})


@api_view(['GET'])
def get_ws_token(request, session_id):
    """获取 WebSocket 连接的 JWT token"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    # 验证会话属于当前用户
    try:
        session = InterviewSession.objects.get(id=session_id, user=user)
    except InterviewSession.DoesNotExist:
        return Response({'code': 404, 'msg': '面试记录不存在', 'data': None})

    # 拒绝已完成或已中断的会话
    if session.status in ('completed', 'aborted'):
        return Response({'code': 400, 'msg': '该面试已结束，无法重新连接', 'data': None})

    # 生成短期 JWT token（用于 WS 认证，5分钟有效）
    from datetime import timedelta
    from rest_framework_simplejwt.tokens import AccessToken
    token = AccessToken()
    token.set_exp(lifetime=timedelta(minutes=5))
    token['user_id'] = user.id
    token['session_id'] = session.id

    return Response({
        'code': 200,
        'msg': 'success',
        'data': {
            'token': str(token),
            'session_id': session.id,
            'ws_url': f'/ws/interview/{session.id}/?token={str(token)}',
        }
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def interview_config(request):
    """获取面试配置选项"""
    from .prompts import DIFFICULTY_CONFIG
    return Response({
        'code': 200,
        'msg': 'success',
        'data': {
            'difficulties': [
                {'value': k, 'label': v['description'], 'question_count': v['question_count']}
                for k, v in DIFFICULTY_CONFIG.items()
            ],
            'industries': [
                'IT互联网', '金融', '制造', '医疗', '教育', '零售',
                '房地产', '物流', '能源', '传媒', '餐饮旅游', '政府科研', '其他'
            ],
        }
    })
