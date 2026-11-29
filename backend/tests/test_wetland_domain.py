"""湿地分区导入、变动回执与生态修复开工核验的领域规则测试。"""
from __future__ import annotations

import pytest

import app.wetland_domain as domain
from app.wetland_domain import ZoneImportError


# 北滩新版分区（v202611）：Z2 的 2 公顷由一般区调整为核心区。
NEW_VERSION_ROWS = [
    {"湿地编号": "BT-001", "分区名称": "Z1", "面积公顷": 3.0,
     "保护等级": "一般区", "分区版本": "v202611"},
    {"湿地编号": "BT-001", "分区名称": "Z2", "面积公顷": 2.0,
     "保护等级": "核心区", "分区版本": "v202611"},
    {"湿地编号": "BT-001", "分区名称": "Z3", "面积公顷": 5.0,
     "保护等级": "核心区", "分区版本": "v202611"},
]


class TestSeedScenario:
    """北滩种子场景基线。"""

    def test_seed_has_three_active_zones(self, store):
        zones = domain.active_zones("BT-001")
        assert {z["分区名称"] for z in zones} == {"Z1", "Z2", "Z3"}
        z2 = domain.find_active_zone("BT-001", "Z2")
        assert z2["面积公顷"] == 2.0
        assert z2["保护等级"] == "一般区"

    def test_seed_has_inflight_and_finished_permits(self, store):
        permits = {p["id"]: p for p in store.rows("eco_work_permit")}
        assert permits[1]["status"] == "待核验"
        assert permits[1]["分区名称"] == "Z2"
        assert permits[2]["status"] == "待核验"
        assert permits[3]["status"] == "已办结"
        assert permits[3]["许可保护等级"] == "一般区"


class TestZoneImportValidation:
    """分区表导入校验：名称、面积、等级、湿地编号须对应申报，未知区片拒绝静默并入。"""

    def test_unknown_wetland_code_rejected(self, store):
        with pytest.raises(ZoneImportError) as exc:
            domain.import_zone_table("NO-SUCH", "v9", NEW_VERSION_ROWS)
        assert "湿地编号" in exc.value.message

    def test_unknown_zone_not_silently_merged(self, store):
        rows = [*NEW_VERSION_ROWS, {
            "湿地编号": "BT-001", "分区名称": "Z9", "面积公顷": 1.0,
            "保护等级": "一般区", "分区版本": "v202611",
        }]
        with pytest.raises(ZoneImportError) as exc:
            domain.import_zone_table("BT-001", "v202611", rows)
        assert "未知区片" in exc.value.message
        assert any(e["分区名称"] == "Z9" for e in exc.value.errors)
        # 整批拒绝：不写入任何新版区片、不生成回执。
        assert all(z["分区版本"] != "v202611" for z in store.rows("wetland_zone"))
        assert store.rows("wetland_zone_receipt") == []

    def test_missing_required_field_rejected(self, store):
        rows = [{"湿地编号": "BT-001", "分区名称": "Z1", "面积公顷": 3.0}]
        with pytest.raises(ZoneImportError) as exc:
            domain.import_zone_table("BT-001", "v202611", rows)
        assert any("保护等级" in e["问题"] for e in exc.value.errors)

    def test_invalid_area_and_level_rejected(self, store):
        rows = [{
            "湿地编号": "BT-001", "分区名称": "Z1", "面积公顷": "abc",
            "保护等级": "缓冲区", "分区版本": "v202611",
        }]
        with pytest.raises(ZoneImportError) as exc:
            domain.import_zone_table("BT-001", "v202611", rows)
        problems = " ".join(e["问题"] for e in exc.value.errors)
        assert "面积" in problems
        assert "保护等级" in problems

    def test_wetland_code_mismatch_rejected(self, store):
        rows = [{
            "湿地编号": "OTHER", "分区名称": "Z1", "面积公顷": 3.0,
            "保护等级": "一般区", "分区版本": "v202611",
        }]
        with pytest.raises(ZoneImportError):
            domain.import_zone_table("BT-001", "v202611", rows)

    def test_duplicate_version_rejected(self, store):
        with pytest.raises(ZoneImportError) as exc:
            domain.import_zone_table("BT-001", "v202610", NEW_VERSION_ROWS)
        assert "版本" in exc.value.message

    def test_duplicate_zone_name_in_batch_rejected(self, store):
        rows = [
            {"湿地编号": "BT-001", "分区名称": "Z1", "面积公顷": 3.0,
             "保护等级": "一般区", "分区版本": "v202611"},
            {"湿地编号": "BT-001", "分区名称": "Z1", "面积公顷": 1.0,
             "保护等级": "一般区", "分区版本": "v202611"},
        ]
        with pytest.raises(ZoneImportError):
            domain.import_zone_table("BT-001", "v202611", rows)


