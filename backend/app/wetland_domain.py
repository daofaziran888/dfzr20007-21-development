"""湿地分区与生态修复开工核验领域逻辑。

承载“湿地保护 × 生态修复”跨模块规则，独立于通用资源服务：

- 分区表按版本留存：导入新版只切换有效版本，旧版本分区保留可查；
- 导入校验：分区名称、面积、保护等级、湿地编号必须与本次申报对应，
  未知区片不允许静默并入已有区，整批拒绝并返回明细；
- 导入后生成“分区变动回执”，并扫描在途开工申请，受影响的标记“需补件”；
- 一次开工核验只能使用同一版本、同一块地的面积与保护等级，
  禁止新旧数据混用；
- 旧分区下已办结的工程按原保护区与实际许可面积查证，不受新版影响；
- 受影响的在途申请可从原工程继续补件，无需另起工程。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

# 允许出现的保护等级取值，未知等级视为申报数据有误。
ALLOWED_LEVELS = {"核心区", "一般区"}

# 开工申请的业务状态。
PERMIT_IN_FLIGHT_STATUSES = {"待核验", "需补件"}
PERMIT_FINISHED_STATUS = "已办结"

ZONE_REQUIRED_FIELDS = ("湿地编号", "分区名称", "面积公顷", "保护等级", "分区版本")
PERMIT_REQUIRED_FIELDS = (
    "工程名称", "湿地编号", "分区名称", "申报面积公顷", "申报保护等级",
)


class ZoneImportError(ValueError):
    """分区表导入校验失败；errors 携带逐行明细，调用方整批拒绝。"""

    def __init__(self, message: str, errors: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.errors = errors or []


def _store():
    # 延迟导入，保证测试 reload 后引用最新的内存仓库。
    from app.store import store as _s
    return _s


def _next_id(module: str) -> int:
    rows = _store().rows(module)
    return max((int(r.get("id", 0)) for r in rows), default=0) + 1


def _parse_area(value: Any) -> float | None:
    try:
        return round(float(value), 6)
    except (TypeError, ValueError):
        return None


def _now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ============================================================
# 分区查询
# ============================================================

def active_zones(wetland_code: str) -> list[dict[str, Any]]:
    """返回指定湿地当前有效版本下的全部有效区片。"""
    return [
        row for row in _store().rows("wetland_zone")
        if row.get("湿地编号") == wetland_code and row.get("is_active")
    ]


def zones_of_version(wetland_code: str, version: str) -> list[dict[str, Any]]:
    """返回指定湿地某个版本的全部区片（含已失效的历史版本）。"""
    return [
        row for row in _store().rows("wetland_zone")
        if row.get("湿地编号") == wetland_code and row.get("分区版本") == version
    ]


def find_active_zone(wetland_code: str, zone_name: str) -> dict[str, Any] | None:
    for zone in active_zones(wetland_code):
        if zone.get("分区名称") == zone_name:
            return zone
    return None


def zone_versions(wetland_code: str) -> list[str]:
    """按时间顺序返回该湿地出现过的分区版本（去重）。"""
    seen: list[str] = []
    for row in _store().rows("wetland_zone"):
        if row.get("湿地编号") == wetland_code and row.get("分区版本") not in seen:
            seen.append(row["分区版本"])
    return seen


def wetland_detail(wetland_id: int) -> dict[str, Any] | None:
    """湿地档案详情：档案本体 + 有效区片 + 版本历史 + 回执清单。"""
    wetland = _store().find("wetland", wetland_id)
    if wetland is None:
        return None
    code = wetland.get("湿地编号")
    if not code:
        return {
            "wetland": wetland,
            "wetland_code": None,
            "active_version": None,
            "active_zones": [],
            "versions": [],
            "receipts": [],
            "in_flight_permits": [],
        }
    active = active_zones(code)
    active_version = active[0]["分区版本"] if active else wetland.get("生效版本")
    receipts = [
        row for row in _store().rows("wetland_zone_receipt")
        if row.get("湿地编号") == code
    ]
    permits = [
        row for row in _store().rows("eco_work_permit")
        if row.get("湿地编号") == code and row.get("status") in PERMIT_IN_FLIGHT_STATUSES
    ]
    return {
        "wetland": wetland,
        "wetland_code": code,
        "active_version": active_version,
        "active_zones": active,
        "versions": [
            {
                "version": version,
                "zones": zones_of_version(code, version),
                "is_active": version == active_version,
            }
            for version in zone_versions(code)
        ],
        "receipts": receipts,
        "in_flight_permits": permits,
    }


# ============================================================
# 分区表导入
# ============================================================

def _validate_import_rows(
    wetland_code: str,
    version: str,
    rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """逐行校验申报分区，任何一行不过都抛 ZoneImportError（整批拒绝）。"""
    errors: list[dict[str, Any]] = []
    if not rows:
        raise ZoneImportError("导入内容为空：本次申报没有任何分区行", [{"index": 0, "问题": "空申报"}])

    # 湿地编号必须对应已登记的湿地档案。
    wetland_codes = {
        w.get("湿地编号") for w in _store().rows("wetland") if w.get("湿地编号")
    }
    if wetland_code not in wetland_codes:
        raise ZoneImportError(
            f"湿地编号 {wetland_code} 无对应湿地档案，拒绝导入",
            [{"湿地编号": wetland_code, "问题": "湿地编号未登记"}],
        )

    seen_names: set[str] = set()
    normalized: list[dict[str, Any]] = []
    for index, raw in enumerate(rows, start=1):
        row_errors: list[str] = []

        for field in ZONE_REQUIRED_FIELDS:
            if not str(raw.get(field) or "").strip():
                row_errors.append(f"缺少必填字段「{field}」")

        row_code = str(raw.get("湿地编号") or "").strip()
        if row_code and row_code != wetland_code:
            row_errors.append(f"湿地编号 {row_code} 与本次申报 {wetland_code} 不一致")

        zone_name = str(raw.get("分区名称") or "").strip()
        if zone_name:
            if zone_name in seen_names:
                row_errors.append(f"分区名称 {zone_name} 在本次申报中重复")
            seen_names.add(zone_name)

        area = _parse_area(raw.get("面积公顷"))
        if raw.get("面积公顷") not in (None, "") and area is None:
            row_errors.append(f"面积「{raw.get('面积公顷')}」不是合法数值")
        elif area is not None and area <= 0:
            row_errors.append("面积必须大于0")

        level = str(raw.get("保护等级") or "").strip()
        if level and level not in ALLOWED_LEVELS:
            row_errors.append(f"保护等级「{level}」不合法，仅支持：{'、'.join(sorted(ALLOWED_LEVELS))}")

        row_version = str(raw.get("分区版本") or "").strip()
        if row_version and row_version != version:
            row_errors.append(f"分区版本 {row_version} 与申报版本 {version} 不一致")

        if row_errors:
            errors.append({"index": index, "分区名称": zone_name or f"第{index}行", "问题": "；".join(row_errors)})
        else:
            normalized.append({
                "湿地编号": wetland_code,
                "分区名称": zone_name,
                "面积公顷": area,
                "保护等级": level,
                "分区版本": version,
            })

    # 同一版本重复导入直接拒绝，避免覆盖已经生效的版本与回执。
    # 放在逐行校验之前，否则同版本行会先被判定为版本不一致，报错口径不准确。
    if version in zone_versions(wetland_code):
        raise ZoneImportError(
            f"分区版本 {version} 已存在，不能重复导入，请升版后重新申报",
            [{"分区版本": version, "问题": "版本重复"}],
        )

    if errors:
        raise ZoneImportError("分区表申报数据校验未通过，已整批拒绝导入", errors)

    # 未知区片：新版里出现、但该湿地历史任何版本都没有的区片，
    # 不允许默默并入已有区，必须先在档案中确认后再申报。
    historical_names = {
        z.get("分区名称")
        for z in _store().rows("wetland_zone")
        if z.get("湿地编号") == wetland_code
    }
    unknown = [row["分区名称"] for row in normalized if row["分区名称"] not in historical_names]
    if unknown:
        raise ZoneImportError(
            "存在未知区片，不可静默并入已有区，请先在湿地档案中确认区片后再导入",
            [{"分区名称": name, "问题": "未知区片：历史分区表中不存在"} for name in unknown],
        )
    return normalized


def _diff_zones(
    old_zones: list[dict[str, Any]],
    new_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """逐区片比对新旧版本，产出变动明细（新增/调整/失效/不变）。"""
    old_by_name = {z["分区名称"]: z for z in old_zones}
    new_by_name = {r["分区名称"]: r for r in new_rows}
    details: list[dict[str, Any]] = []

    for name in sorted(set(old_by_name) | set(new_by_name)):
        old = old_by_name.get(name)
        new = new_by_name.get(name)
        if old is None:
            change_type = "新增"
            changes = ["新纳入分区表"]
        elif new is None:
            change_type = "失效"
            changes = ["新版分区表未再申报，区片失效"]
        else:
            changes = []
            if float(old["面积公顷"]) != float(new["面积公顷"]):
                changes.append(f"面积 {old['面积公顷']}公顷 → {new['面积公顷']}公顷")
            if old["保护等级"] != new["保护等级"]:
                changes.append(f"保护等级 {old['保护等级']} → {new['保护等级']}")
            change_type = "调整" if changes else "不变"
        details.append({
            "分区名称": name,
            "变动类型": change_type,
            "旧面积公顷": None if old is None else old["面积公顷"],
            "新面积公顷": None if new is None else new["面积公顷"],
            "旧保护等级": None if old is None else old["保护等级"],
            "新保护等级": None if new is None else new["保护等级"],
            "变动说明": changes,
        })
    return details


def _scan_impacted_permits(
    wetland_code: str,
    new_version: str,
    receipt_no: str,
    details: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """扫描在途开工申请，命中本次变动区片的标记为“需补件”。"""
    changed_zones = {
        d["分区名称"] for d in details
        if d["变动类型"] in ("调整", "失效", "新增")
    }
    impacted: list[dict[str, Any]] = []
    for permit in _store().rows("eco_work_permit"):
        if permit.get("湿地编号") != wetland_code:
            continue
        if permit.get("status") not in PERMIT_IN_FLIGHT_STATUSES:
            # 已办结工程保留原依据，不在影响范围内。
            continue
        if permit.get("分区名称") not in changed_zones:
            continue
        old_version = permit.get("依据分区版本")
        permit["status"] = "需补件"
        permit["abnormal"] = True
        permit["关联回执编号"] = receipt_no
        permit["影响说明"] = (
            f"分区变动回执{receipt_no}：{permit['分区名称']}在{old_version}→{new_version}间发生变动，"
            "原申报依据已失效，需从原工程补件后再核验"
        )
        impacted.append({
            "permit_id": permit["id"],
            "登记编号": permit["登记编号"],
            "工程名称": permit["工程名称"],
            "分区名称": permit["分区名称"],
            "原依据版本": old_version,
            "现有效版本": new_version,
        })
    return impacted


def import_zone_table(
    wetland_code: str,
    version: str,
    rows: list[dict[str, Any]],
    *,
    operator: str = "",
) -> dict[str, Any]:
    """导入一版分区表并生成变动回执；校验失败整批拒绝、不改任何数据。"""
    version = str(version or "").strip()
    if not version:
        raise ZoneImportError("缺少分区版本号", [{"分区版本": version, "问题": "版本号为空"}])

    normalized = _validate_import_rows(wetland_code, version, rows)
    old_zones = active_zones(wetland_code)
    old_version = old_zones[0]["分区版本"] if old_zones else None
    details = _diff_zones(old_zones, normalized)

    # 1) 旧版本区片整体失效（行保留，is_active=False），不删除历史。
    for zone in old_zones:
        zone["is_active"] = False
        zone["生效状态"] = "失效"

    # 2) 写入新版区片。
    zone_table = _store().rows("wetland_zone")
    new_zone_ids: list[int] = []
    for row in normalized:
        entry = {
            "id": _next_id("wetland_zone"),
            **row,
            "生效状态": "有效",
            "is_active": True,
            "登记编号": f"WZ-{version}-{row['分区名称']}",
            "负责人": operator or "系统导入",
            "备注说明": f"由分区表{version}导入",
        }
        zone_table.append(entry)
        new_zone_ids.append(entry["id"])

    # 3) 同步湿地档案的生效版本。
    for wetland in _store().rows("wetland"):
        if wetland.get("湿地编号") == wetland_code:
            wetland["生效版本"] = version

    # 4) 生成变动回执。
    receipt_no = f"RCP-{version}"
    change_counts = {
        kind: sum(1 for d in details if d["变动类型"] == kind)
        for kind in ("新增", "调整", "失效", "不变")
    }
    receipt = {
        "id": _next_id("wetland_zone_receipt"),
        "湿地编号": wetland_code,
        "回执编号": receipt_no,
        "旧分区版本": old_version,
        "新分区版本": version,
        "变动明细": details,
        "变动统计": change_counts,
        "生成时间": _now_text(),
        "负责人": operator or "系统导入",
        "备注说明": f"{wetland_code}分区表由{old_version}升级到{version}",
    }
    _store().rows("wetland_zone_receipt").append(receipt)

    # 5) 扫描在途开工申请。
    impacted = _scan_impacted_permits(wetland_code, version, receipt_no, details)
    receipt["受影响开工申请"] = impacted

    return {
        "receipt": receipt,
        "new_zone_ids": new_zone_ids,
        "impacted_permits": impacted,
    }


# ============================================================
# 开工申请与核验
# ============================================================

def create_work_permit(values: dict[str, Any]) -> dict[str, Any]:
    """登记一条在途开工申请；申报值必须与当前有效区片对得上。"""
    missing = [f for f in PERMIT_REQUIRED_FIELDS if not str(values.get(f) or "").strip()]
    if missing:
        raise ZoneImportError(f"缺少必填字段：{'、'.join(missing)}", [{"问题": "必填缺失"}])

    wetland_code = str(values["湿地编号"]).strip()
    zone_name = str(values["分区名称"]).strip()
    area = _parse_area(values.get("申报面积公顷"))
    level = str(values["申报保护等级"]).strip()

    errors: list[str] = []
    if area is None or area <= 0:
        errors.append("申报面积不是合法正数")
    if level not in ALLOWED_LEVELS:
        errors.append(f"申报保护等级「{level}」不合法")

    zone = find_active_zone(wetland_code, zone_name)
    if zone is None:
        errors.append(f"当前有效分区中不存在 {wetland_code}/{zone_name}，无法提交开工申请")

    if errors:
        raise ZoneImportError("开工申请校验未通过", [{"分区名称": zone_name, "问题": "；".join(errors)}])

    # 申报口径必须与当前有效区片一致，否则不能进入在途队列。
    if area != float(zone["面积公顷"]) or level != zone["保护等级"]:
        raise ZoneImportError(
            "申报面积或保护等级与当前有效区片不一致，请按现行分区申报",
            [{
                "分区名称": zone_name,
                "问题": (
                    f"申报 {area}公顷/{level}，有效区片为 "
                    f"{zone['面积公顷']}公顷/{zone['保护等级']}"
                ),
            }],
        )

    rows = _store().rows("eco_work_permit")
    permit_id = _next_id("eco_work_permit")
    entry = {
        "id": permit_id,
        "status": "待核验",
        "pending": True,
        "abnormal": False,
        "登记编号": f"EWP-{permit_id:04d}",
        "工程名称": str(values["工程名称"]).strip(),
        "湿地编号": wetland_code,
        "分区名称": zone_name,
        "申报面积公顷": area,
        "申报保护等级": level,
        "依据分区版本": zone["分区版本"],
        "负责人": str(values.get("负责人") or "").strip(),
        "申报日期": _now_text()[:10],
        "关联回执编号": "",
        "补件次数": 0,
        "补件说明": [],
        "备注说明": str(values.get("备注说明") or "").strip(),
    }
    rows.append(entry)
    return entry


def supplement_work_permit(permit_id: int, values: dict[str, Any]) -> dict[str, Any]:
    """受影响的在途申请从原工程补件，按当前有效区片更新申报口径。"""
    permit = _store().find("eco_work_permit", permit_id)
    if permit is None:
        raise ZoneImportError(f"开工申请 {permit_id} 不存在", [{"permit_id": permit_id}])
    if permit["status"] != "需补件":
        raise ZoneImportError(
            f"开工申请当前状态为「{permit['status']}」，只有需补件的申请可以补件",
            [{"permit_id": permit_id, "问题": "状态不允许补件"}],
        )

    zone = find_active_zone(permit["湿地编号"], permit["分区名称"])
    if zone is None:
        raise ZoneImportError(
            f"{permit['湿地编号']}/{permit['分区名称']}在当前有效分区中不存在，无法补件",
            [{"permit_id": permit_id}],
        )

    note = str(values.get("补件说明") or "").strip() or "按最新有效分区补齐申报"
    permit["申报面积公顷"] = float(zone["面积公顷"])
    permit["申报保护等级"] = zone["保护等级"]
    permit["依据分区版本"] = zone["分区版本"]
    permit["补件次数"] = int(permit.get("补件次数", 0)) + 1
    permit["补件说明"] = [*permit.get("补件说明", []), {
        "时间": _now_text(),
        "说明": note,
        "补齐后版本": zone["分区版本"],
        "补齐后面积公顷": zone["面积公顷"],
        "补齐后保护等级": zone["保护等级"],
    }]
    permit["status"] = "待核验"
    permit["abnormal"] = False
    permit.pop("影响说明", None)
    return permit


def verify_work_permit(permit_id: int) -> dict[str, Any]:
    """一次开工核验：同一版本内同时核对面积与保护等级，禁止新旧混用。"""
    permit = _store().find("eco_work_permit", permit_id)
    if permit is None:
        raise ZoneImportError(f"开工申请 {permit_id} 不存在", [{"permit_id": permit_id}])

    # 已办结工程：按原保护区与实际许可面积查证，不受新版分区影响。
    if permit["status"] == PERMIT_FINISHED_STATUS:
        return {
            "permit_id": permit_id,
            "登记编号": permit["登记编号"],
            "工程名称": permit["工程名称"],
            "核验结论": "历史工程沿用原分区查证",
            "eligible": True,
            "查证范围": "仅按办结时的原保护区与实际许可面积查证",
            "依据分区版本": permit["依据分区版本"],
            "核验面积公顷": permit.get("许可面积公顷", permit["申报面积公顷"]),
            "核验保护等级": permit.get("许可保护等级", permit["申报保护等级"]),
            "混用新旧数据": False,
            "明细": ["该工程在旧分区下已办结，保留原保护区与实际许可面积，不套用新分区"],
        }

    if permit["status"] == "需补件":
        return {
            "permit_id": permit_id,
            "登记编号": permit["登记编号"],
            "工程名称": permit["工程名称"],
            "核验结论": "暂不通过：受分区变动影响，需从原工程补件",
            "eligible": False,
            "查证范围": "在途申请按当前有效分区核验",
            "依据分区版本": None,
            "关联回执编号": permit.get("关联回执编号", ""),
            "混用新旧数据": False,
            "明细": [permit.get("影响说明", "申报依据已随分区变动失效")],
        }

    # 在途待核验：只允许使用当前有效版本的同一块地，面积、等级同时比对。
    zone = find_active_zone(permit["湿地编号"], permit["分区名称"])
    if zone is None:
        return {
            "permit_id": permit_id,
            "登记编号": permit["登记编号"],
            "工程名称": permit["工程名称"],
            "核验结论": "不通过：申报区片在当前有效分区中不存在",
            "eligible": False,
            "查证范围": "在途申请按当前有效分区核验",
            "依据分区版本": None,
            "混用新旧数据": False,
            "明细": [f"{permit['湿地编号']}/{permit['分区名称']}已不在有效分区内"],
        }

    version_mismatch = permit["依据分区版本"] != zone["分区版本"]
    area_match = float(permit["申报面积公顷"]) == float(zone["面积公顷"])
    level_match = permit["申报保护等级"] == zone["保护等级"]
    # 禁止的是同一块地“面积/保护等级”的新旧混用；仅版本号不同而区片口径未变，
    # 不构成混用，在途申请仍按当前有效区片核验通过。
    mixed = not (area_match and level_match)

    detail = [
        f"申报依据版本 {permit['依据分区版本']}，有效版本 {zone['分区版本']}",
        f"申报面积 {permit['申报面积公顷']}公顷，有效面积 {zone['面积公顷']}公顷",
        f"申报等级 {permit['申报保护等级']}，有效等级 {zone['保护等级']}",
    ]
    if version_mismatch and not mixed:
        detail.append("区片面积与保护等级未发生变动，版本差异仅作留痕，不影响开工资格")
    eligible = not mixed
    result = {
        "permit_id": permit_id,
        "登记编号": permit["登记编号"],
        "工程名称": permit["工程名称"],
        "核验结论": "通过：申报与当前有效分区完全一致" if eligible else "不通过：新旧面积或保护等级不可混用",
        "eligible": eligible,
        "查证范围": "在途申请按当前有效分区核验",
        "依据分区版本": zone["分区版本"],
        "核验面积公顷": zone["面积公顷"],
        "核验保护等级": zone["保护等级"],
        "混用新旧数据": mixed,
        "明细": detail,
    }
    if eligible:
        permit["status"] = "核验通过"
        permit["pending"] = False
        permit["abnormal"] = False
        permit["最近核验"] = _now_text()
    else:
        permit["abnormal"] = True
        permit["最近核验"] = _now_text()
    return result


def list_receipts(wetland_code: str | None = None) -> list[dict[str, Any]]:
    rows = _store().rows("wetland_zone_receipt")
    if wetland_code:
        rows = [r for r in rows if r.get("湿地编号") == wetland_code]
    return rows


def list_permits(wetland_code: str | None = None) -> list[dict[str, Any]]:
    rows = _store().rows("eco_work_permit")
    if wetland_code:
        rows = [r for r in rows if r.get("湿地编号") == wetland_code]
    return rows
