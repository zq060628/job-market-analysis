"""
行业分类管理 Django Admin
"""
from django.contrib import admin
from .models import IndustryCategory, IndustrySubCategory


class IndustrySubCategoryInline(admin.TabularInline):
    model = IndustrySubCategory
    extra = 1
    fields = ('name', 'sort_order', 'is_active')


@admin.register(IndustryCategory)
class IndustryCategoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'code', 'name', 'sort_order', 'is_active')
    list_editable = ('sort_order', 'is_active')
    search_fields = ('name', 'code')
    ordering = ('sort_order',)
    inlines = [IndustrySubCategoryInline]


@admin.register(IndustrySubCategory)
class IndustrySubCategoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'parent', 'name', 'sort_order', 'is_active')
    list_filter = ('parent',)
    search_fields = ('name',)
    ordering = ('parent__sort_order', 'sort_order')
