"""业务路由汇总：专用业务路由先于通用资源路由注册，避免动态路径冲突。"""
from __future__ import annotations

from app.routers import business, resource, wetland_mgmt

ROUTERS = [business, wetland_mgmt, resource]
