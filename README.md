# 需求预测与库存控制系统

企业级需求预测、库存健康分析、补货与采购计划 Web 系统。系统面向管理层和库存业务人员，支持从真实 Excel 数据进入数据库，到看板分析、库存维护、审计、补货补单和导出的完整业务闭环。

当前版本：`V1.0`

线上地址：[https://inventoryjddj.com](https://inventoryjddj.com)

## 核心能力

- 总览看板：全仓库存周转天数、渗透率、现货率、库存货值、呆滞库存货值和呆滞占比。
- 数据上传：产品、月度 GMV、库存快照、在途库存、每日出库、年度 GMV 目标和定义表。
- 数据治理：追加式导入、批次号、字段与格式校验、重复检测、错误文件、批次回滚和删除。
- 数据分析：SKU 数据汇总、出库分析、可售天数分析、库存周转分析和经营预警。
- 采购决策：参数化需求预测、补货建议、补单建议、MOQ/包装单位取整和提前期风险提示。
- 数据维护：库存记录修改、删除和完整审计日志。
- 导出中心：后台生成 Excel 导出任务，避免大数据量阻塞页面。
- 参数配置：指标公式、状态区间、KPI 目标和补货参数均由配置与数据库管理。

## 技术架构

| 层级 | 技术 |
| --- | --- |
| 前端 | React 19、TypeScript、Ant Design、TanStack Query |
| 图表 | ECharts |
| 后端 | FastAPI、SQLAlchemy、Pydantic |
| 数据处理 | Python、OpenPyXL |
| 数据库 | PostgreSQL 16 |
| 数据迁移 | Alembic |
| 部署 | Docker Compose、Nginx、Cloudflare Tunnel |
| 测试 | Pytest、TypeScript、ESLint |

## 业务口径

- 日均出库 15D/30D 使用固定自然日分母，窗口不包含筛选截止日当天，无出库日期按 0 计算。
- 销量波动系数使用总体标准差。
- 预测日均出库：`日均15D × 60% + 日均30D × 40%`，权重可配置。
- 可售天数：`(在仓库存 + 确认在途库存) / 日均出库15D`，销量为 0 时返回明确状态，不生成无限值。
- 全仓渗透率：`1 - 代发仓出库总量 / 全仓出库总量`。
- 库存周转天数：`平均库存 × 计算周期天数 / 计算期出库量`。
- 补货取整优先级：采购包装单位 → 品类最小补货量 → SKU MOQ。
- 补单需求先乘季节系数，再扣减在仓、在途和未交订单。
- 直发策略 SKU 不参与库存周转、呆滞、渗透率、缺货率和现货率等 KPI。
- 退市 SKU 禁止补货，补单按规则提示。

规则基线保存在 [`config/rules-v1.json`](config/rules-v1.json)，启动时写入数据库规则表。补货权重、阈值和目标值不会写死在页面组件中。

## 项目结构

```text
frontend/       React + TypeScript 前端
backend/        FastAPI 后端服务
database/       PostgreSQL 初始化与运维说明
migrations/     Alembic 数据库迁移
tests/          业务公式与服务测试
config/         版本化规则和部署配置示例
scripts/        模板、测试数据和烟雾测试脚本
templates/      Excel 上传模板与定义表
sample_data/    生成的验收示例数据
design/         页面视觉设计稿
```

## 本地启动

### 1. 准备环境

需要安装：

- Docker Desktop
- Docker Compose v2

复制环境变量示例：

```powershell
Copy-Item .env.example .env
```

修改 `.env` 中的以下值：

- `POSTGRES_PASSWORD`
- `DATABASE_URL` 中的数据库密码
- `JWT_SECRET`
- `ADMIN_PASSWORD`

不要提交 `.env`。项目已通过 `.gitignore` 排除真实环境变量与部署凭据。

### 2. 启动本地服务

```powershell
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build database backend frontend
```

启动后访问：

- Web 系统：[http://127.0.0.1:8080](http://127.0.0.1:8080)
- API 文档：[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- 健康检查：[http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health)

首次启动会执行数据库迁移、导入 V1.0 规则，并根据 `.env` 创建管理员账号。

停止服务：

```powershell
docker compose -f docker-compose.yml -f docker-compose.local.yml down
```

如需同时删除本地 PostgreSQL 数据卷，请明确使用 `down -v`；该操作不可恢复。

## Excel 数据上传

建议按以下顺序上传：

1. 产品基础信息
2. 库存快照
3. 每日出库流水
4. 在途库存
5. 月度 GMV
6. 年度 GMV 目标
7. 定义表

模板位于 `templates/`。上传采用追加模式，每次生成独立批次号；业务标准层写入失败时会保留错误原因供下载和修正。

重新生成模板和验收数据：

```powershell
docker compose run --rm backend python scripts/generate_templates.py --output /app/templates
docker compose run --rm backend python scripts/generate_sample_data.py --output /app/sample_data
```

## 测试与质量检查

后端测试：

```powershell
docker compose run --rm backend python -m pytest -q
```

前端类型检查和生产构建：

```powershell
docker compose build frontend
```

前端 ESLint：

```powershell
docker build --target build -t inventory-frontend-check frontend
docker run --rm inventory-frontend-check npm run lint
```

真实 Excel 全链路烟雾测试：

```powershell
$env:ADMIN_PASSWORD = '<本地管理员密码>'
docker compose run --rm -e ADMIN_PASSWORD backend python scripts/smoke_test.py
```

## Cloudflare Tunnel 部署

1. 在 Cloudflare 创建 Tunnel 并获得凭据文件。
2. 复制 `config/cloudflared/config.example.yml` 为 `config/cloudflared/config.yml`。
3. 填写 Tunnel ID、域名和服务地址。
4. 将凭据保存为 `config/cloudflared/credentials.json`。
5. 执行：

   ```powershell
   docker compose up -d --build
   ```

真实 Tunnel 配置、凭据文件和 `.env` 已被 Git 忽略。

## 安全与生产建议

- 首次部署前更换数据库密码、JWT 密钥和管理员密码。
- 正式环境建议接入企业 SSO、细分用户角色并限制管理接口权限。
- 上传文件应配置大小限制、恶意文件检测和对象存储。
- PostgreSQL 应启用定期备份、恢复演练和监控告警。
- 大规模生产环境建议将上传、导出任务迁移至独立任务队列。
- 不要将真实业务 Excel、导出文件、数据库备份或 Cloudflare 凭据提交到仓库。

## 许可证

当前仓库未声明开源许可证。未经仓库所有者许可，不得复制、分发或用于外部商业项目。
