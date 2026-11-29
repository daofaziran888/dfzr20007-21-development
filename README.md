# 水域生态治理调度平台

环保专员、检测员和治理队长共同管理水体监测、排污溯源与生态修复，确保每一段水域从监测预警到治理验收全程闭环。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/views/WetlandDetailView.vue  湿地档案详情/分区表导入/变动回执
│   ├── src/views/WorkPermitView.vue     生态修复开工核验台（分区联动）
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/wetland_mgmt.py  湿地分区导入与开工核验专用接口
│   ├── app/wetland_domain.py  分区版本/回执/开工核验领域规则
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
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
| 水体登记 | `water_body` | 水域名录 | 水域名称、水域类型、所属流域 |
| 采样布点 | `sample_point` | 采样点位 | 点位坐标、采样深度、监测指标 |
| 水质检测 | `water_quality` | 检测记录 | 采样日期、pH值、溶解氧 |
| 预警规则 | `alert_rule` | 规则配置 | 指标名称、预警阈值、触发等级 |
| 预警事件 | `alert_event` | 预警通知 | 超标指标、实测数值、所属水域 |
| 排污溯源 | `pollution_src` | 污染源 | 污染源名称、排放口位置、主要污染物 |
| 排放记录 | `discharge_rec` | 排放档案 | 排放时段、排放总量、浓度均值 |
| 督办整改 | `rectify_order` | 督办单 | 污染问题、责任单位、整改期限 |
| 整改进展 | `rectify_prog` | 进展记录 | 对应督办、进展描述、附件材料 |
| 生态修复 | `eco_restore` | 修复项目 | 修复水域、修复方案、植被恢复 |
| 修复验收 | `restore_check` | 验收报告 | 验收日期、水质复测、植被覆盖率 |
| 巡河记录 | `river_patrol` | 巡河日志 | 巡河日期、巡查河段、发现问题 |
| 监测站点 | `monitor_stn` | 站点设备 | 站点名称、设备型号、安装日期 |
| 藻华防控 | `algae_ctrl` | 防控记录 | 爆发水域、藻类密度、打捞数量 |
| 底泥治理 | `sediment` | 清淤工程 | 清淤河段、淤泥厚度、清淤方量 |
| 湿地保护 | `wetland` | 湿地档案 | 湿地名称、湿地面积、保护等级 |
| 执法案件 | `justice_case` | 案件卷宗 | 案由描述、当事人、处罚依据 |
| 公众举报 | `public_report` | 举报记录 | 举报内容、举报人联系、受理日期 |

## 湿地分区导入与开工核验

湿地保护在手工登记档案之外，新增“导入分区表”入口，并与生态修复的在途开工申请联动。
该能力独立于 18 个通用资源模块，使用三张专项领域表：

| 领域表 | 用途 |
| --- | --- |
| `wetland_zone` | 按版本留存的湿地分区（区片名称、面积、保护等级、湿地编号、是否有效） |
| `wetland_zone_receipt` | 每次导入新版生成的分区变动回执，逐区片记录新增/调整/失效及受影响申请 |
| `eco_work_permit` | 生态修复开工申请与核验（在途、需补件、核验通过、已办结） |

业务规则（均在 `app/wetland_domain.py` 内实现，路由层不做业务判断）：

- **导入校验**：分区名称、面积、保护等级、湿地编号必须与本次申报对应；
  未知区片不允许静默并入已有区，校验失败整批拒绝，不写任何数据。
- **版本留存**：导入新版只切换有效版本，旧版区片标记失效但保留可查，湿地档案生效版本同步更新。
- **变动回执**：逐区片比对新旧版本，输出新增/调整/失效/不变明细，并扫描在途开工申请，
  命中变动区片的申请标记“需补件”并关联回执；管理方据此知道哪些工程受影响。
- **单版本核验**：一次开工核验只能用同一版本、同一块地的面积与保护等级，
  禁止同一块地新旧面积/保护等级混用；区片本身未变、仅版本号升级不影响开工资格。
- **历史工程**：旧分区下已办结的工程保留原保护区与实际许可面积，按原分区查证，不套用新版。
- **原工程补件**：受影响的在途申请可从原工程继续补件，按当前有效分区更新申报口径后再核验，无需另起工程。

专用接口前缀 `/api/wetland-mgmt`（先于通用资源路由注册，避免动态路径冲突）：

| 方法与路径 | 说明 |
| --- | --- |
| `GET /wetlands/{id}/detail` | 湿地档案详情：有效区片、版本历史、回执、在途申请 |
| `POST /zones/import` | 导入新版分区表，返回变动回执与受影响申请（校验失败返回 422） |
| `GET /zones` | 查询有效区片，带 `版本` 参数可回查历史版本 |
| `GET /receipts` | 分区变动回执列表 |
| `GET /permits` / `POST /permits` | 开工申请列表 / 提交在途请求 |
| `POST /permits/{id}/verify` | 开工核验（单版本同时核对面积与等级） |
| `POST /permits/{id}/supplement` | 受影响申请从原工程补件 |

前端入口：湿地保护工作台每行的“档案详情/分区导入”进入湿地详情页；
侧边栏“开工核验台（分区联动）”处理在途请求、核验与补件。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`；纯前端保留
  `frontend/src/domain/<模块>.ts`，用于承载各模块的业务规则。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
