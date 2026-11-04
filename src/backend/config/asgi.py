"""
ASGI 入口 — 支持 HTTP (Django) + WebSocket (Channels)
与 config/wsgi.py 共存，启动时使用 daphne
静态文件由 WhiteNoise 中间件处理（config/settings.py MIDDLEWARE）
"""
import os

# 必须在导入 Django 模块之前设置
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django
django.setup()

from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from config.routing import websocket_urlpatterns

application = ProtocolTypeRouter({
    "http": get_asgi_application(),
    "websocket": URLRouter(websocket_urlpatterns),
})
