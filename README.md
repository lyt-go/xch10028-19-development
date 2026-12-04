# 考古发掘资料管理系统

考古学家、发掘技师和文物修复师共同管理考古发掘探方，记录出土遗物遗存，鉴定修复后按发掘规程编制报告归档。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/views/StratumPositioning.vue 层位关系定位与壁面复核面板
│   ├── src/api/stratum-positioning.ts   层位关系定位接口封装
│   ├── src/data/modules.ts              18个业务模块配置
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/stratum_positioning.py 层位关系定位专用路由
│   ├── app/services/stratum_positioning.py 层位关系/定位单/壁面复核领域逻辑
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   ├── app/store.py          内存数据仓库与示例数据
│   └── tests/                层位关系定位领域与 HTTP 自测
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 遗址登记 | `site_register` | 遗址档案 | 遗址编号、遗址名称、所属年代 |
| 探方布设 | `trench_layout` | 探方档案 | 探方编号、所属遗址、边长尺寸 |
| 地层记录 | `stratum_record` | 地层档案 | 所属探方、层位编号、土层描述 |
| 遗物登记 | `artifact_register` | 遗物档案 | 遗物编号、出土地点、出土层位 |
| 遗迹记录 | `feature_record` | 遗迹档案 | 遗迹编号、所属探方、遗迹类型 |
| 摄影记录 | `photography_log` | 照片档案 | 拍摄对象、拍摄类型、拍摄角度 |
| 绘图档案 | `drawing_archive` | 绘图记录 | 绘图编号、绘图对象、绘图类型 |
| 土样采集 | `soil_sample_tag` | 土样档案 | 样品编号、取样探方、取样层位 |
| 测年鉴定 | `dating_test` | 测年记录 | 送检样品、测年方法、测年结果 |
| 文物修复 | `restoration_record` | 修复档案 | 修复对象、病害类型、修复方法 |
| 保存环境 | `conservation_env` | 环境记录 | 保存空间、温度读数、湿度读数 |
| 陶器类型学 | `ceramic_typology` | 类型记录 | 器物编号、器型类型、纹饰描述 |
| 发掘日志 | `daily_journal` | 日志档案 | 发掘日期、所属探方、工作内容 |
| 测绘记录 | `survey_mapping` | 测绘数据 | 测绘对象、测绘方法、控制点数量 |
| 田野报告 | `field_report` | 报告档案 | 报告编号、所属遗址、报告章节 |
| 学术论文 | `academic_paper` | 论文档案 | 论文标题、研究遗址、作者团队 |
| 合作团队 | `cooperation_team` | 团队档案 | 团队名称、所属机构、参与人员 |
| 公众传播 | `public_outreach` | 传播资料 | 资料名称、传播主题、目标受众 |

## 层位关系定位与壁面复核

遗迹「打破关系」原本只有一段填写说明，无法定位相关地层。系统新增结构化层位关系域，
把地层先后关系建成有向边，并围绕一次壁面复核提供完整流程（前端在「遗迹记录」页或
`/stratum-positioning` 打开）：

| 数据表 / 服务对象 | key | 说明 |
| --- | --- | --- |
| 层位关系边 | `stratum_relation` | 同「探方+壁面」下两层之间的有向先后关系，支持现场补报（如反向边） |
| 层位关系定位单 | `positioning_sheet` | 把筛选查到的先后关系整理成定位单，记录确认/争议/回环边与排除的邻方层 |
| 壁面复核申请 | `wall_review` | 据定位单关联本次有效壁面，逐层办理复核 |
| 检索快照 | `relation_search` | 保留每次使用的搜索条件与引用编号（REF-xxxx） |

关键规则：

- 同层号先区分探方和壁面；邻方同层号（如邻方第3层）不参与本张定位单。
- 补报的反向边与原边闭成一圈即回环；回环上两条相反关系都不能作为已确认先后顺序，
  只能作为争议证据并列打开。
- 收到冲突时，可查同一次壁面申请里哪些层还能正式复核、把某层说明退回原记录员核对，
  并能打开两条相反证据。
- 有独立壁面照片和直接实测层序的层，可在限定实测范围内先行接受复核，也可等争议组
  全部办完；已记录的关联与原图始终可查。
- 补报关系边后可查看变更影响的层、定位单与壁面申请。

专用接口前缀：`/api/stratum-positioning`（筛选、定位单、补报边、壁面复核、相反证据等）。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 测试

```bash
make test-backend          # 后端层位关系定位领域全流程（独立临时库，37 项断言）
make typecheck-frontend    # 前端 vue-tsc 类型检查
make build-frontend        # 前端生产构建

# HTTP 集成（需先在 127.0.0.1:80xx 启动后端，并设置 POSITIONING_BASE）
POSITIONING_BASE=http://127.0.0.1:8000 \
  backend/.venv/bin/python backend/tests/test_stratum_positioning_http.py
```
