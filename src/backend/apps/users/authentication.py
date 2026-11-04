"""
自定义 JWT 认证类 — 适配自定义 Users 模型
让 DRF 限速系统能区分匿名用户与已登录用户
"""
from rest_framework.authentication import BaseAuthentication
from rest_framework import exceptions
from .models import Users


class CustomJWTAuthentication(BaseAuthentication):
    """
    从 Authorization: Bearer <token> 解析 JWT，返回 (user, token) 元组。
    DRF 会自动将 request.user 设置为返回的 user，
    限速系统据此使用 UserRateThrottle(1000/hr) 而非 AnonRateThrottle(100/hr)。
    """
    keyword = 'Bearer'

    def authenticate(self, request):
        auth_header = request.headers.get('Authorization', '')
        if not auth_header.startswith(self.keyword):
            return None  # 不抛异常，让其他认证类处理

        token_str = auth_header[len(self.keyword):].strip()
        if not token_str:
            return None

        try:
            from rest_framework_simplejwt.tokens import AccessToken
            from rest_framework_simplejwt.exceptions import TokenError, InvalidToken
            validated = AccessToken(token_str)
            user_id = validated.get('user_id')
            if not user_id:
                raise exceptions.AuthenticationFailed('Token 中缺少 user_id')

            user = Users.objects.filter(id=user_id, is_active=True).first()
            if not user:
                raise exceptions.AuthenticationFailed('用户不存在或已禁用')

            return (user, token_str)
        except (TokenError, InvalidToken):
            raise exceptions.AuthenticationFailed('Token 无效或已过期')
        except exceptions.AuthenticationFailed:
            raise
        except Exception:
            return None

    def authenticate_header(self, request):
        return self.keyword
