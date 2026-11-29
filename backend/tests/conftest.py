"""Pytest fixtures for water-eco-desk testing."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))


def _fresh_app():
    """创建完全新鲜的 FastAPI app 用于测试。"""
    import importlib

    # 先从sys.modules中移除app相关模块
    for mod_name in list(sys.modules):
        if mod_name.startswith("app."):
            del sys.modules[mod_name]

    # 重新导入
    import app.seed
    import app.store
    import app.services.base
    import app.services.water_body
    import app.services.sample_point
    import app.services.water_quality
    import app.services.alert_rule
    import app.services.alert_event
    import app.services.pollution_src
    import app.services.discharge_rec
    import app.services.rectify_order
    import app.services.rectify_prog
    import app.services.eco_restore
    import app.services.restore_check
    import app.services.river_patrol
    import app.services.monitor_stn
    import app.services.algae_ctrl
    import app.services.sediment
    import app.services.wetland
    import app.services.justice_case
    import app.services.public_report
    import app.wetland_domain
    import app.services
    import app.routers.resource
    import app.routers.business
    import app.routers.wetland_mgmt
    import app.routers
    import app.main
    from fastapi.testclient import TestClient

    return TestClient(app.main.app)


@pytest.fixture(scope="function")
def store():
    """每个测试获取干净的store。"""
    import importlib
    for mod_name in list(sys.modules):
        if mod_name.startswith("app."):
            del sys.modules[mod_name]
    import app.seed
    import app.store
    return app.store.store


@pytest.fixture(scope="function")
def engine(store):
    """获取business engine（使用与store相同的模块状态）。"""
    import app.business_engine
    return app.business_engine


@pytest.fixture(scope="function")
def client(store):
    """FastAPI测试客户端。"""
    return _fresh_app()