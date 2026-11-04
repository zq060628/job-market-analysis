"""
预测模块路由 v2
"""
from django.urls import path
from . import views

urlpatterns = [
    # v2 主接口（推荐）
    path('predict/smart', views.predict_smart, name='predict_smart'),

    # 兼容旧接口
    path('predict', views.predict_salary, name='predict_salary'),
    path('predict/fast', views.predict_fast, name='predict_fast'),

    # 模型信息
    path('feature-importance', views.feature_importance, name='feature_importance'),
]
