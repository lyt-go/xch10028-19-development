"""层位关系定位 -- 遗迹打破关系的结构化查询、层位关系定位单与壁面地层复核。

领域背景
========
遗迹档案里的「打破关系」过去只有一段填写说明，无法据此定位相关地层。本服务把
地层之间的先后关系建成有向边（``stratum_relation``），并围绕一次壁面复核提供：

* 层位关系筛选：按探方 + 壁面 + 层号查询先后关系，并做回环检测；
* 层位关系定位单（``positioning_sheet``）：把查到的先后关系整理成可复核的定位单；
* 壁面复核申请（``wall_review``）：复核员据定位单关联本次有效壁面，逐层办理复核；
* 搜索快照与引用编号：保留上次使用的检索条件及证据引用，补报后可查变更影响层。

关键业务规则
============
1. 层号在不同探方、不同壁面下可能重复：定位单先按「探方 + 壁面」区分，邻方同层号
   （如邻方第3层）不参与本张定位单。
2. 现场补报的反向边与原边闭成一圈即构成回环；回环上的两条相反关系都不能作为已确认
   的先后顺序，只能作为争议证据并列打开。
3. 地层复核只根据层位关系定位单关联本次有效壁面；有效壁面范围之外的层不进入复核。
4. 收到冲突时：同一次壁面申请可查仍能正式复核的层、可把某层说明退回原记录员重新核对，
   并能同时打开两条相反证据。
5. 有独立壁面照片和直接实测层序的层，可在限定实测范围内先行接受复核，也可等争议组
   全部办完；无论走哪条路径，已记录的关联和原图始终可查。

事务约定
========
store 只在 ``store.edit(module)`` 块内把改动写回库；跨模块的一次业务操作按模块拆成
顺序的短事务，避免嵌套写锁。所有读方法不开启事务。
"""
from __future__ import annotations

from typing import Any

from app.store import store

# 四个领域数据表（在 seed.SEED_ROWS 中注册，store 自动建表）
RELATION_MODULE = "stratum_relation"
SHEET_MODULE = "positioning_sheet"
REVIEW_MODULE = "wall_review"
SEARCH_MODULE = "relation_search"

# 单个层在一次壁面申请里的复核结论动作 -> 层复核状态
LAYER_ACTIONS = {
    "正式复核": "已复核",
    "限定范围接受": "限定范围复核",
    "标记争议": "争议待办",
    "退回原记录员核对": "退回核对",
}
# 这些层状态表示该层暂时不能正式复核
BLOCKED_LAYER_STATUS = ("争议待办", "退回核对")


def _node_key(trench: str, wall: str, layer: str) -> str:
    """同一层号必须先区分探方和壁面，故节点键包含三段。"""
    return f"{trench}|{wall}|{layer}"


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


