"""Tests for seed data and store integrity."""
from __future__ import annotations

import pytest

# 18 个通过通用资源服务暴露的业务模块；分区表/回执/开工申请属于湿地专项领域表。
BUSINESS_MODULES = {
    "water_body", "sample_point", "water_quality",
    "alert_rule", "alert_event", "pollution_src",
    "discharge_rec", "rectify_order", "rectify_prog",
    "eco_restore", "restore_check", "river_patrol",
    "monitor_stn", "algae_ctrl", "sediment",
    "wetland", "justice_case", "public_report",
}
WETLAND_DOMAIN_TABLES = {"wetland_zone", "wetland_zone_receipt", "eco_work_permit"}


class TestSeedDataIntegrity:
    """验证种子数据的完整性和跨模块引用一致性。"""

    def test_all_18_modules_present(self, store):
        """应包含全部18个业务模块。"""
        modules = set(store.module_names())
        assert BUSINESS_MODULES <= modules
        # 另含3张湿地专项领域表，合计21张表。
        assert WETLAND_DOMAIN_TABLES <= modules
        assert len(modules) == len(BUSINESS_MODULES) + len(WETLAND_DOMAIN_TABLES)

    def test_each_business_module_has_records(self, store):
        """每个业务模块至少应有3条记录。"""
        for module in BUSINESS_MODULES:
            rows = store.rows(module)
            assert len(rows) >= 3, f"{module} 记录数不足: {len(rows)}"

    def test_wetland_domain_seed(self, store):
        """湿地分区表与在途/历史开工申请应有北滩场景数据。"""
        zones = store.rows("wetland_zone")
        assert len(zones) >= 3
        assert all(z["湿地编号"] == "BT-001" for z in zones)
        # 回执只在导入新版后生成，初始为空。
        assert store.rows("wetland_zone_receipt") == []
        permits = store.rows("eco_work_permit")
        statuses = {p["status"] for p in permits}
        assert {"待核验", "已办结"} <= statuses

    def test_all_records_have_id_and_status(self, store):
        """每条业务记录必须有id和status字段。"""
        for module in BUSINESS_MODULES:
            for row in store.rows(module):
                assert "id" in row, f"{module} 缺少id字段"
                assert "status" in row, f"{module} 缺少status字段"
                assert row["status"] in ["草稿", "待确认", "已确认", "已撤回"]

    def test_water_body_has_real_data(self, store):
        """水体登记应包含真实的水域名称。"""
        rows = store.rows("water_body")
        waters = {r.get("水域名称") for r in rows}
        assert "太湖梅梁湾" in waters
        assert "长江南京段" in waters
        assert "洞庭湖自然保护区" in waters

    def test_alert_rule_has_real_thresholds(self, store):
        """预警规则应有真实的阈值配置。"""
        rows = store.rows("alert_rule")
        indicators = {r.get("指标名称") for r in rows}
        assert "氨氮浓度" in indicators
        assert "溶解氧" in indicators
        assert "pH值" in indicators

    def test_cross_references_water_body_to_sample_point(self, store):
        """采样点应引用水体记录的内部ID。"""
        sp_rows = store.rows("sample_point")
        wb_ids = {r["id"] for r in store.rows("water_body")}
        for sp in sp_rows:
            if "_water_body_id" in sp:
                assert sp["_water_body_id"] in wb_ids

    def test_cross_references_quality_to_sample_point(self, store):
        """水质检测应引用采样点的内部ID。"""
        wq_rows = store.rows("water_quality")
        sp_ids = {r["id"] for r in store.rows("sample_point")}
        for wq in wq_rows:
            if "_sample_point_id" in wq:
                assert wq["_sample_point_id"] in sp_ids

    def test_discharge_links_to_pollution_src(self, store):
        """排放记录应引用污染源。"""
        dr_rows = store.rows("discharge_rec")
        ps_ids = {r["id"] for r in store.rows("pollution_src")}
        for dr in dr_rows:
            if "_pollution_src_id" in dr:
                assert dr["_pollution_src_id"] in ps_ids

    def test_rectify_order_has_meaningful_deadlines(self, store):
        """督办单应有合理的整改期限。"""
        rows = store.rows("rectify_order")
        for r in rows:
            if r.get("整改期限"):
                assert r["整改期限"].startswith("2026")
                assert len(r["整改期限"]) == 10  # YYYY-MM-DD

    def test_overview_returns_all_modules(self, store):
        """概览应包含所有数据表（18个业务模块+3张湿地专项表）。"""
        data = store.overview()
        assert len(data["modules"]) == 21
        assert len(data["cards"]) == 4

    def test_store_find_returns_correct_entry(self, store):
        """Store.find应正确返回指定记录。"""
        entry = store.find("water_body", 1)
        assert entry is not None
        assert entry["水域名称"] == "太湖梅梁湾"

    def test_store_find_returns_none_for_missing(self, store):
        """查询不存在的记录应返回None。"""
        entry = store.find("water_body", 99999)
        assert entry is None