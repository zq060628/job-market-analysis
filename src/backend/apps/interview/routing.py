"""
WebSocket 路由 — Channels
"""
from django.urls import path
from . import consumers

websocket_urlpatterns = [
    path('ws/interview/<int:session_id>/', consumers.InterviewConsumer.as_asgi()),
]
