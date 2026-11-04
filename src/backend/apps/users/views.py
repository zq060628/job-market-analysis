"""
用户认证 API — 账号+密码登录，用户名为昵称
"""
from django.db.models import Count
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from .models import Users
from .serializers import (
    RegisterSerializer, LoginSerializer,
    ChangePasswordSerializer, UpdateProfileSerializer,
)


def _get_tokens_for_user(user):
    """为用户生成 JWT token"""
    refresh = RefreshToken.for_user(user)
    refresh['account'] = user.account
    refresh['username'] = user.username
    refresh['role'] = user.role
    return {
        'refresh': str(refresh),
        'access': str(refresh.access_token),
    }


def _get_user_from_request(request):
    """从 JWT token 或 session 获取当前用户"""
    import logging
    logger = logging.getLogger(__name__)

    # 1. 先尝试 JWT Authorization header
    auth_header = request.headers.get('Authorization', '')
    if auth_header.startswith('Bearer '):
        try:
            token = auth_header[7:]
            from rest_framework_simplejwt.tokens import AccessToken
            from rest_framework_simplejwt.exceptions import TokenError, InvalidToken
            validated = AccessToken(token)
            user_id = validated.get('user_id')
            if user_id:
                user = Users.objects.filter(id=user_id, is_active=True).first()
                if user:
                    return user
        except (TokenError, InvalidToken):
            logger.debug(f"JWT token validation failed")
        except Exception as e:
            logger.error(f"Unexpected error parsing JWT token: {e}")

    # 2. 回退到 session（仅当无 JWT header 时）
    user_id = request.session.get('user_id')
    if user_id:
        try:
            return Users.objects.get(id=user_id, is_active=True)
        except Users.DoesNotExist:
            return None
    return None


def _require_login(request):
    """检查是否已登录，返回用户或None"""
    user = _get_user_from_request(request)
    return user


def _require_admin(request):
    """检查是否为管理员，返回用户或None"""
    user = _require_login(request)
    if user and user.is_admin():
        return user
    return None


# ==================== 认证 API ====================

@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([ScopedRateThrottle])
def register(request):
    """用户注册 — 账号+密码，昵称可选（默认同账号）"""
    request.throttle_scope = 'auth_action'
    serializer = RegisterSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({'code': 400, 'msg': '参数错误', 'data': None})

    account = serializer.validated_data['account'].strip()
    password = serializer.validated_data['password'].strip()
    username = serializer.validated_data.get('username', '').strip()
    email = serializer.validated_data.get('email', '').strip()

    if not account or not password:
        return Response({'code': 400, 'msg': '账号和密码不能为空', 'data': None})
    if len(account) < 3:
        return Response({'code': 400, 'msg': '账号长度不能少于3位', 'data': None})
    if len(password) < 6:
        return Response({'code': 400, 'msg': '密码长度不能少于6位', 'data': None})
    if len(password) > 128:
        return Response({'code': 400, 'msg': '密码长度不能超过128位', 'data': None})

    if Users.objects.filter(account=account).exists():
        return Response({'code': 400, 'msg': '该账号已被注册', 'data': None})

    # 昵称默认同账号
    if not username:
        username = account

    user = Users.objects.create(
        account=account,
        username=username,
        email=email,
        role='user'
    )
    user.set_password(password)
    user.save()

    request.session['user_id'] = user.id
    request.session['account'] = user.account
    request.session['username'] = user.username
    request.session['role'] = user.role

    tokens = _get_tokens_for_user(user)

    return Response({
        'code': 200,
        'msg': '注册成功',
        'data': {
            'user': user.to_dict(),
            'tokens': tokens,
        }
    })