class TestZoneImportReceipt:
    """成功导入后：旧版失效、新版生效、回执逐区片记录变动。"""

    def test_import_switches_active_version_and_keeps_history(self, store):
        result = domain.import_zone_table("BT-001", "v202611", NEW_VERSION_ROWS)
        # 新版生效。
        active = domain.active_zones("BT-001")
        assert all(z["分区版本"] == "v202611" for z in active)
        z2 = domain.find_active_zone("BT-001", "Z2")
        assert z2["保护等级"] == "核心区"
        # 旧版区片保留但已失效，可按版本回查。
        old = domain.zones_of_version("BT-001", "v202610")
        assert len(old) == 3
        assert all(not z["is_active"] for z in old)
        assert domain.zone_versions("BT-001") == ["v202610", "v202611"]
        # 湿地档案生效版本同步。
        wetland = next(w for w in store.rows("wetland") if w.get("湿地编号") == "BT-001")
        assert wetland["生效版本"] == "v202611"
        assert result["receipt"]["回执编号"] == "RCP-v202611"

    def test_receipt_records_z2_level_change_only(self, store):
        result = domain.import_zone_table("BT-001", "v202611", NEW_VERSION_ROWS)
        details = {d["分区名称"]: d for d in result["receipt"]["变动明细"]}
        assert details["Z2"]["变动类型"] == "调整"
        assert details["Z2"]["旧保护等级"] == "一般区"
        assert details["Z2"]["新保护等级"] == "核心区"
        # 面积未变。
        assert details["Z2"]["旧面积公顷"] == details["Z2"]["新面积公顷"] == 2.0
        assert details["Z1"]["变动类型"] == "不变"
        assert details["Z3"]["变动类型"] == "不变"

    def test_receipt_detects_area_change_and_invalidation(self, store):
        rows = [
            {"湿地编号": "BT-001", "分区名称": "Z1", "面积公顷": 4.0,
             "保护等级": "一般区", "分区版本": "v202612"},
            {"湿地编号": "BT-001", "分区名称": "Z2", "面积公顷": 2.0,
             "保护等级": "核心区", "分区版本": "v202612"},
            # Z3 不再申报 → 失效
        ]
        result = domain.import_zone_table("BT-001", "v202612", rows)
        details = {d["分区名称"]: d for d in result["receipt"]["变动明细"]}
        assert details["Z1"]["变动类型"] == "调整"
        assert any("面积" in s for s in details["Z1"]["变动说明"])
        assert details["Z3"]["变动类型"] == "失效"
        stats = result["receipt"]["变动统计"]
        assert stats["失效"] == 1 and stats["调整"] == 2


