"""
面试 API 请求校验
"""
from rest_framework import serializers


class CreateSessionSerializer(serializers.Serializer):
    """创建面试会话"""
    position = serializers.CharField(required=True, max_length=255)
    industry = serializers.CharField(required=False, max_length=100, allow_blank=True, default='')
    difficulty = serializers.ChoiceField(
        required=False, choices=['easy', 'medium', 'hard'], default='medium'
    )
