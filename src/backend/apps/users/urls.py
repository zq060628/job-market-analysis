"""
用户模块路由 — 账号+密码登录
"""
from django.urls import path
from . import views

urlpatterns = [
    # 认证
    path('register', views.register, name='register'),
    path('login', views.login, name='login'),
    path('logout', views.logout, name='logout'),
    path('token/refresh', views.token_refresh, name='token_refresh'),
    path('user/info', views.user_info, name='user_info'),

    # 个人中心
    path('user/check-account', views.check_account, name='check_account'),
    path('user/change-password', views.change_password, name='change_password'),
    path('user/update-profile', views.update_profile, name='update_profile'),

    # 管理员
    path('admin/stats', views.admin_stats, name='admin_stats'),
    path('admin/users', views.admin_user_list, name='admin_user_list'),
    path('admin/toggle-user', views.admin_toggle_user, name='admin_toggle_user'),
]
