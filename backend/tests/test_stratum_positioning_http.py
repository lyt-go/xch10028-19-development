"""通过真实 HTTP（stdlib urllib，无需额外依赖）验证层位关系定位路由。

前置：后端以独立 WORKBENCH_DB 启动在 127.0.0.1:8011。
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get("POSITIONING_BASE", "http://127.0.0.1:8011")
API = f"{BASE}/api/stratum-positioning"
results = []


def check(name, cond, detail=""):
    results.append(("PASS" if cond else "FAIL", name, detail))
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")


def call(method, path, payload=None, expect_error=False):
    data = json.dumps(payload).encode() if payload is not None else None
    # 路径里的中文层号需做百分号编码
    encoded_path = urllib.parse.quote(path, safe="/?=&")
    req = urllib.request.Request(
        f"{API}{encoded_path}", data=data, method=method,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read().decode())
        if expect_error:
            return exc.code, body
        raise AssertionError(f"{method} {path} 意外失败: {body}")


# A. 预置定位单与壁面申请可读
status, sheet = call("GET", "/sheets/1")
check("预置定位单可读", status == 200 and sheet["sheet"]["定位单编号"] == "POS-0001")
check("定位单标注排除邻方层", "TREN-0101·第3层" in sheet["sheet"]["排除邻方层"])

status, review = call("GET", "/reviews/1")
check("预置壁面申请可读", review["review"]["申请编号"] == "REV-0001")
check("预置申请关联本次有效壁面三层",
      review["review"]["有效壁面层"] == ["第2层", "第3层", "第4层"])
check("可打开两条相反证据",
      {(e["上层位号"], e["下层位号"]) for e in review["opposite_evidence"]}
      == {("第2层", "第3层"), ("第3层", "第2层")})

# B. 冲突下查询可正式复核的层
status, reviewable = call("GET", "/reviews/1/reviewable")
can = {x["层位号"]: x for x in reviewable["layers"]}
check("第4层可正式复核", can["第4层"]["可正式复核"] is True)
check("第2层可限定范围复核(有独立照片+实测)", can["第2层"]["可限定范围复核"] is True)

# C. 回环层不能正式复核（路由返回 400）
code, body = call("POST", "/reviews/1/layers",
                  {"layer": "第2层", "action": "正式复核"}, expect_error=True)
check("回环层正式复核被路由拦截", code == 400, body.get("detail", ""))

# D. 第2层限定范围接受（有独立壁面照片和直接实测层序）
code, body = call("POST", "/reviews/1/layers",
                  {"layer": "第2层", "action": "限定范围接受"}, expect_error=True)
check("限定范围缺实测范围被拦", code == 400)
status, body = call("POST", "/reviews/1/layers", {
    "layer": "第2层", "action": "限定范围接受",
    "limited_scope": "东壁第2层深0-28cm实测段", "remark": "先行接受"})
check("第2层限定范围接受成功", status == 200 and body["layer"]["复核状态"] == "限定范围复核")

# E. 第4层正式复核
status, body = call("POST", "/reviews/1/layers",
                    {"layer": "第4层", "action": "正式复核"})
check("第4层正式复核成功", body["layer"]["复核状态"] == "已复核")

# F. 退回第3层给原记录员核对 → 提交被拦；处理后再提交
status, _ = call("POST", "/reviews/1/layers",
                 {"layer": "第3层", "action": "退回原记录员核对", "remark": "交叉说明待核"})
code, body = call("POST", "/reviews/1/submit", {}, expect_error=True)
check("退回核对未处理时提交被拦", code == 400)
call("POST", "/reviews/1/layers", {"layer": "第3层", "action": "标记争议"})
status, body = call("POST", "/reviews/1/submit", {})
check("原复核员提交含第2层的壁面申请成功",
      status == 200 and body["review"]["status"] == "已提交")

# G. 已记录关联与原图始终可查
status, links = call("GET", "/reviews/1/layers/第2层/links")
check("第2层原图可查", len(links["photos"]) >= 1 and len(links["drawings"]) >= 1)
check("第2层关联关系可查", len(links["relations"]) == 2)

# H. 上次搜索及引用编号
status, last = call("GET", "/last-search?trench=TREN-0100&wall=东壁")
check("上次搜索引用编号可查",
      last["last_search"] is not None
      and last["last_search"]["引用编号"].startswith("REF-"))

# I. 补报反向边并查看变更影响（在新壁面/新申请上演示补报成环）
# 北壁先补一条正向边，再据它建定位单与壁面申请，最后补反向边闭成一圈
status, edge_a = call("POST", "/relations", {"values": {
    "所属探方": "TREN-0100", "所属壁面": "北壁",
    "上层位号": "第2层", "下层位号": "第3层",
    "关系类型": "叠压", "来源": "实测层序"}})
check("北壁正向边补报成功", status == 200 and edge_a["impact"]["是否形成回环"] is False)
status, north_sheet = call("POST", "/sheets", {
    "trench": "TREN-0100", "wall": "北壁",
    "feature_code": "FEAT-934", "sheet_title": "北壁定位单"})
north_sheet_id = north_sheet["sheet"]["id"]
status, created_review = call("POST", "/reviews",
                              {"sheet_id": north_sheet_id, "reviewer": "复核员乙"})
north_review_id = created_review["review"]["id"]
# 再补反向边闭成一圈
status, edge_b = call("POST", "/relations", {"values": {
    "所属探方": "TREN-0100", "所属壁面": "北壁",
    "上层位号": "第3层", "下层位号": "第2层",
    "关系类型": "疑似叠压", "来源": "现场补报反向边"}})
check("补报反向边识别成环", edge_b["impact"]["是否形成回环"] is True)
check("补报后可查看变更影响层",
      set(edge_b["impact"]["影响层位"]) == {"第2层", "第3层"})
check("补报变更影响到壁面申请",
      any(x["id"] == north_review_id for x in edge_b["impact"]["影响壁面申请"]))
# 重复补报被拦
code, body = call("POST", "/relations", {"values": {
    "所属探方": "TREN-0100", "所属壁面": "北壁",
    "上层位号": "第2层", "下层位号": "第3层",
    "关系类型": "叠压", "来源": "重复"}}, expect_error=True)
check("重复方向关系补报被拦", code == 400)

# J. 必选条件校验
code, _ = call("POST", "/filter", {"trench": "", "wall": "东壁"}, expect_error=True)
check("缺探方筛选被拦", code == 400)

print("\n==== 汇总 ====")
fails = [x for x in results if x[0] == "FAIL"]
print(f"共 {len(results)} 项，失败 {len(fails)} 项")
sys.exit(1 if fails else 0)
