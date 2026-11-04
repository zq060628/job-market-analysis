"""
公司信息模块路由
"""
from django.urls import path
from . import views

urlpatterns = [
    path('companies', views.company_list, name='company_list'),
    path('companies/<int:company_id>', views.company_detail, name='company_detail'),
    path('company-industries', views.company_industries, name='company_industries'),
    path('company-stats', views.company_stats, name='company_stats'),
    path('company-suggest', views.company_suggest, name='company_suggest'),
]
