# 海洋环境监测数据分析系统

海洋学家、监测工程师和数据分析师共同管理海洋监测站点，记录水质与生物多样性数据，分析生态环境变化趋势后按监测周期编制评估报告。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台（含分页）
│   ├── src/components/PollutionEvidencePanel.vue  污染源跨页勾选与候选批次
│   ├── src/components/ReportEvidencePanel.vue     报告采纳与冻结证据查看
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/evidence.py  排查证据工作流（候选批次/迟到更正/采纳）
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/report_candidate.py  报告候选批次（独立存储）
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 排查证据工作流（污染源排查 → 评价报告）

报告员在「污染源排查」页按 **所属海域** 筛选证据，勾选项以排查记录 id 跨页保留，
通过「报告候选批次」交给「评价报告」确认：

- **严格海域归属**：`所属海域` 按报告的「评价海域」严格相等过滤，黄海、东海各有
  一条同名「长江入海口」也不会混淆；跨海域绑定整单拒绝（HTTP 400）。
- **跨页勾选去重**：候选批次按记录 id 收证据，重复提交、翻回上一页再次勾选，
  同一条记录只计入一次，每份证据带唯一编号（如 `PS-0006`）与可查归属。
- **迟到更正与版本**：调查员对已提交记录补交更正时，旧值进入「证据变更」历史，
  「证据版本」自增、记录回到「待核对」；候选批次实时把受影响项标为
  「已变更待核 / 需重新核对」，未受影响的勾选保持「已受理」，重新核对后恢复可采用。
- **草稿内剔除待核**：报告采纳批次时只收下「已受理」证据，待核/已变更项在草稿内
  剔除，已受理选项可直接完成「提交报告 → 审定 → 发布」。
- **发布即冻结**：报告发布后保留发布时的排查地址、疑似来源快照，之后排查区域
  调整不影响旧证据，且不能再采纳新批次。

证据工作流接口前缀为 `/api/evidence-workflow/*`，候选批次独立存储，不计入 18 个
通用业务模块。

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

后端测试：`.venv/bin/python -m pytest tests/`（需安装 pytest 与 httpx）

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
| 站点登记 | `station_register` | 监测站点 | 站点编号、站点名称、所属海域 |
| 水质监测 | `water_quality` | 水质数据 | 监测站点、水温读数、盐度读数 |
| 浮游生物调查 | `plankton_survey` | 浮游生物记录 | 调查站点、网具型号、采样深度 |
| 底栖生物调查 | `benthos_survey` | 底栖生物记录 | 调查站点、底质类型、采样工具 |
| 沉积物分析 | `sediment_analysis` | 沉积物样品 | 采样站点、采样深度、粒度组成 |
| 营养盐监测 | `nutrient_monitor` | 营养盐数据 | 监测站点、硝酸盐浓度、磷酸盐浓度 |
| 赤潮预警 | `red_tide_alert` | 赤潮记录 | 发生海域、优势藻种、藻密度 |
| 海气观测 | `meteorological_obs` | 气象数据 | 观测站点、风速读数、风向数据 |
| 海流测量 | `current_measure` | 海流数据 | 测量站点、流速数据、流向数据 |
| 生物多样性评估 | `biodiversity_index` | 评估记录 | 评估区域、Shannon指数、Simpson指数 |
| 污染源排查 | `pollution_source` | 排查记录 | 排查区域、污染类型、疑似来源 |
| 栖息地制图 | `habitat_map` | 栖息地图层 | 图层名称、覆盖海域、底质类型 |
| 设备部署 | `equipment_deploy` | 设备记录 | 设备编号、设备类型、部署站点 |
| 数据校准 | `data_calibration` | 校准记录 | 仪器编号、校准项目、标准值 |
| 调查航次 | `research_voyage` | 航次档案 | 航次编号、调查海域、起止日期 |
| 模型模拟 | `model_simulation` | 模拟记录 | 模拟主题、模型类型、输入参数 |
| 评价报告 | `assessment_report` | 报告档案 | 报告标题、监测周期、评价海域 |
| 协作单位 | `cooperation_unit` | 协作档案 | 单位名称、协作内容、协作周期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`，用于承载各模块业务逻辑。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
