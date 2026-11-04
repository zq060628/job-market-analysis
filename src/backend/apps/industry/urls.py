"""
行业模块路由
"""
from django.urls import path
from . import views

urlpatterns = [
    path('industry-categories', views.industry_categories, name='industry_categories'),
    path('industry-stats', views.industry_stats, name='industry_stats'),
    path('industry-salary-ranking', views.industry_salary_ranking, name='industry_salary_ranking'),
    path('industry-trend', views.industry_trend, name='industry_trend'),
    path('industry-skill-demand', views.industry_skill_demand, name='industry_skill_demand'),
    path('city-industry-heatmap', views.city_industry_heatmap, name='city_industry_heatmap'),
    path('industry-keywords', views.industry_keywords, name='industry_keywords'),
]
