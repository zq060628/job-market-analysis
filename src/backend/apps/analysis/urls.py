"""
分析模块路由
"""
from django.urls import path
from . import views

urlpatterns = [
    path('stats', views.stats, name='stats'),
    path('hot-cities', views.hot_cities, name='hot_cities'),
    path('province-stats', views.province_stats, name='province_stats'),
    path('salary-by-city', views.salary_by_city, name='salary_by_city'),
    path('salary-by-job', views.salary_by_job, name='salary_by_job'),
    path('job-count-by-type', views.job_count_by_type, name='job_count_by_type'),
    path('salary-by-education', views.salary_by_education, name='salary_by_education'),
    path('salary-by-experience', views.salary_by_experience, name='salary_by_experience'),
    path('company-scale', views.company_scale, name='company_scale'),
    path('top-skills', views.top_skills, name='top_skills'),
    path('skill-wordcloud', views.skill_wordcloud, name='skill_wordcloud'),
    path('hot-industries', views.hot_industries, name='hot_industries'),
    path('welfare-wordcloud', views.welfare_wordcloud, name='welfare_wordcloud'),
    # 行业×交叉分析
    path('industry-salary-by-city', views.industry_salary_by_city, name='industry_salary_by_city'),
    path('industry-education-stats', views.industry_education_stats, name='industry_education_stats'),
    path('industry-experience-stats', views.industry_experience_stats, name='industry_experience_stats'),
    # 新增多维分析
    path('salary-distribution', views.salary_distribution, name='salary_distribution'),
    path('education-demand-ratio', views.education_demand_ratio, name='education_demand_ratio'),
    path('job-type-bubble', views.job_type_bubble, name='job_type_bubble'),
    path('experience-demand-pie', views.experience_demand_pie, name='experience_demand_pie'),
    path('skill-salary-premium', views.skill_salary_premium, name='skill_salary_premium'),
    # 高级图表
    path('industry-job-sunburst', views.industry_job_sunburst, name='industry_job_sunburst'),
    path('city-radar', views.city_radar, name='city_radar'),
    path('city-education-heatmap', views.city_education_heatmap, name='city_education_heatmap'),
    # 聚合端点：单请求获取所有 dashboard 数据
    path('dashboard-data', views.dashboard_data, name='dashboard_data'),
]
