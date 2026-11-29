"""湿地分区与开工核验专用接口。

路由层只做参数装配与异常转译，全部业务判断位于 app.wetland_domain。
路径前缀使用 wetland-mgmt，避免与通用资源路由 /api/{module} 动态匹配冲突，
并在路由汇总中先于资源路由注册。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app import wetland_domain as domain
from app.schemas import SupplementPayload, WorkPermitPayload, ZoneImportPayload

router = APIRouter(prefix="/api/wetland-mgmt", tags=["湿地分区与开工核验"])


@router.get("/wetlands/{wetland_id}/detail")
def wetland_detail(wetland_id: int) -> dict[str, Any]:
    """湿地档案详情：有效区片、版本历史、变动回执、在途开工申请。"""
    detail = domain.wetland_detail(wetland_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"湿地档案 {wetland_id} 不存在")
    return detail


@router.post("/zones/import")
def import_zones(payload: ZoneImportPayload) -> dict[str, Any]:
    """导入新版分区表，返回分区变动回执与受影响的在途开工申请。"""
    try:
        result = domain.import_zone_table(
            payload.湿地编号,
            payload.分区版本,
            payload.rows,
            operator=payload.负责人 or "",
        )
    except domain.ZoneImportError as exc:
        raise HTTPException(status_code=422, detail={"message": exc.message, "errors": exc.errors})
    return {"ok": True, **result}


@router.get("/zones")
def list_zones(湿地编号: str | None = None, 版本: str | None = None) -> dict[str, Any]:
    """查询分区：默认返回有效区片，指定版本时返回该版本（含历史）区片。"""
    if 版本:
        if not 湿地编号:
            raise HTTPException(status_code=400, detail="按版本查询必须提供湿地编号")
        items = domain.zones_of_version(湿地编号, 版本)
    elif 湿地编号:
        items = domain.active_zones(湿地编号)
    else:
        from app.store import store
        items = [row for row in store.rows("wetland_zone") if row.get("is_active")]
    return {"items": items, "total": len(items)}


@router.get("/receipts")
def list_receipts(湿地编号: str | None = None) -> dict[str, Any]:
    """分区变动回执列表。"""
    items = domain.list_receipts(湿地编号)
    return {"items": items, "total": len(items)}


@router.get("/permits")
def list_permits(湿地编号: str | None = None) -> dict[str, Any]:
    """生态修复开工申请列表。"""
    items = domain.list_permits(湿地编号)
    return {"items": items, "total": len(items)}


@router.post("/permits")
def create_permit(payload: WorkPermitPayload) -> dict[str, Any]:
    """提交一条在途开工申请（申报口径须与当前有效分区一致）。"""
    try:
        entry = domain.create_work_permit(payload.values)
    except domain.ZoneImportError as exc:
        raise HTTPException(status_code=422, detail={"message": exc.message, "errors": exc.errors})
    return {"ok": True, "entry": entry}


@router.post("/permits/{permit_id}/verify")
def verify_permit(permit_id: int) -> dict[str, Any]:
    """开工核验：同版本同时核对面积与保护等级，历史工程按原分区查证。"""
    try:
        return domain.verify_work_permit(permit_id)
    except domain.ZoneImportError as exc:
        raise HTTPException(status_code=404, detail={"message": exc.message, "errors": exc.errors})


@router.post("/permits/{permit_id}/supplement")
def supplement_permit(permit_id: int, payload: SupplementPayload) -> dict[str, Any]:
    """受影响的在途申请从原工程补件，按当前有效分区更新申报。"""
    try:
        entry = domain.supplement_work_permit(permit_id, {"补件说明": payload.补件说明 or ""})
    except domain.ZoneImportError as exc:
        raise HTTPException(status_code=422, detail={"message": exc.message, "errors": exc.errors})
    return {"ok": True, "entry": entry}