class TestInFlightImpact:
    """导入新版后扫描在途开工申请，受影响者标记需补件并关联回执。"""

    def test_z2_permit_flagged_but_z3_not(self, store):
        result = domain.import_zone_table("BT-001", "v202611", NEW_VERSION_ROWS)
        impacted_ids = {p["permit_id"] for p in result["impacted_permits"]}
        # Z2 等级变动 → 受影响；Z3 不变 → 不受影响。
        assert impacted_ids == {1}
        permits = {p["id"]: p for p in store.rows("eco_work_permit")}
        assert permits[1]["status"] == "需补件"
        assert permits[1]["关联回执编号"] == "RCP-v202611"
        assert permits[2]["status"] == "待核验"
        # 已办结工程不进影响清单。
        assert 3 not in impacted_ids
        assert permits[3]["status"] == "已办结"


class TestWorkPermitVerification:
    """开工核验：单版本同时核对面积与等级，禁止新旧混用；历史工程按原分区查证。"""

    def test_inflight_z2_blocked_for_supplement_under_new_version(self, store):
        domain.import_zone_table("BT-001", "v202611", NEW_VERSION_ROWS)
        # Z2 等级变动，在途申请已被回执标记为需补件，核验先被补件流程拦下。
        result = domain.verify_work_permit(1)
        assert result["eligible"] is False
        assert "补件" in result["核验结论"]
        assert result["关联回执编号"] == "RCP-v202611"

    def test_inflight_z3_passes_under_new_version(self, store):
        domain.import_zone_table("BT-001", "v202611", NEW_VERSION_ROWS)
        result = domain.verify_work_permit(2)
        assert result["eligible"] is True
        assert result["混用新旧数据"] is False
        permit = store.find("eco_work_permit", 2)
        assert permit["status"] == "核验通过"

    def test_mixed_old_new_data_rejected_for_pending_permit(self, store):
        """待核验申请若仍引用旧口径而有效分区已变，一次核验即判新旧混用。"""
        domain.import_zone_table("BT-001", "v202611", NEW_VERSION_ROWS)
        # 用一条新登记后、未被回执扫描到的待核验申请模拟旧口径残留：
        # 直接构造一条引用 v202610 一般区的 Z2 待核验申请。
        store.rows("eco_work_permit").append({
            "id": 99, "status": "待核验", "pending": True, "abnormal": False,
            "登记编号": "EWP-0099", "工程名称": "旧口径补登记工程",
            "湿地编号": "BT-001", "分区名称": "Z2",
            "申报面积公顷": 2.0, "申报保护等级": "一般区",
            "依据分区版本": "v202610", "负责人": "测试",
            "申报日期": "2026-11-29", "关联回执编号": "",
            "补件次数": 0, "补件说明": [], "备注说明": "",
        })
        result = domain.verify_work_permit(99)
        assert result["eligible"] is False
        assert result["混用新旧数据"] is True
        assert "不通过" in result["核验结论"]
        assert result["依据分区版本"] == "v202611"
        # 明细同时呈现旧申报与新有效口径，证明没有只拿一侧数据核验。
        assert any("一般区" in line and "核心区" in line for line in result["明细"])

    def test_finished_permit_keeps_original_zone_and_area(self, store):
        domain.import_zone_table("BT-001", "v202611", NEW_VERSION_ROWS)
        result = domain.verify_work_permit(3)
        assert result["eligible"] is True
        assert result["核验结论"] == "历史工程沿用原分区查证"
        # 查证范围限定为原保护区与实际许可面积，不套用新分区。
        assert result["依据分区版本"] == "v202610"
        assert result["核验保护等级"] == "一般区"
        assert result["核验面积公顷"] == 2.0
        permit = store.find("eco_work_permit", 3)
        assert permit["status"] == "已办结"

    def test_need_supplement_permit_blocked_until_resubmitted(self, store):
        domain.import_zone_table("BT-001", "v202611", NEW_VERSION_ROWS)
        blocked = domain.verify_work_permit(1)
        assert blocked["eligible"] is False
        assert "补件" in blocked["核验结论"]

    def test_supplement_then_verify_passes(self, store):
        domain.import_zone_table("BT-001", "v202611", NEW_VERSION_ROWS)
        supplemented = domain.supplement_work_permit(1, {"补件说明": "按v202611核心区补齐"})
        # 从原工程补件：仍是同一条申请，申报口径更新到有效分区。
        assert supplemented["id"] == 1
        assert supplemented["status"] == "待核验"
        assert supplemented["申报保护等级"] == "核心区"
        assert supplemented["依据分区版本"] == "v202611"
        assert supplemented["补件次数"] == 1
        result = domain.verify_work_permit(1)
        assert result["eligible"] is True
        assert result["混用新旧数据"] is False

    def test_supplement_rejected_for_non_impacted_permit(self, store):
        domain.import_zone_table("BT-001", "v202611", NEW_VERSION_ROWS)
        # Z3 未受影响，仍为待核验，不允许走补件。
        with pytest.raises(ZoneImportError):
            domain.supplement_work_permit(2, {})

    def test_no_mixed_old_area_new_level(self, store):
        """一次核验不能同时引用同一块地的新旧面积和保护等级。"""
        domain.import_zone_table("BT-001", "v202611", NEW_VERSION_ROWS)
        store.rows("eco_work_permit").append({
            "id": 98, "status": "待核验", "pending": True, "abnormal": False,
            "登记编号": "EWP-0098", "工程名称": "新旧混用风险工程",
            "湿地编号": "BT-001", "分区名称": "Z2",
            "申报面积公顷": 2.0, "申报保护等级": "一般区",
            "依据分区版本": "v202610", "负责人": "测试",
            "申报日期": "2026-11-29", "关联回执编号": "",
            "补件次数": 0, "补件说明": [], "备注说明": "",
        })
        result = domain.verify_work_permit(98)
        # 明细同时列出申报（旧）与有效（新）口径，结论以混用判负。
        assert result["混用新旧数据"] is True
        assert any("v202610" in line for line in result["明细"])
        assert any("v202611" in line for line in result["明细"])