@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([ScopedRateThrottle])
def login(request):
    """用户登录 — 使用账号+密码"""
    request.throttle_scope = 'auth_action'
    serializer = LoginSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({'code': 400, 'msg': '参数错误', 'data': None})

    account = serializer.validated_data['account'].strip()
    password = serializer.validated_data['password'].strip()

    try:
        user = Users.objects.get(account=account, is_active=True)
    except Users.DoesNotExist:
        return Response({'code': 401, 'msg': '账号或密码错误', 'data': None})

    if not user.check_password(password):
        return Response({'code': 401, 'msg': '账号或密码错误', 'data': None})

    request.session['user_id'] = user.id
    request.session['account'] = user.account
    request.session['username'] = user.username
    request.session['role'] = user.role

    tokens = _get_tokens_for_user(user)

    return Response({
        'code': 200,
        'msg': '登录成功',
        'data': {
            'user': user.to_dict(),
            'tokens': tokens,
        }
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def token_refresh(request):
    """刷新 JWT access token"""
    refresh_token = request.data.get('refresh')
    if not refresh_token:
        return Response({'code': 400, 'msg': '缺少 refresh token', 'data': None})

    try:
        from rest_framework_simplejwt.tokens import RefreshToken
        from rest_framework_simplejwt.exceptions import TokenError, InvalidToken

        old_refresh = RefreshToken(refresh_token)
        user_id = old_refresh.get('user_id')
        if not user_id:
            return Response({'code': 400, 'msg': 'refresh token 无效', 'data': None})

        user = Users.objects.filter(id=user_id, is_active=True).first()
        if not user:
            return Response({'code': 401, 'msg': '用户不存在或已禁用', 'data': None})

        new_tokens = _get_tokens_for_user(user)
        return Response({
            'code': 200,
            'msg': 'token 刷新成功',
            'data': {'access': new_tokens['access']},
        })
    except (TokenError, InvalidToken):
        return Response({'code': 401, 'msg': 'refresh token 无效或已过期', 'data': None})


@api_view(['POST'])
def logout(request):
    """退出登录"""
    request.session.flush()
    return Response({'code': 200, 'msg': '已退出登录', 'data': None})


@api_view(['GET'])
def user_info(request):
    """获取当前登录用户信息"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    return Response({
        'code': 200,
        'msg': 'success',
        'data': user.to_dict(),
    })


# ==================== 个人中心 API ====================

@api_view(['GET'])
@permission_classes([AllowAny])
def check_account(request):
    """检查账号是否已被占用（注册时实时查重）"""
    account = request.GET.get('account', '').strip()
    if not account:
        return Response({'code': 400, 'msg': '账号不能为空', 'data': None})

    exists = Users.objects.filter(account=account).exists()
    return Response({
        'code': 200,
        'msg': 'success',
        'data': {'available': not exists},
    })


@api_view(['POST'])
def change_password(request):
    """修改密码"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    serializer = ChangePasswordSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({'code': 400, 'msg': '参数错误', 'data': None})

    old_pwd = serializer.validated_data['old_password']
    new_pwd = serializer.validated_data['new_password']

    if not user.check_password(old_pwd):
        return Response({'code': 400, 'msg': '原密码错误', 'data': None})

    if len(new_pwd) < 6:
        return Response({'code': 400, 'msg': '新密码长度不能少于6位', 'data': None})

    user.set_password(new_pwd)
    user.save()

    return Response({'code': 200, 'msg': '密码修改成功', 'data': None})


@api_view(['POST'])
def update_profile(request):
    """更新个人信息 — 仅允许修改昵称、邮箱、手机号"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    serializer = UpdateProfileSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({'code': 400, 'msg': '参数错误', 'data': None})

    updated = False

    if 'username' in serializer.validated_data:
        user.username = serializer.validated_data['username'].strip()
        updated = True

    if 'email' in serializer.validated_data:
        user.email = serializer.validated_data['email'].strip()
        updated = True

    if 'phone' in serializer.validated_data:
        user.phone = serializer.validated_data['phone'].strip()
        updated = True

    if updated:
        user.save()

    return Response({
        'code': 200,
        'msg': '更新成功',
        'data': user.to_dict(),
    })


# ==================== 管理员 API ====================

@api_view(['GET'])
def admin_stats(request):
    """管理员 — 系统概览统计"""
    admin = _require_admin(request)
    if not admin:
        return Response({'code': 403, 'msg': '需要管理员权限', 'data': None})

    total_users = Users.objects.count()
    admin_count = Users.objects.filter(role='admin').count()
    from apps.jobs.models import Employment
    total_jobs = Employment.objects.count()
    total_cities = Employment.objects.exclude(city='').values('city').distinct().count()

    return Response({
        'code': 200,
        'msg': 'success',
        'data': {
            'total_users': total_users,
            'admin_count': admin_count,
            'total_jobs': total_jobs,
            'total_cities': total_cities,
        }
    })


@api_view(['GET'])
def admin_user_list(request):
    """管理员 — 用户列表"""
    admin = _require_admin(request)
    if not admin:
        return Response({'code': 403, 'msg': '需要管理员权限', 'data': None})

    try: page = int(request.GET.get('page', 1))
    except (ValueError, TypeError): page = 1
    try: limit = min(int(request.GET.get('limit', 20)), 100)
    except (ValueError, TypeError): limit = 20
    offset = (page - 1) * limit

    users = Users.objects.all().order_by('-created_at')
    total = users.count()
    items = [u.to_dict() for u in users[offset:offset + limit]]

    return Response({
        'code': 200,
        'msg': 'success',
        'data': {'total': total, 'page': page, 'limit': limit, 'items': items}
    })


@api_view(['POST'])
def admin_toggle_user(request):
    """管理员 — 启用/禁用用户"""
    admin = _require_admin(request)
    if not admin:
        return Response({'code': 403, 'msg': '需要管理员权限', 'data': None})

    user_id = request.data.get('user_id')
    if not user_id:
        return Response({'code': 400, 'msg': '缺少user_id', 'data': None})

    try:
        target = Users.objects.get(id=user_id)
    except Users.DoesNotExist:
        return Response({'code': 404, 'msg': '用户不存在', 'data': None})

    if target.id == admin.id:
        return Response({'code': 400, 'msg': '不能操作自己', 'data': None})

    target.is_active = not target.is_active
    target.save()

    return Response({
        'code': 200,
        'msg': f'用户已{"启用" if target.is_active else "禁用"}',
        'data': target.to_dict(),
    })
