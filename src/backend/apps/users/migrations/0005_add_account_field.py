# Generated migration: add account field, demote username to nickname

from django.db import migrations, models


def populate_account(apps, schema_editor):
    """将现有用户的 username 复制到 account"""
    Users = apps.get_model('users', 'Users')
    for user in Users.objects.all():
        if not user.account:
            user.account = user.username
            user.save(update_fields=['account'])


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0004_add_phone_field'),
    ]

    operations = [
        # 1. 新增 account 字段（先允许为空）
        migrations.AddField(
            model_name='users',
            name='account',
            field=models.CharField(max_length=255, null=True, blank=True, unique=True, verbose_name='登录账号'),
        ),
        # 2. 将现有 username 值复制到 account
        migrations.RunPython(populate_account, reverse_code=migrations.RunPython.noop),
        # 3. account 改为非空
        migrations.AlterField(
            model_name='users',
            name='account',
            field=models.CharField(max_length=255, unique=True, verbose_name='登录账号'),
        ),
        # 4. username 移除唯一约束（降为昵称）
        migrations.AlterField(
            model_name='users',
            name='username',
            field=models.CharField(max_length=255, verbose_name='昵称'),
        ),
    ]
