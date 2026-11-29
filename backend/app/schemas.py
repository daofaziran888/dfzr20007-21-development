"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class ZoneRowPayload(BaseModel):
    """分区表导入中的单行申报。"""

    湿地编号: str
    分区名称: str
    面积公顷: float
    保护等级: str
    分区版本: str
    备注说明: str | None = None


class ZoneImportPayload(BaseModel):
    """一版分区表导入请求。"""

    湿地编号: str
    分区版本: str
    rows: list[dict[str, Any]]
    负责人: str | None = None


class WorkPermitPayload(BaseModel):
    """生态修复开工申请登记。"""

    values: dict[str, Any] = Field(default_factory=dict)


class SupplementPayload(BaseModel):
    """在途开工申请从原工程补件。"""

    补件说明: str | None = None
