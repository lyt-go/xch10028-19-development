"""FEAT-934 层位关系定位全流程验证脚本（受信任的项目自测，使用独立临时库）。"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 独立空库，避免污染开发库
_tmp = tempfile.mkdtemp(prefix="wb-test-")
os.environ["WORKBENCH_DB"] = os.path.join(_tmp, "test.sqlite3")

from app.services.stratum_positioning import stratum_positioning_service as svc  # noqa: E402

PASS, FAIL = "PASS", "FAIL"
results = []


def check(name, cond, detail=""):
    results.append((PASS if cond else FAIL, name, detail))
    print(f"[{PASS if cond else FAIL}] {name} {detail}")


# 1) 带层号筛选：邻方同层号被排除
r = svc.filter_relations("TREN-0100", "东壁", "第3层", feature_code="FEAT-934")
# 第3层被 REL-0001(2→3)、REL-0002(3→4)、REL-0003(3→2) 三条边触及
check("筛选第3层命中本壁面关系", len(r["relations"]) == 3, str(len(r["relations"])))
check("邻方第3层不参与定位单", "TREN-0101·第3层" in r["excluded_neighbor_layers"],
      str(r["excluded_neighbor_layers"]))
check("回环边被识别", set(r["cyclic_edge_ids"]) == {1, 3})
check("回环关系不可确认先后", all(not e["可确认先后"] for e in r["disputed_relations"]))
check("生成搜索引用编号", bool(r["引用编号"]))

# 2) 从筛选生成一张新定位单
sheet = svc.create_positioning_sheet("TREN-0100", "东壁", feature_code="FEAT-934",
                                     sheet_title="FEAT-934东壁定位单")
check("生成定位单", sheet["ok"], sheet.get("message", ""))
new_sheet_id = sheet["sheet"]["id"]
check("定位单记录排除邻方层", "TREN-0101·第3层" in sheet["sheet"]["排除邻方层"])

# 3) 据定位单发起壁面复核（关联本次有效壁面）
rev = svc.create_wall_review(new_sheet_id, "复核员甲")
check("发起壁面复核", rev["ok"], rev.get("message", ""))
review_id = rev["review"]["id"]
check("有效壁面层正确", rev["review"]["有效壁面层"] == ["第2层", "第3层", "第4层"])
check("争议组为第2/3层", set(rev["review"]["争议组层号"]) == {"第2层", "第3层"})
layer2 = next(x for x in rev["review"]["层复核"] if x["层位号"] == "第2层")
check("第2层有独立壁面照片", layer2["独立壁面照片"] is True)
check("第2层有直接实测层序", layer2["直接实测层序"] is True)
layer3 = next(x for x in rev["review"]["层复核"] if x["层位号"] == "第3层")
# 新建申请时回环上的层初始即为「争议待办」（预置 REV-0001 里第3层为复核员选定的待复核层）
check("第3层在回环上并初始为争议待办",
      layer3["复核状态"] == "争议待办" and layer3["在回环上"] is True)

# 4) 冲突下查询可正式复核的层
reviewable = svc.reviewable_layers(review_id)
can_formal = {x["层位号"]: x["可正式复核"] for x in reviewable["layers"]}
check("第4层可正式复核", can_formal.get("第4层") is True)
check("第2层争议中暂不可正式复核", can_formal.get("第2层") is False)
check("第3层争议中暂不可正式复核", can_formal.get("第3层") is False)
check("第2层可限定范围复核",
      next(x for x in reviewable["layers"] if x["层位号"] == "第2层")["可限定范围复核"] is True)

# 5) 回环层不能正式复核
blocked = svc.act_layer(review_id, "第2层", "正式复核")
check("回环层正式复核被拦截", not blocked["ok"], blocked.get("message", ""))

# 6) 限定范围接受：缺范围被拦，补齐后通过
no_scope = svc.act_layer(review_id, "第2层", "限定范围接受")
check("限定范围缺实测范围被拦", not no_scope["ok"])
ok_scope = svc.act_layer(review_id, "第2层", "限定范围接受",
                         limited_scope="东壁第2层深0-28cm实测段",
                         remark="以独立照片+实测层序先行接受")
check("第2层限定范围接受成功", ok_scope["ok"], ok_scope.get("message", ""))

# 7) 第4层正式复核（关系明确）
ok4 = svc.act_layer(review_id, "第4层", "正式复核")
check("第4层正式复核成功", ok4["ok"])

# 8) 退回第3层说明给原记录员核对，提交应被拦
ret = svc.act_layer(review_id, "第3层", "退回原记录员核对", remark="总剖面交叉说明需核对")
check("第3层退回核对", ret["ok"])
submit_blocked = svc.submit_wall_review(review_id)
check("存在退回核对层时提交被拦", not submit_blocked["ok"], submit_blocked.get("message", ""))

# 9) 原记录员核对后第3层处理，原复核员提交含第2层的壁面申请
svc.act_layer(review_id, "第3层", "标记争议", remark="争议组待后续全部办完")
submit_ok = svc.submit_wall_review(review_id)
check("处理完退回层后提交成功", submit_ok["ok"], submit_ok.get("message", ""))
check("申请状态为已提交", submit_ok["review"]["status"] == "已提交")

# 10) 打开两条相反证据
detail = svc.get_wall_review(review_id)
opp = detail["opposite_evidence"]
check("可打开两条相反证据", len(opp) == 2,
      str([(e["上层位号"], e["下层位号"]) for e in opp]))
check("相反证据方向互逆",
      {e["id"] for e in opp} == {1, 3})

# 11) 已记录关联与原图始终可查
links2 = svc.layer_record_links(review_id, "第2层")
check("第2层可查原图(照片+绘图)",
      len(links2["photos"]) >= 1 and len(links2["drawings"]) >= 1)
check("第2层可查关联关系", len(links2["relations"]) == 2)
links_bad = svc.layer_record_links(review_id, "第9层")
check("有效壁面外的层无关联记录", not links_bad["ok"])

# 12) 保留上次搜索及引用编号
last = svc.last_search("TREN-0100", "东壁")
check("可读取上次搜索引用编号", last["last_search"] is not None
      and last["last_search"]["引用编号"].startswith("REF-"))

# 13) 补报重复方向边被拦
dup = svc.add_relation({
    "所属探方": "TREN-0100", "所属壁面": "东壁",
    "上层位号": "第2层", "下层位号": "第3层",
    "关系类型": "叠压", "来源": "重复补报",
})
check("重复方向关系补报被拦", not dup["ok"])

# 14) 补报一条新边并查看变更影响层
new_edge = svc.add_relation({
    "所属探方": "TREN-0100", "所属壁面": "东壁",
    "上层位号": "第4层", "下层位号": "第5层",
    "关系类型": "叠压", "来源": "现场补报",
    "证据类型": "壁面观察补报", "证据引用": "补报-002",
    "记录人": "技师G", "记录日期": "2024-04-03",
})
check("补报新关系边成功", new_edge["ok"], new_edge.get("message", ""))
check("补报后可查看变更影响层",
      set(new_edge["impact"]["影响层位"]) == {"第4层", "第5层"})
check("影响到既有壁面申请",
      any(x["id"] == review_id for x in new_edge["impact"]["影响壁面申请"]))

# 15) 缺必填校验
miss = svc.add_relation({"所属探方": "TREN-0100"})
check("补报缺必填字段被拦", not miss["ok"])

# 16) 必选筛选条件校验
bad_filter = svc.filter_relations("", "东壁")
check("缺探方筛选被拦", not bad_filter["ok"])

print("\n==== 汇总 ====")
fails = [x for x in results if x[0] == FAIL]
for s, n, d in results:
    print(s, n, d)
print(f"\n共 {len(results)} 项，失败 {len(fails)} 项")
raise SystemExit(1 if fails else 0)
