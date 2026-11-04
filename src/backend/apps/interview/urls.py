"""
面试 API 路由
"""
from django.urls import path
from . import views

urlpatterns = [
    path('interview/create', views.create_session, name='interview_create'),
    path('interview/list', views.session_list, name='interview_list'),
    path('interview/detail/<int:session_id>', views.session_detail, name='interview_detail'),
    path('interview/delete/<int:session_id>', views.delete_session, name='interview_delete'),
    path('interview/ws-token/<int:session_id>', views.get_ws_token, name='interview_ws_token'),
    path('interview/config', views.interview_config, name='interview_config'),
]
