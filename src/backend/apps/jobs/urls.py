"""
招聘数据路由
"""
from django.urls import path
from . import views

urlpatterns = [
    path('jobs', views.job_list, name='job_list'),
    path('city-list', views.city_list, name='city_list'),
    path('type-list', views.type_list, name='type_list'),
]
