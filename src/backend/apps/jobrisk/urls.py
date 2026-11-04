"""
AI职业风险雷达 API 路由
"""
from django.urls import path
from . import views

urlpatterns = [
    path('job-risk/analyze/', views.analyze_job_risk, name='job_risk_analyze'),
    path('job-risk/compare/', views.compare_jobs, name='job_risk_compare'),
    path('job-risk/transition/', views.recommend_transition, name='job_risk_transition'),
    path('job-risk/history/', views.analysis_history, name='job_risk_history'),
]
