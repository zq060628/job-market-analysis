"""
页面视图 — 渲染 HTML 模板
"""
from django.shortcuts import render, redirect


def cover_page(request):
    """封面页 — 系统入口（无需登录）"""
    return render(request, 'cover.html')


def login_page(request):
    """登录/注册页面"""
    return render(request, 'login.html')


def index_page(request):
    """工作台 — 数据查询与浏览"""
    return render(request, 'index.html')


def dashboard_page(request):
    """数据可视化仪表盘"""
    return render(request, 'dashboard.html')


def predict_page(request):
    """AI 薪资预测页面"""
    return render(request, 'predict.html')


def profile_page(request):
    """个人中心"""
    return render(request, 'profile.html')


def resume_page(request):
    """简历优化"""
    return render(request, 'resume.html')


def enterprise_recommend_page(request):
    """智能企业推荐"""
    return render(request, 'enterprise_recommend.html')


def companies_page(request):
    """知名企业库"""
    return render(request, 'companies.html')


def admin_panel_page(request):
    """管理员后台"""
    return render(request, 'admin_panel.html')


def interview_page(request):
    """AI 模拟视频面试"""
    return render(request, 'interview.html')


def zhishujing_page(request):
    """职鼠精 AI 助手"""
    return render(request, 'zhishujing.html')


def job_risk_page(request):
    """AI职业风险雷达 — 岗位替代风险评估"""
    return render(request, 'job_risk.html')