class TestPermitCreation:
    """开工申请登记须与当前有效区片一致。"""

    def test_create_permit_matching_active_zone(self, store):
        entry = domain.create_work_permit({
            "工程名称": "北滩Z1巡护步道", "湿地编号": "BT-001", "分区名称": "Z1",
            "申报面积公顷": 3.0, "申报保护等级": "一般区", "负责人": "测试",
        })
        assert entry["status"] == "待核验"
        assert entry["依据分区版本"] == "v202610"

    def test_create_permit_rejects_mismatched_level(self, store):
        with pytest.raises(ZoneImportError):
            domain.create_work_permit({
                "工程名称": "错等级工程", "湿地编号": "BT-001", "分区名称": "Z2",
                "申报面积公顷": 2.0, "申报保护等级": "核心区",
            })

    def test_create_permit_rejects_unknown_zone(self, store):
        with pytest.raises(ZoneImportError):
            domain.create_work_permit({
                "工程名称": "未知区片工程", "湿地编号": "BT-001", "分区名称": "ZX",
                "申报面积公顷": 1.0, "申报保护等级": "一般区",
            })


class TestWetlandDetail:
    """湿地档案详情聚合有效区片、版本历史与回执。"""

    def test_detail_before_and_after_import(self, store):
        before = domain.wetland_detail(
            next(w["id"] for w in store.rows("wetland") if w.get("湿地编号") == "BT-001")
        )
        assert before["active_version"] == "v202610"
        assert len(before["active_zones"]) == 3
        assert before["receipts"] == []

        domain.import_zone_table("BT-001", "v202611", NEW_VERSION_ROWS)
        after = domain.wetland_detail(before["wetland"]["id"])
        assert after["active_version"] == "v202611"
        assert {v["version"] for v in after["versions"]} == {"v202610", "v202611"}
        assert len(after["receipts"]) == 1
        # 受影响的在途申请出现在详情里。
        assert {p["id"] for p in after["in_flight_permits"]} == {1, 2}
