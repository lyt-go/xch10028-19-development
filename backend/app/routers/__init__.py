"""业务路由汇总：层位关系定位等专用路由在前，通用资源路由在后。"""
from __future__ import annotations

from app.routers import resource, stratum_positioning

# 专用路由前缀与 /api/{module} 不重叠，且需在通用资源路由之前注册。
ROUTERS = [stratum_positioning, resource]
