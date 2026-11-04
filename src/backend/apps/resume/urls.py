"""
简历模块路由
"""
from django.urls import path
from . import views

urlpatterns = [
    path('resume/upload', views.resume_upload, name='resume_upload'),
    path('resume/list', views.resume_list, name='resume_list'),
    path('resume/detail/<int:resume_id>', views.resume_detail, name='resume_detail'),
    path('resume/delete/<int:resume_id>', views.resume_delete, name='resume_delete'),
]
