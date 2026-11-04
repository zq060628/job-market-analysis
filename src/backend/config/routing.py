"""
WebSocket 根路由 — 汇总各 app 的 WebSocket 路由
"""
from apps.interview.routing import websocket_urlpatterns as interview_ws

websocket_urlpatterns = interview_ws
