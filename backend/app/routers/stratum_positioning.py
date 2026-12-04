"""层位关系定位专用路由：层位关系筛选、定位单、补报边与壁面复核。

这些接口承载带业务判断的流程，区别于通用资源路由的增删查动作。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.stratum_positioning import stratum_positioning_service as service

router = APIRouter(prefix="/api/stratum-positioning", tags=["层位关系定位"])


def _ensure(result: dict[str, Any]) -> dict[str, Any]:
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("message", "操作失败"))
    return result


class FilterPayload(BaseModel):
    trench: str
    wall: str
    layer: str = ""
    feature_code: str = ""
    save_search: bool = True


class SheetPayload(BaseModel):
    trench: str
    wall: str
    layer: str = ""
    feature_code: str = ""
    sheet_title: str = ""


class RelationPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class ReviewCreatePayload(BaseModel):
    sheet_id: int
    reviewer: str
    layer_scope: list[str] | None = None


class LayerActionPayload(BaseModel):
    layer: str
    action: str
    limited_scope: str = ""
    remark: str = ""


@router.post("/filter")
def filter_relations(payload: FilterPayload) -> dict[str, Any]:
    """层位关系筛选：按探方+壁面+层号查询先后关系并做回环检测。"""
    return _ensure(service.filter_relations(
        payload.trench, payload.wall, payload.layer,
        feature_code=payload.feature_code, save_search=payload.save_search,
    ))


@router.get("/last-search")
def last_search(trench: str = "", wall: str = "") -> dict[str, Any]:
    """保留上次已使用的搜索及其引用编号。"""
    return service.last_search(trench, wall)


@router.post("/sheets")
def create_sheet(payload: SheetPayload) -> dict[str, Any]:
    """把查到的先后关系整理成层位关系定位单。"""
    return _ensure(service.create_positioning_sheet(
        payload.trench, payload.wall, payload.layer,
        feature_code=payload.feature_code, sheet_title=payload.sheet_title,
    ))


@router.get("/sheets")
def list_sheets() -> dict[str, Any]:
    return service.list_positioning_sheets()


@router.get("/sheets/{sheet_id}")
def get_sheet(sheet_id: int) -> dict[str, Any]:
    return _ensure(service.get_positioning_sheet(sheet_id))


@router.post("/relations")
def add_relation(payload: RelationPayload) -> dict[str, Any]:
    """现场补报一条层位关系边（如反向边），返回变更影响的层。"""
    return _ensure(service.add_relation(payload.values))


@router.get("/relations/{edge_id}/impact")
def relation_impact(edge_id: int) -> dict[str, Any]:
    """补报后查看变更影响的层、定位单与壁面申请。"""
    return _ensure(service.relation_change_impact(edge_id))


@router.post("/reviews")
def create_review(payload: ReviewCreatePayload) -> dict[str, Any]:
    """据层位关系定位单关联本次有效壁面，发起壁面复核申请。"""
    return _ensure(service.create_wall_review(
        payload.sheet_id, payload.reviewer, layer_scope=payload.layer_scope,
    ))


@router.get("/reviews/{review_id}")
def get_review(review_id: int) -> dict[str, Any]:
    return _ensure(service.get_wall_review(review_id))


@router.get("/reviews/{review_id}/reviewable")
def reviewable_layers(review_id: int) -> dict[str, Any]:
    """冲突下查询：同一次壁面申请还能正式复核哪些层。"""
    return _ensure(service.reviewable_layers(review_id))


@router.post("/reviews/{review_id}/layers")
def act_layer(review_id: int, payload: LayerActionPayload) -> dict[str, Any]:
    """对单个层执行正式复核/限定范围接受/标记争议/退回原记录员核对。"""
    return _ensure(service.act_layer(
        review_id, payload.layer, payload.action,
        limited_scope=payload.limited_scope, remark=payload.remark,
    ))


@router.post("/reviews/{review_id}/submit")
def submit_review(review_id: int) -> dict[str, Any]:
    """原复核员提交含争议层的壁面申请。"""
    return _ensure(service.submit_wall_review(review_id))


@router.get("/reviews/{review_id}/layers/{layer}/links")
def layer_links(review_id: int, layer: str) -> dict[str, Any]:
    """随时可查某层已记录的关联关系与原图（照片/绘图）。"""
    return _ensure(service.layer_record_links(review_id, layer))


@router.get("/opposite-evidence/{review_id}")
def opposite_evidence(review_id: int) -> dict[str, Any]:
    """打开争议组里两条相反证据。"""
    review = _ensure(service.get_wall_review(review_id))
    return {"ok": True, "opposite_evidence": review["opposite_evidence"]}
