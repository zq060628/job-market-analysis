"""
简历模块序列化器
"""
from rest_framework import serializers


class ResumeUploadSerializer(serializers.Serializer):
    """上传简历的请求校验"""
    file = serializers.FileField(required=True)
