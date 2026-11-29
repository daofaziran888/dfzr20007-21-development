"""湿地分区导入与开工核验的 HTTP 接口测试。"""
from __future__ import annotations

NEW_VERSION_ROWS = [
    {"湿地编号": "BT-001", "分区名称": "Z1", "面积公顷": 3.0,
     "保护等级": "一般区", "分区版本": "v202611"},
    {"湿地编号": "BT-001", "分区名称": "Z2", "面积公顷": 2.0,
     "保护等级": "核心区", "分区版本": "v202611"},
    {"湿地编号": "BT-001", "分区名称": "Z3", "面积公顷": 5.0,
     "保护等级": "核心区", "分区版本": "v202611"},
]


class TestWetlandDetailApi:
    def test_detail_returns_active_zones(self, client):
        resp = client.get("/api/wetland-mgmt/wetlands/4/detail")
        assert resp.status_code == 200
        data = resp.json()
        assert data["wetland_code"] == "BT-001"
        assert data["active_version"] == "v202610"
        assert len(data["active_zones"]) == 3
        assert data["receipts"] == []

    def test_detail_unknown_wetland_404(self, client):
        resp = client.get("/api/wetland-mgmt/wetlands/9999/detail")
        assert resp.status_code == 404


class TestZoneImportApi:
    def test_import_success_returns_receipt_and_impact(self, client):
        resp = client.post("/api/wetland-mgmt/zones/import", json={
            "湿地编号": "BT-001", "分区版本": "v202611", "rows": NEW_VERSION_ROWS,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert data["receipt"]["回执编号"] == "RCP-v202611"
        # 仅 Z2 受影响。
        assert [p["permit_id"] for p in data["impacted_permits"]] == [1]

        # 导入后详情页有效区片已是新版。
        detail = client.get("/api/wetland-mgmt/wetlands/4/detail").json()
        assert detail["active_version"] == "v202611"
        z2 = next(z for z in detail["active_zones"] if z["分区名称"] == "Z2")
        assert z2["保护等级"] == "核心区"

    def test_import_unknown_zone_rejected_422(self, client):
        rows = [*NEW_VERSION_ROWS, {
            "湿地编号": "BT-001", "分区名称": "Z9", "面积公顷": 1.0,
            "保护等级": "一般区", "分区版本": "v202611",
        }]
        resp = client.post("/api/wetland-mgmt/zones/import", json={
            "湿地编号": "BT-001", "分区版本": "v202611", "rows": rows,
        })
        assert resp.status_code == 422
        detail = resp.json()["detail"]
        assert "未知区片" in detail["message"]
        # 整批拒绝：没有回执、没有新版区片。
        assert client.get("/api/wetland-mgmt/receipts").json()["total"] == 0

    def test_import_invalid_row_rejected_422(self, client):
        rows = [{"湿地编号": "BT-001", "分区名称": "Z1", "面积公顷": -1.0,
                 "保护等级": "缓冲区", "分区版本": "v202611"}]
        resp = client.post("/api/wetland-mgmt/zones/import", json={
            "湿地编号": "BT-001", "分区版本": "v202611", "rows": rows,
        })
        assert resp.status_code == 422

    def test_zones_listing_active_and_historical(self, client):
        client.post("/api/wetland-mgmt/zones/import", json={
            "湿地编号": "BT-001", "分区版本": "v202611", "rows": NEW_VERSION_ROWS,
        })
        active = client.get("/api/wetland-mgmt/zones?湿地编号=BT-001").json()
        assert all(z["分区版本"] == "v202611" for z in active["items"])
        historical = client.get("/api/wetland-mgmt/zones?湿地编号=BT-001&版本=v202610").json()
        assert historical["total"] == 3
        assert all(not z["is_active"] for z in historical["items"])


class TestPermitFlowApi:
    def _import(self, client):
        client.post("/api/wetland-mgmt/zones/import", json={
            "湿地编号": "BT-001", "分区版本": "v202611", "rows": NEW_VERSION_ROWS,
        })

    def test_z2_blocked_z3_passes_finished_kept(self, client):
        self._import(client)
        # Z2 受影响，需补件。
        z2 = client.post("/api/wetland-mgmt/permits/1/verify").json()
        assert z2["eligible"] is False
        assert "补件" in z2["核验结论"]
        # Z3 区片未变，核验通过。
        z3 = client.post("/api/wetland-mgmt/permits/2/verify").json()
        assert z3["eligible"] is True
        # 历史工程沿用原分区查证。
        finished = client.post("/api/wetland-mgmt/permits/3/verify").json()
        assert finished["eligible"] is True
        assert finished["依据分区版本"] == "v202610"
        assert finished["核验保护等级"] == "一般区"

    def test_supplement_then_verify_full_cycle(self, client):
        self._import(client)
        sup = client.post("/api/wetland-mgmt/permits/1/supplement", json={
            "补件说明": "按v202611核心区补齐",
        })
        assert sup.status_code == 200
        entry = sup.json()["entry"]
        assert entry["申报保护等级"] == "核心区"
        assert entry["status"] == "待核验"
        verified = client.post("/api/wetland-mgmt/permits/1/verify").json()
        assert verified["eligible"] is True

    def test_supplement_non_impacted_rejected(self, client):
        self._import(client)
        resp = client.post("/api/wetland-mgmt/permits/2/supplement", json={})
        assert resp.status_code == 422

    def test_create_permit_mismatch_rejected(self, client):
        resp = client.post("/api/wetland-mgmt/permits", json={"values": {
            "工程名称": "错等级", "湿地编号": "BT-001", "分区名称": "Z2",
            "申报面积公顷": 2.0, "申报保护等级": "核心区",
        }})
        # 种子状态下 Z2 仍是一般区，核心区申报对不上。
        assert resp.status_code == 422

    def test_verify_missing_permit_404(self, client):
        resp = client.post("/api/wetland-mgmt/permits/9999/verify")
        assert resp.status_code == 404

    def test_receipts_listed(self, client):
        self._import(client)
        resp = client.get("/api/wetland-mgmt/receipts?湿地编号=BT-001")
        assert resp.json()["total"] == 1
