"""
职鼠精 AI 助手 URL 路由
"""
from django.urls import path
from . import views

urlpatterns = [
    # 对话
    path('zhishujing/chat/', views.zhishujing_chat, name='zhishujing_chat'),

    # 会话管理
    path('zhishujing/sessions/', views.session_list, name='zhishujing_sessions'),
    path('zhishujing/sessions/<int:session_id>/', views.session_detail, name='zhishujing_session_detail'),
    path('zhishujing/sessions/<int:session_id>/update/', views.session_update, name='zhishujing_session_update'),
    path('zhishujing/sessions/<int:session_id>/delete/', views.session_delete, name='zhishujing_session_delete'),

    # 配置
    path('zhishujing/config/', views.zhishujing_config, name='zhishujing_config'),
    path('zhishujing/greeting/', views.zhishujing_greeting, name='zhishujing_greeting'),
]
