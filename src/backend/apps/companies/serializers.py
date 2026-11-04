"""
公司信息序列化器
"""
from rest_framework import serializers
from .models import Company


class CompanyListSerializer(serializers.ModelSerializer):
    """公司列表序列化器（精简字段 + 岗位统计由视图注入）"""
    description_snippet = serializers.SerializerMethodField()

    class Meta:
        model = Company
        fields = [
            'id', 'name', 'slug', 'logo', 'short_name', 'industry',
            'classifier_industry', 'headquarters', 'is_listed', 'stock_code',
            'stock_market', 'employee_count', 'tags', 'sort_order',
            'founded_year', 'description_snippet',
        ]

    def get_description_snippet(self, obj):
        """截取公司介绍前120字作为预览"""
        desc = obj.description or ''
        if len(desc) > 120:
            return desc[:120] + '...'
        return desc


class CompanyDetailSerializer(serializers.ModelSerializer):
    """公司详情序列化器（完整字段 + 在招岗位）"""
    open_positions_count = serializers.SerializerMethodField()
    open_positions = serializers.SerializerMethodField()
    description_snippet = serializers.SerializerMethodField()

    class Meta:
        model = Company
        fields = [
            'id', 'name', 'slug', 'logo', 'short_name', 'industry',
            'classifier_industry', 'description', 'description_snippet',
            'founded_year', 'headquarters', 'employee_count',
            'is_listed', 'stock_code', 'stock_market', 'website',
            'tags', 'sort_order', 'normalized_name',
            'open_positions_count', 'open_positions',
            'created_at', 'updated_at',
        ]

    def get_description_snippet(self, obj):
        desc = obj.description or ''
        if len(desc) > 200:
            return desc[:200] + '...'
        return desc

    def get_open_positions_count(self, obj):
        """获取该公司在 employment 表中的在招岗位数量（使用多策略匹配）"""
        try:
            from apps.jobs.models import Employment
            return self._match_company_jobs(obj).count()
        except Exception:
            return 0

    def get_open_positions(self, obj):
        """获取代表性在招岗位（最多6个，按薪资降序）"""
        try:
            jobs = self._match_company_jobs(obj)
            jobs = jobs.exclude(avg_salary__isnull=True).order_by('-avg_salary')[:6]
            return [{
                'id': j.id,
                'name': j.name,
                'city': j.city,
                'avg_salary': float(j.avg_salary) if j.avg_salary else None,
                'education': j.education,
                'experience': j.experience,
            } for j in jobs]
        except Exception:
            return []

    def _match_company_jobs(self, obj):
        """多策略匹配公司岗位"""
        from apps.jobs.models import Employment
        from django.db.models import Q

        conditions = Q(company__icontains=obj.name)
        if obj.normalized_name:
            conditions |= Q(company__icontains=obj.normalized_name)
        if obj.short_name:
            conditions |= Q(company__icontains=obj.short_name)

        return Employment.objects.filter(conditions)