class StratumPositioningService:
    """层位关系定位、定位单与壁面复核的领域服务。"""

    # ------------------------------------------------------------------
    # 基础读取
    # ------------------------------------------------------------------
    def _relations(self) -> list[dict[str, Any]]:
        return store.rows(RELATION_MODULE)

    def _sheets(self) -> list[dict[str, Any]]:
        return store.rows(SHEET_MODULE)

    def _reviews(self) -> list[dict[str, Any]]:
        return store.rows(REVIEW_MODULE)

    def _searches(self) -> list[dict[str, Any]]:
        return store.rows(SEARCH_MODULE)

    # ------------------------------------------------------------------
    # 回环检测：在同一「探方+壁面」的有向图上找出落在回环上的节点与边
    # ------------------------------------------------------------------
    @staticmethod
    def _cycle_elements(edges: list[dict[str, Any]]) -> tuple[set[str], set[int]]:
        adjacency: dict[str, list[tuple[str, int]]] = {}
        for edge in edges:
            src = _node_key(edge["所属探方"], edge["所属壁面"], edge["上层位号"])
            dst = _node_key(edge["所属探方"], edge["所属壁面"], edge["下层位号"])
            adjacency.setdefault(src, []).append((dst, int(edge["id"])))
            adjacency.setdefault(dst, [])

        cyclic_nodes: set[str] = set()
        cyclic_edges: set[int] = set()
        color: dict[str, int] = {node: 0 for node in adjacency}  # 0 白 1 灰 2 黑
        stack: list[str] = []
        stack_set: set[str] = set()
        edge_stack: list[int] = []

        def visit(node: str) -> None:
            color[node] = 1
            stack.append(node)
            stack_set.add(node)
            for nxt, edge_id in adjacency.get(node, []):
                edge_stack.append(edge_id)
                if color.get(nxt, 0) == 0:
                    visit(nxt)
                elif nxt in stack_set:
                    # 命中回环：回溯当前 DFS 栈，把回环上的节点和边都标记出来
                    idx = stack.index(nxt)
                    cyclic_nodes.update(stack[idx:])
                    cyclic_edges.update(edge_stack[-(len(stack) - idx):])
                edge_stack.pop()
            stack.pop()
            stack_set.discard(node)
            color[node] = 2

        for node in list(adjacency):
            if color.get(node, 0) == 0:
                visit(node)
        return cyclic_nodes, cyclic_edges

    def _annotate_edges(
        self, edges: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], set[int]]:
        """给边附加回环标记与反向边信息，返回 (带标记的边, 回环边 id 集合)。"""
        _, cyclic_edges = self._cycle_elements(edges)
        annotated: list[dict[str, Any]] = []
        for edge in edges:
            item = dict(edge)
            item["回环"] = int(edge["id"]) in cyclic_edges
            item["可确认先后"] = not item["回环"]
            reverse = next(
                (
                    other for other in edges
                    if int(other["id"]) != int(edge["id"])
                    and other["所属探方"] == edge["所属探方"]
                    and other["所属壁面"] == edge["所属壁面"]
                    and other["上层位号"] == edge["下层位号"]
                    and other["下层位号"] == edge["上层位号"]
                ),
                None,
            )
            item["反向边id"] = reverse["id"] if reverse else None
            annotated.append(item)
        return annotated, cyclic_edges

    def _excluded_neighbors(
        self, trench: str, scoped: list[dict[str, Any]]
    ) -> list[str]:
        """同层号先区分探方和壁面：列出其他探方里与本壁面层号相同、被排除的层。"""
        scoped_layers = {
            str(edge["上层位号"]) for edge in scoped
        } | {str(edge["下层位号"]) for edge in scoped}
        excluded = {
            f"{edge['所属探方']}·{layer}"
            for edge in self._relations()
            if str(edge.get("所属探方", "")) != trench
            for layer in (str(edge.get("上层位号", "")), str(edge.get("下层位号", "")))
            if layer in scoped_layers
        }
        return sorted(excluded)

    # ------------------------------------------------------------------
    # 1) 层位关系筛选
    # ------------------------------------------------------------------
    def filter_relations(
        self,
        trench: str,
        wall: str,
        layer: str = "",
        *,
        feature_code: str = "",
        save_search: bool = True,
    ) -> dict[str, Any]:
        """按探方/壁面/层号筛选层位先后关系，并做回环检测。"""
        if not trench or not wall:
            return {"ok": False, "message": "所属探方和壁面为必选筛选条件"}

        # 先按探方+壁面圈定本壁面关系，邻方同层号在此即被排除
        scoped = [
            edge for edge in self._relations()
            if str(edge.get("所属探方", "")) == trench
            and str(edge.get("所属壁面", "")) == wall
        ]
        excluded_neighbors = self._excluded_neighbors(trench, scoped)

        if layer:
            hit = [
                edge for edge in scoped
                if str(edge.get("上层位号", "")) == layer
                or str(edge.get("下层位号", "")) == layer
            ]
        else:
            hit = list(scoped)

        annotated, cyclic_edges = self._annotate_edges(scoped)
        hit_ids = {int(edge["id"]) for edge in hit}
        relations = [edge for edge in annotated if int(edge["id"]) in hit_ids]

        confirmed = [edge for edge in relations if edge["可确认先后"]]
        disputed = [edge for edge in relations if edge["回环"]]
        layers = sorted(
            {str(edge["上层位号"]) for edge in relations}
            | {str(edge["下层位号"]) for edge in relations}
        )

        search_ref = ""
        if save_search:
            search_ref = self._save_search(trench, wall, layer, feature_code, relations)

        return {
            "ok": True,
            "筛选条件": {"所属探方": trench, "所属壁面": wall, "层位号": layer,
                    "遗迹编号": feature_code},
            "引用编号": search_ref,
            "relations": relations,
            "confirmed_relations": confirmed,
            "disputed_relations": disputed,
            "cyclic_edge_ids": sorted(cyclic_edges),
            "layers_in_scope": layers,
            "excluded_neighbor_layers": excluded_neighbors,
            "total": len(relations),
        }

    def _save_search(
        self, trench: str, wall: str, layer: str, feature_code: str,
        relations: list[dict[str, Any]],
    ) -> str:
        """保留本次使用的搜索及证据引用编号（独立短事务）。"""
        with store.edit(SEARCH_MODULE):
            rows = self._searches()
            ref = f"REF-{len(rows) + 1:04d}"
            rows.append({
                "id": _next_id(rows),
                "引用编号": ref,
                "所属探方": trench,
                "所属壁面": wall,
                "层位号": layer,
                "遗迹编号": feature_code,
                "证据边id": [int(edge["id"]) for edge in relations],
                "回环边id": [int(edge["id"]) for edge in relations if edge["回环"]],
            })
        return ref

    def last_search(self, trench: str = "", wall: str = "") -> dict[str, Any]:
        """保留上次已使用的搜索及其引用编号。"""
        rows = self._searches()
        if trench:
            rows = [r for r in rows if str(r.get("所属探方", "")) == trench]
        if wall:
            rows = [r for r in rows if str(r.get("所属壁面", "")) == wall]
        if not rows:
            return {"ok": True, "last_search": None, "message": "尚无历史检索"}
        last = rows[-1]
        edges = {int(edge["id"]): edge for edge in self._relations()}
        return {
            "ok": True,
            "last_search": last,
            "evidence": [edges[eid] for eid in last.get("证据边id", []) if eid in edges],
        }

    # ------------------------------------------------------------------
    # 2) 层位关系定位单
    # ------------------------------------------------------------------
    def create_positioning_sheet(
        self, trench: str, wall: str, layer: str = "", *,
        feature_code: str = "", sheet_title: str = "",
    ) -> dict[str, Any]:
        """把筛选查到的先后关系整理成一张层位关系定位单。"""
        # filter_relations 内部自行提交检索快照事务，此处外层不持有写锁
        filtered = self.filter_relations(
            trench, wall, layer, feature_code=feature_code, save_search=True)
        if not filtered["ok"]:
            return filtered

        relations = filtered["relations"]
        with store.edit(SHEET_MODULE):
            rows = self._sheets()
            sheet_id = _next_id(rows)
            sheet = {
                "id": sheet_id,
                "定位单编号": f"POS-{sheet_id:04d}",
                "定位单名称": sheet_title or f"{trench}-{wall}层位关系定位单",
                "遗迹编号": feature_code,
                "所属探方": trench,
                "所属壁面": wall,
                "定位层位号": filtered["layers_in_scope"],
                "关系边id": [int(edge["id"]) for edge in relations],
                "确认关系id": [int(edge["id"]) for edge in filtered["confirmed_relations"]],
                "争议关系id": [int(edge["id"]) for edge in filtered["disputed_relations"]],
                "回环边id": filtered["cyclic_edge_ids"],
                "排除邻方层": filtered["excluded_neighbor_layers"],
                "搜索引用编号": filtered["引用编号"],
                "关联壁面申请id": None,
                "status": "待复核",
                "pending": True,
                "abnormal": bool(filtered["disputed_relations"]),
            }
            rows.append(sheet)
        return {"ok": True, "sheet": sheet, "filter": filtered}

    def get_positioning_sheet(self, sheet_id: int) -> dict[str, Any]:
        sheet = next((r for r in self._sheets() if int(r["id"]) == sheet_id), None)
        if sheet is None:
            return {"ok": False, "message": f"层位关系定位单 {sheet_id} 不存在"}
        scoped = [
            edge for edge in self._relations()
            if edge.get("所属探方") == sheet["所属探方"]
            and edge.get("所属壁面") == sheet["所属壁面"]
        ]
        annotated, _ = self._annotate_edges(scoped)
        ann_map = {int(edge["id"]): edge for edge in annotated}
        edges = {int(edge["id"]): edge for edge in self._relations()}
        relation_detail = [
            ann_map.get(eid, edges.get(eid))
            for eid in sheet.get("关系边id", [])
            if eid in ann_map or eid in edges
        ]
        return {"ok": True, "sheet": sheet, "relation_detail": relation_detail}

    def list_positioning_sheets(self) -> dict[str, Any]:
        return {"ok": True, "items": self._sheets(), "total": len(self._sheets())}

    # ------------------------------------------------------------------
    # 3) 补报关系边 + 变更影响层分析
    # ------------------------------------------------------------------
    def add_relation(self, values: dict[str, Any]) -> dict[str, Any]:
        required = ["所属探方", "所属壁面", "上层位号", "下层位号", "关系类型", "来源"]
        missing = [f for f in required if not str(values.get(f) or "").strip()]
        if missing:
            return {"ok": False, "message": f"缺少必填字段：{'、'.join(missing)}"}
        with store.edit(RELATION_MODULE):
            rows = self._relations()
            duplicate = next(
                (r for r in rows
                 if r["所属探方"] == values["所属探方"]
                 and r["所属壁面"] == values["所属壁面"]
                 and r["上层位号"] == values["上层位号"]
                 and r["下层位号"] == values["下层位号"]),
                None,
            )
            if duplicate is not None:
                return {"ok": False, "message": "同探方同壁面下该方向关系已存在，不能重复补报"}
            edge_id = _next_id(rows)
            edge = {
                "id": edge_id,
                "关系编号": f"REL-{edge_id:04d}",
                "所属探方": values["所属探方"],
                "所属壁面": values["所属壁面"],
                "上层位号": values["上层位号"],
                "下层位号": values["下层位号"],
                "关系类型": values["关系类型"],
                "来源": values["来源"],
                "证据类型": values.get("证据类型", ""),
                "证据引用": values.get("证据引用", ""),
                "记录人": values.get("记录人", ""),
                "记录日期": values.get("记录日期", ""),
                "备注说明": values.get("备注说明", ""),
                "status": "待核验",
                "pending": True,
                "abnormal": False,
            }
            rows.append(edge)
        # 事务提交后再做只读影响分析
        impact = self.relation_change_impact(edge_id)
        return {"ok": True, "edge": edge, **impact}

    def relation_change_impact(self, edge_id: int) -> dict[str, Any]:
        """补报一条边后，查看变更影响到哪些层、哪些定位单、哪些壁面申请。"""
        edge = next((r for r in self._relations() if int(r["id"]) == int(edge_id)), None)
        if edge is None:
            return {"ok": False, "message": f"关系边 {edge_id} 不存在"}
        scoped = [
            e for e in self._relations()
            if e.get("所属探方") == edge["所属探方"]
            and e.get("所属壁面") == edge["所属壁面"]
        ]
        _, cyclic_edges = self._cycle_elements(scoped)
        affected_layers = sorted({str(edge["上层位号"]), str(edge["下层位号"])})
        affected_sheets = [
            {"id": s["id"], "定位单编号": s["定位单编号"], "status": s.get("status")}
            for s in self._sheets()
            if s.get("所属探方") == edge["所属探方"]
            and s.get("所属壁面") == edge["所属壁面"]
            and any(layer in s.get("定位层位号", []) for layer in affected_layers)
        ]
        affected_reviews = [
            {"id": r["id"], "申请编号": r["申请编号"], "status": r.get("status")}
            for r in self._reviews()
            if r.get("所属探方") == edge["所属探方"]
            and r.get("所属壁面") == edge["所属壁面"]
        ]
        return {
            "ok": True,
            "impact": {
                "变更边id": int(edge_id),
                "影响层位": affected_layers,
                "是否形成回环": int(edge_id) in cyclic_edges,
                "当前回环边id": sorted(cyclic_edges),
                "影响定位单": affected_sheets,
                "影响壁面申请": affected_reviews,
            },
        }

    # ------------------------------------------------------------------
    # 4) 壁面复核申请：据定位单关联本次有效壁面，逐层复核
    # ------------------------------------------------------------------
    def create_wall_review(
        self, sheet_id: int, reviewer: str, *, layer_scope: list[str] | None = None,
    ) -> dict[str, Any]:
        sheet_lookup = self.get_positioning_sheet(sheet_id)
        if not sheet_lookup["ok"]:
            return sheet_lookup
        sheet = sheet_lookup["sheet"]
        layers = layer_scope or list(sheet.get("定位层位号", []))
        if not layers:
            return {"ok": False, "message": "定位单未关联任何层位，无法发起壁面复核"}

        disputed_layers = self._layers_of_edges(sheet.get("争议关系id", []), sheet)
        cyclic_set = set(sheet.get("回环边id", []))
        layer_rows = []
        for layer in layers:
            has_photo = self._layer_has_independent_photo(
                sheet["所属探方"], sheet["所属壁面"], layer)
            has_measure = self._layer_has_measurement(
                sheet["所属探方"], sheet["所属壁面"], layer)
            layer_rows.append({
                "层位号": layer,
                "复核状态": "争议待办" if layer in disputed_layers else "待复核",
                "独立壁面照片": has_photo,
                "直接实测层序": has_measure,
                "在回环上": layer in disputed_layers,
                "回环边id": [eid for eid in cyclic_set
                          if self._edge_touches_layer(eid, layer)],
                "限定实测范围": "",
                "复核备注": "",
            })

        with store.edit(REVIEW_MODULE):
            rows = self._reviews()
            review_id = _next_id(rows)
            review = {
                "id": review_id,
                "申请编号": f"REV-{review_id:04d}",
                "遗迹编号": sheet.get("遗迹编号", ""),
                "定位单id": sheet_id,
                "定位单编号": sheet.get("定位单编号", ""),
                "所属探方": sheet["所属探方"],
                "所属壁面": sheet["所属壁面"],
                "复核员": reviewer,
                "有效壁面层": layers,
                "层复核": layer_rows,
                "争议组层号": sorted(disputed_layers),
                "status": "待提交",
                "pending": True,
                "abnormal": bool(disputed_layers),
            }
            rows.append(review)

        # 定位单与有效壁面绑定（另一个模块的独立短事务）
        with store.edit(SHEET_MODULE):
            target_sheet = next(
                (s for s in self._sheets() if int(s["id"]) == sheet_id), None)
            if target_sheet is not None:
                target_sheet["关联壁面申请id"] = review_id
        return {"ok": True, "review": review}

    def _layers_of_edges(self, edge_ids: list[int], sheet: dict[str, Any]) -> set[str]:
        edges = {int(e["id"]): e for e in self._relations()}
        touched: set[str] = set()
        for eid in edge_ids:
            edge = edges.get(int(eid))
            if edge:
                touched.add(str(edge["上层位号"]))
                touched.add(str(edge["下层位号"]))
        return {layer for layer in touched if layer in sheet.get("定位层位号", [])}

    def _edge_touches_layer(self, edge_id: int, layer: str) -> bool:
        edge = next((e for e in self._relations() if int(e["id"]) == int(edge_id)), None)
        return bool(edge and (str(edge["上层位号"]) == layer or str(edge["下层位号"]) == layer))

    def _layer_evidence(self, trench: str, wall: str, layer: str) -> dict[str, Any]:
        photos = [
            r for r in store.rows("photography_log")
            if str(r.get("所属探方", "")) == trench
            and str(r.get("所属壁面", "")) == wall
            and str(r.get("拍摄层位", "")) == layer
        ]
        drawings = [
            r for r in store.rows("drawing_archive")
            if str(r.get("所属探方", "")) == trench
            and str(r.get("所属壁面", "")) == wall
            and str(r.get("绘制层位", "")) == layer
        ]
        return {"photos": photos, "drawings": drawings}

    def _layer_has_independent_photo(self, trench: str, wall: str, layer: str) -> bool:
        return bool(self._layer_evidence(trench, wall, layer)["photos"])

    def _layer_has_measurement(self, trench: str, wall: str, layer: str) -> bool:
        return bool(self._layer_evidence(trench, wall, layer)["drawings"])

    def get_wall_review(self, review_id: int) -> dict[str, Any]:
        review = next((r for r in self._reviews() if int(r["id"]) == review_id), None)
        if review is None:
            return {"ok": False, "message": f"壁面复核申请 {review_id} 不存在"}
        evidence = {
            layer_row["层位号"]: self._layer_evidence(
                review["所属探方"], review["所属壁面"], layer_row["层位号"])
            for layer_row in review.get("层复核", [])
        }
        return {
            "ok": True,
            "review": review,
            "layer_evidence": evidence,
            "opposite_evidence": self._opposite_evidence(review),
            "reviewable_layers": self.reviewable_layers(review_id).get("layers", []),
        }

    def _opposite_evidence(self, review: dict[str, Any]) -> list[dict[str, Any]]:
        """打开争议组里两条相反方向的边及其证据。"""
        sheet = next(
            (s for s in self._sheets()
             if int(s["id"]) == int(review.get("定位单id"))),
            None,
        )
        if sheet is None:
            return []
        edges = {int(e["id"]): e for e in self._relations()}
        return [edges[int(eid)] for eid in sheet.get("争议关系id", []) if int(eid) in edges]

    def reviewable_layers(self, review_id: int) -> dict[str, Any]:
        """冲突下查询：同一次壁面申请里哪些层还能正式复核。"""
        review = next((r for r in self._reviews() if int(r["id"]) == review_id), None)
        if review is None:
            return {"ok": False, "message": f"壁面复核申请 {review_id} 不存在"}
        layers = []
        for layer_row in review.get("层复核", []):
            layer = layer_row["层位号"]
            blocked = layer_row["复核状态"] in BLOCKED_LAYER_STATUS
            layers.append({
                "层位号": layer,
                "当前状态": layer_row["复核状态"],
                "可正式复核": not blocked,
                "独立壁面照片": layer_row["独立壁面照片"],
                "直接实测层序": layer_row["直接实测层序"],
                "可限定范围复核": (layer_row["独立壁面照片"] and layer_row["直接实测层序"]),
                "原因": "处于回环争议组，先后顺序未确认" if layer_row["在回环上"] else "",
            })
        return {"ok": True, "layers": layers}

    def act_layer(
        self, review_id: int, layer: str, action: str, *,
        limited_scope: str = "", remark: str = "",
    ) -> dict[str, Any]:
        """对壁面申请中的单个层执行复核动作。"""
        if action not in LAYER_ACTIONS:
            return {"ok": False,
                    "message": f"动作「{action}」不属于壁面层复核可执行范围"}
        with store.edit(REVIEW_MODULE):
            review = next(
                (r for r in self._reviews() if int(r["id"]) == review_id), None)
            if review is None:
                return {"ok": False, "message": f"壁面复核申请 {review_id} 不存在"}
            target = next((r for r in review["层复核"] if r["层位号"] == layer), None)
            if target is None:
                return {"ok": False,
                        "message": f"层 {layer} 不在本次有效壁面（{review['所属壁面']}）范围内"}

            if action == "正式复核" and target["在回环上"]:
                return {"ok": False,
                        "message": f"{layer}处于回环争议组，两条相反关系不能作为已确认先后顺序，不能正式复核"}
            if action == "限定范围接受":
                if not (target["独立壁面照片"] and target["直接实测层序"]):
                    return {"ok": False,
                            "message": f"{layer}缺少独立壁面照片或直接实测层序，不能限定范围接受复核"}
                if not limited_scope:
                    return {"ok": False, "message": "限定范围接受复核必须填写限定的实测范围"}
                target["限定实测范围"] = limited_scope
            if action == "退回原记录员核对":
                review["abnormal"] = True
            target["复核状态"] = LAYER_ACTIONS[action]
            if remark:
                target["复核备注"] = remark
            review["pending"] = any(
                r["复核状态"] in ("待复核", "争议待办", "退回核对")
                for r in review["层复核"]
            )
        return {"ok": True, "review": review, "layer": target}

    def submit_wall_review(self, review_id: int) -> dict[str, Any]:
        """原复核员提交壁面申请（含争议层）。退回核对的层须先处理。"""
        with store.edit(REVIEW_MODULE):
            review = next(
                (r for r in self._reviews() if int(r["id"]) == review_id), None)
            if review is None:
                return {"ok": False, "message": f"壁面复核申请 {review_id} 不存在"}
            returned = [
                r["层位号"] for r in review["层复核"]
                if r["复核状态"] == "退回核对"
            ]
            if returned:
                return {"ok": False,
                        "message": f"{'、'.join(returned)}说明仍在原记录员核对中，暂不能提交"}
            review["status"] = "已提交"
            review["pending"] = False

        sheet_id = review.get("定位单id")
        with store.edit(SHEET_MODULE):
            sheet = next((s for s in self._sheets() if int(s["id"]) == int(sheet_id)), None)
            if sheet is not None:
                sheet["status"] = "已关联壁面复核"
        return {"ok": True, "review": review}

    # ------------------------------------------------------------------
    # 5) 已记录关联与原图始终可查
    # ------------------------------------------------------------------
    def layer_record_links(self, review_id: int, layer: str) -> dict[str, Any]:
        review = next((r for r in self._reviews() if int(r["id"]) == review_id), None)
        if review is None:
            return {"ok": False, "message": f"壁面复核申请 {review_id} 不存在"}
        if layer not in review.get("有效壁面层", []):
            return {"ok": False,
                    "message": f"第{layer}层不属于本次有效壁面，无关联记录"}
        evidence = self._layer_evidence(review["所属探方"], review["所属壁面"], layer)
        scoped = [
            e for e in self._relations()
            if e.get("所属探方") == review["所属探方"]
            and e.get("所属壁面") == review["所属壁面"]
        ]
        annotated, _ = self._annotate_edges(scoped)
        ann_map = {int(e["id"]): e for e in annotated}
        relations = [
            ann_map.get(int(e["id"]), e) for e in scoped
            if str(e.get("上层位号")) == layer or str(e.get("下层位号")) == layer
        ]
        return {
            "ok": True,
            "层位号": layer,
            "relations": relations,
            "photos": evidence["photos"],
            "drawings": evidence["drawings"],
        }


# 单例，供路由调用
stratum_positioning_service = StratumPositioningService()
