"""
推荐模块路由
"""
from django.urls import path
from . import views

urlpatterns = [
    path('recommend/jobs', views.recommend_jobs, name='recommend_jobs'),
    path('recommend/similar', views.similar_jobs, name='similar_jobs'),
    path('recommend/hot-by-industry', views.hot_jobs_by_industry, name='hot_jobs_by_industry'),
    path('recommend/enterprises', views.recommend_enterprises, name='recommend_enterprises'),
]
