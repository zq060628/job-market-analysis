"""
用户模块序列化器 — 账号+密码登录，用户名为昵称
"""
from rest_framework import serializers


class RegisterSerializer(serializers.Serializer):
    account = serializers.CharField(required=True, max_length=255)
    password = serializers.CharField(required=True, max_length=255)
    username = serializers.CharField(required=False, max_length=255, allow_blank=True, default='')
    email = serializers.EmailField(required=False, allow_blank=True, default='')


class LoginSerializer(serializers.Serializer):
    account = serializers.CharField(required=True, max_length=255)
    password = serializers.CharField(required=True, max_length=255)


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(required=True, max_length=255)
    new_password = serializers.CharField(required=True, max_length=255)


class UpdateProfileSerializer(serializers.Serializer):
    username = serializers.CharField(required=False, max_length=255, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(required=False, max_length=20, allow_blank=True)
