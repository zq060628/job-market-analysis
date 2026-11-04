"""
用户模型 — 增强版：密码哈希、角色、邮箱
"""
from django.db import models
from django.contrib.auth.hashers import make_password, check_password
from datetime import datetime


class Users(models.Model):
    """用户表 — 支持普通用户和管理员"""
    ROLE_CHOICES = (
        ('user', '普通用户'),
        ('admin', '管理员'),
    )

    id = models.BigAutoField(primary_key=True)
    account = models.CharField(max_length=255, unique=True, verbose_name='登录账号')
    password = models.CharField(max_length=255, verbose_name='密码（哈希）')
    username = models.CharField(max_length=255, verbose_name='昵称')
    email = models.EmailField(max_length=255, blank=True, default='', verbose_name='邮箱')
    phone = models.CharField(max_length=20, blank=True, default='', verbose_name='手机号')
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='user', verbose_name='角色')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='注册时间')
    is_active = models.BooleanField(default=True, verbose_name='是否启用')

    class Meta:
        db_table = 'users'
        verbose_name = '用户'
        verbose_name_plural = verbose_name

    def __str__(self):
        return f"{self.account} ({self.get_role_display()})"

    def set_password(self, raw_password):
        """密码哈希存储"""
        self.password = make_password(raw_password)
        self._password_changed = True

    def check_password(self, raw_password):
        """验证密码"""
        return check_password(raw_password, self.password)

    def save(self, *args, **kwargs):
        """保存前确保密码已哈希（防止 model.objects.create(password='plaintext') 绕过哈希）"""
        # 如果是新对象或密码字段被直接赋值但未调用 set_password
        if self.pk is None:
            # 新创建的实例，检查密码是否已是哈希格式
            if self.password and not self.password.startswith(('pbkdf2_sha256$', 'bcrypt$', 'argon2')):
                self.set_password(self.password)
        else:
            # 更新的实例，检查是否有 _password_changed 标记
            if not getattr(self, '_password_changed', False):
                # 密码可能被直接修改了，检查是否需要重新哈希
                if self.password and not self.password.startswith(('pbkdf2_sha256$', 'bcrypt$', 'argon2')):
                    # 不能确定是用户故意设置明文还是脏数据，保守处理：哈希它
                    self.set_password(self.password)
        super().save(*args, **kwargs)

    def is_admin(self):
        return self.role == 'admin'

    @property
    def is_authenticated(self):
        """DRF 限速系统需要此属性判断是否已认证"""
        return True

    @property
    def is_anonymous(self):
        """DRF 限速系统需要此属性"""
        return False

    def to_dict(self):
        return {
            'user_id': self.id,
            'account': self.account,
            'username': self.username,
            'email': self.email,
            'phone': self.phone,
            'role': self.role,
            'role_display': self.get_role_display(),
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else '',
            'is_active': self.is_active,
        }
