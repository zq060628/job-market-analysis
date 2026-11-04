"""
公司信息 Admin 管理
"""
from django.contrib import admin
from .models import Company


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ['name', 'short_name', 'industry', 'is_listed', 'headquarters', 'sort_order']
    list_filter = ['industry', 'is_listed', 'headquarters']
    search_fields = ['name', 'short_name', 'stock_code', 'description']
    prepopulated_fields = {'slug': ('name',)}
    list_editable = ['sort_order', 'is_listed']
    fieldsets = (
        ('基本信息', {
            'fields': ('name', 'slug', 'short_name', 'logo', 'industry', 'headquarters')
        }),
        ('公司详情', {
            'fields': ('description', 'founded_year', 'employee_count', 'website', 'tags')
        }),
        ('上市信息', {
            'fields': ('is_listed', 'stock_code', 'stock_market')
        }),
        ('排序', {
            'fields': ('sort_order',)
        }),
    )
