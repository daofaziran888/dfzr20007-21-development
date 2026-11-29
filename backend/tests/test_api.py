"""Tests for REST API endpoints including business routes."""
from __future__ import annotations

import pytest


class TestHealthEndpoint:
    """健康检查API测试。"""

    def test_health_returns_ok(self, client):
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        # 18 个业务模块 + 3 张湿地专项领域表。
        assert data["modules"] == 21

    def test_overview_has_modules_and_cards(self, client):
        response = client.get("/api/overview")
        assert response.status_code == 200
        data = response.json()
        assert len(data["modules"]) == 21
        assert len(data["cards"]) == 4


class TestResourceListEndpoints:
    """通用资源列表接口测试。"""

    def test_list_water_body(self, client):
        response = client.get("/api/water_body")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 3
        assert len(data["items"]) > 0

    def test_list_alert_rule(self, client):
        response = client.get("/api/alert_rule")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 3

    def test_list_pagination(self, client):
        response = client.get("/api/water_body?page=1&size=2")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 2
        assert data["size"] == 2

    def test_list_all_18_modules(self, client):
        modules = [
            "water_body", "sample_point", "water_quality",
            "alert_rule", "alert_event", "pollution_src",
            "discharge_rec", "rectify_order", "rectify_prog",
            "eco_restore", "restore_check", "river_patrol",
            "monitor_stn", "algae_ctrl", "sediment",
            "wetland", "justice_case", "public_report",
        ]
        for module in modules:
            response = client.get(f"/api/{module}")
            assert response.status_code == 200, f"{module} list failed"
            assert response.json()["total"] >= 1, f"{module} has no records"

    def test_list_unknown_module(self, client):
        response = client.get("/api/nonexistent")
        assert response.status_code == 404

    def test_list_with_status_filter(self, client):
        response = client.get("/api/water_body?status=已确认")
        assert response.status_code == 200
        data = response.json()
        for item in data["items"]:
            assert item["status"] == "已确认"

    def test_get_single_entry(self, client):
        response = client.get("/api/water_body/1")
        assert response.status_code == 200
        data = response.json()
        assert data["水域名称"] == "太湖梅梁湾"

    def test_get_missing_entry(self, client):
        response = client.get("/api/water_body/99999")
        assert response.status_code == 404


class TestResourceCreate:
    """资源创建API测试。"""

    def test_create_water_body(self, client):
        payload = {
            "values": {
                "水域名称": "测试水体",
                "水域类型": "河流",
                "所属流域": "测试流域",
            }
        }
        response = client.post("/api/water_body", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["entry"]["水域名称"] == "测试水体"

    def test_create_entry_missing_required(self, client):
        payload = {"values": {"水域名称": "不完整水体"}}
        response = client.post("/api/water_body", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is False

    def test_run_action(self, client):
        # 先在已有的记录上执行动作
        payload = {"action": "提交确认"}
        response = client.post("/api/water_body/2/actions", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True


class TestBusinessAPI:
    """业务API测试 - 跨模块流程。"""

    def test_business_dashboard(self, client):
        response = client.get("/api/biz/dashboard")
        assert response.status_code == 200
        data = response.json()
        assert data["cross_flows_configured"] == 10
        assert len(data["personas"]) == 3

    def test_module_persona(self, client):
        response = client.get("/api/biz/persona/water_body")
        assert response.status_code == 200
        data = response.json()
        assert data["persona"] == "环保专员"

    def test_unknown_module_persona(self, client):
        response = client.get("/api/biz/persona/nonexistent")
        assert response.status_code == 404

    def test_check_quality_threshold(self, client):
        """检查水质超标预警。"""
        response = client.post("/api/biz/check-quality-threshold/2")
        assert response.status_code == 200
        data = response.json()
        assert data["triggered_count"] >= 1

    def test_check_discharge_exceed(self, client):
        """检查排放超标。"""
        response = client.post("/api/biz/check-discharge-exceed/1")
        assert response.status_code == 200
        data = response.json()
        assert data["exceeded"] is True

    def test_process_patrol_finding(self, client):
        """处理巡河发现。"""
        response = client.post("/api/biz/process-patrol-finding/2")
        assert response.status_code == 200
        data = response.json()
        assert "pollution_src_created" in data or "justice_case_created" in data

    def test_trigger_eco_restore(self, client):
        """触发生态修复。"""
        response = client.post("/api/biz/trigger-eco-restore/2")
        assert response.status_code == 200
        data = response.json()
        assert "deadline" in data

    def test_create_sample_point_for_water_body(self, client):
        """为水体创建采样点。"""
        response = client.post("/api/biz/create-sample-point/1")
        assert response.status_code == 200
        data = response.json()
        assert data["sample_point_created"] is not None

    def test_station_maintenance_overdue(self, client):
        """检查站点运维超期。"""
        response = client.get("/api/biz/station-maintenance-overdue")
        assert response.status_code == 200
        data = response.json()
        assert "overdue_stations" in data

    def test_algae_trend(self, client):
        """查询藻华趋势。"""
        response = client.get("/api/biz/algae-trend/巢湖西半湖")
        assert response.status_code == 200
        data = response.json()
        assert data["record_count"] == 2

    def test_link_sediment_restore(self, client):
        """关联底泥治理与生态修复。"""
        response = client.post("/api/biz/link-sediment-restore/1")
        assert response.status_code == 200
        data = response.json()
        assert data["eco_restore_created"] is not None

    def test_process_public_report(self, client):
        """处理公众举报。"""
        response = client.post("/api/biz/process-public-report/1")
        assert response.status_code == 200
        data = response.json()
        assert data["rectify_order_created"] is not None

    def test_check_rectify_deadline(self, client):
        """检查整改期限。"""
        response = client.get("/api/biz/check-rectify-deadline/1")
        assert response.status_code == 200
        data = response.json()
        assert "overdue" in data

    def test_trigger_restore_check(self, client):
        """触发生态修复验收。"""
        response = client.post("/api/biz/trigger-restore-check/1")
        assert response.status_code == 200
        data = response.json()
        assert "restore_check_created" in data

    def test_station_context(self, client):
        """查询站点设备信息。"""
        response = client.get("/api/biz/station-context/太湖梅梁湾")
        assert response.status_code == 200
        data = response.json()
        assert data["device_model"] == "YSI-EXO2-Multiparameter"


class TestCORSAndErrorHandling:
    """CORS和错误处理测试。"""

    def test_api_error_handling(self, client):
        response = client.get("/api/water_body/99999")
        assert response.status_code == 404

    def test_export_csv(self, client):
        """测试CSV导出。"""
        response = client.get("/api/water_body/export")
        assert response.status_code == 200
        assert "text/csv" in response.headers["content-type"]