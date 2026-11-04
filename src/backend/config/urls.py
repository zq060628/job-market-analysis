"""
Django 根路由配置
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from . import page_views

urlpatterns = [
    # Django admin
    path('admin/', admin.site.urls),

    # 页面路由
    path('', page_views.cover_page, name='cover'),
    path('login/', page_views.login_page, name='login'),
    path('workspace/', page_views.index_page, name='workspace'),
    path('dashboard/', page_views.dashboard_page, name='dashboard'),
    path('predict/', page_views.predict_page, name='predict'),
    path('profile/', page_views.profile_page, name='profile'),
    path('resume/', page_views.resume_page, name='resume'),
    path('enterprise-recommend/', page_views.enterprise_recommend_page, name='enterprise_recommend'),
    path('admin-panel/', page_views.admin_panel_page, name='admin_panel'),

    # API 路由
    path('api/', include('apps.users.urls')),
    path('api/', include('apps.jobs.urls')),
    path('api/', include('apps.analysis.urls')),
    path('api/', include('apps.predict.urls')),
    path('api/', include('apps.industry.urls')),
    path('api/', include('apps.recommend.urls')),
    path('api/', include('apps.resume.urls')),
    path('api/', include('apps.companies.urls')),
    path('api/', include('apps.interview.urls')),
    path('api/', include('apps.zhishujing.urls')),
    path('api/', include('apps.jobrisk.urls')),
    # 页面路由
    path('companies/', page_views.companies_page, name='companies'),
    path('interview/', page_views.interview_page, name='interview'),
    path('zhishujing/', page_views.zhishujing_page, name='zhishujing'),
    path('job-risk/', page_views.job_risk_page, name='job_risk'),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
