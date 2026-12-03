<div align="center"> 
<h1>home-energy-consumption</h1>
<p>
  <a href="./README.md">简体中文</a>
  ·
  <a href="./README_EN.md">English</a>
</p>
<p>
  <img src="https://img.shields.io/github/stars/Buterr04/home-energy-consumption.svg?style=social">
  <img src="https://img.shields.io/github/issues/Buterr04/home-energy-consumption.svg">
  <img src="https://img.shields.io/github/license/Buterr04/home-energy-consumption.svg">
  <img src="https://img.shields.io/badge/Language-Python-blue?logo=python&logoColor=white">
  <img src="https://img.shields.io/badge/Framework-FastAPI-green?logo=fastapi&logoColor=white">
  <img src="https://img.shields.io/badge/Frontend-Vue%203%20%2B%20Vite-42b883?logo=vuedotjs&logoColor=white">
  <img src="https://img.shields.io/badge/Database-SQLite-lightgrey?logo=sqlite&logoColor=white">
  <img src="https://img.shields.io/badge/Animation%20Library-Vue%20Bits-blueviolet?logo=vuedotjs&logoColor=white">
  
  </p>
  <img src=https://socialify.git.ci/Buterr04/home-energy-consumption/image?custom_language=Python&issues=1&language=1&name=1&owner=1&stargazers=1&theme=Light />
</div>

## Quick Start

当前仓库已完成 FastAPI 服务、SQLite 建表、CSV 导入、账号与角色权限、离线模型推理、核心 P0/P1 接口和自包含测试。

接口字段、权限、错误码和响应结构以 `docs/API.md` v0.1 为唯一契约；代码和测试严格按文档实现。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python -m app.scripts.bootstrap --reset
uvicorn app.main:app --reload
```

启动后访问：

- API 文档：<http://127.0.0.1:8000/docs>
- ReDoc：<http://127.0.0.1:8000/redoc>

原型不注册为后端路由，直接打开 `prototype/index.html` 查看。

iPadOS 半透明侧栏风格的静态单文件视觉稿在 `prototype/ipados-vue.html`，仅作为视觉参考，不参与正式前端构建。

## Frontend

正式前端位于 `frontend/`，使用 Vue 3、TypeScript、Vite、Vue Router 和 ECharts。界面为全屏 iPadOS 半透明侧栏布局，包含能源总览、用电分析、智能预测、报告中心和管理员控制台；趋势、24 小时曲线、电器构成、迷你趋势和环形占比统一由 ECharts 按需渲染。

界面卡片统一接入 Vue Bits 官方 Spotlight Card（`frontend/src/components/SpotlightCard.vue`）：光斑跟随指针、靠近卡片边缘时显示描边高光，并支持邻近感应、按压闪光和 `prefers-reduced-motion`。覆盖登录页展示卡与登录表单、总览指标/趋势/评分/电器占比/对比/洞察、分析页拆解与质量卡、预测页表单/结果/曲线、报表页卡片，以及管理员统计与管理卡片。组件支持通过 `as` 指定根标签，因此登录表单仍保留原生 `<form>` 提交语义。

界面支持中文 / English 即时切换：登录页右上角和登录后的顶部工具栏均提供语言按钮，选择会保存在浏览器 `localStorage` 中，日期、人数、电器名称、图表提示和状态消息会同步切换。

```bash
cd frontend
npm install
npm run dev
```

开发地址为 <http://127.0.0.1:5173/>。Vite 默认将 `/api` 代理到 `http://127.0.0.1:8000`。页面启动时自动恢复当前标签页中的 JWT 会话；没有有效会话时显示左侧品牌、右侧登录表单的全屏登录页。登录表单需要先选择数据源，再输入该数据源内的账号。所有家庭、序列、预测、报告和管理员操作都直接调用 FastAPI，前端不包含演示数据或离线回退数据。

登录页的高级选项可修改 API Base URL；需要指向独立部署的 API 时，复制 `frontend/.env.example` 并设置 `VITE_API_BASE_URL`。

权限行为：

- `user`：只加载自己拥有的家庭，最多同时选择 5 户进行对比。
- `admin`：通过分页加载全部家庭，并显示「管理控制台」入口，可创建/停用用户、切换角色、转移家庭归属、校验或导入 CSV，查看导入历史，以及创建和查看数据源。
- 普通用户直接访问 `#/admin` 会被重定向回能源总览。

```bash
npm run typecheck
npm run build
```

`frontend/dist/` 是可直接部署的静态产物。`prototype/ipados-vue.html` 作为已确认的视觉参考保留，不参与正式构建。

## Deployment

生产环境推荐同源部署：Nginx 托管 `frontend/dist/`，并把 `/api/` 反向代理到本机 Uvicorn。SQLite 数据库、导入数据源和天气缓存都应放在服务器持久磁盘上；当前后端只支持 SQLite，建议运行单个 Uvicorn 进程，避免多进程并发写入造成锁竞争。

前置要求：Python 3.11+、Node.js 20 LTS、Nginx。

注意：`models/*.joblib` 被 `.gitignore` 忽略。部署时必须单独把以下模型文件上传到服务器：

```text
models/refit-v1/stage1_history_ridge.joblib
models/refit-v1/stage2_shared_lr_gapaware.joblib
```

### 1. 后端环境

```bash
cd /srv/watthome
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

编辑 `.env`，至少确认以下配置：

```dotenv
DATABASE_URL=sqlite:////srv/watthome/app.db
JWT_SECRET=replace-this-secret-with-at-least-32-bytes
ACCESS_TOKEN_EXPIRE_MINUTES=60
PREDICTION_MODEL_DIR=/srv/watthome/models/refit-v1
WEATHER_CACHE_PATH=/srv/watthome/cache/weather_loughborough.json
DATA_SOURCES_DIR=/srv/watthome/data_sources
CORS_ORIGINS=["https://energy.example.com"]
```

`app.db` 所在目录、`data_sources/` 和 `cache/` 必须对运行后端服务的系统用户可写。首次部署或需要重建数据时执行：

```bash
python -m app.scripts.bootstrap --reset \
  --csv /srv/watthome/data/household_electricity_consumption.csv
```

已有生产数据库不要使用 `--reset`；只需确认 `models/refit-v1/` 中两个 `.joblib` 文件存在，并直接启动服务。

### 2. 后端服务

可使用 systemd 管理 Uvicorn：

```ini
[Unit]
Description=WattHome API
After=network.target

[Service]
User=watthome
Group=watthome
WorkingDirectory=/srv/watthome
ExecStart=/srv/watthome/.venv/bin/uvicorn main:app \
  --host 127.0.0.1 --port 8000 --workers 1 --proxy-headers
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

保存为 `/etc/systemd/system/watthome.service` 后执行：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now watthome
sudo systemctl status watthome
```

### 3. 前端构建

```bash
cd /srv/watthome/frontend
npm ci
VITE_API_BASE_URL=/api/v1 npm run build
sudo mkdir -p /var/www/watthome
sudo cp -r dist/. /var/www/watthome/
```

`VITE_API_BASE_URL` 在构建时写入前端产物。前后端同域时保持 `/api/v1`；前后端分域部署时改为后端的完整地址，例如 `https://api.example.com/api/v1`。

### 4. Nginx

```nginx
server {
    listen 80;
    server_name energy.example.com;

    root /var/www/watthome;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

检查并重载 Nginx：

```bash
sudo nginx -t
sudo systemctl reload nginx
```

为域名配置 HTTPS 后，将 `CORS_ORIGINS` 同步为实际访问地址并重启后端。若前后端分域部署，除了设置 `VITE_API_BASE_URL`，还必须把前端域名加入 `CORS_ORIGINS`。

### 5. 持久化与备份

需要备份或迁移的运行时数据：

- `app.db` 及可能存在的 `app.db-wal`、`app.db-shm`
- `data_sources/`（包含导入的数据源和 `sources.json`）
- `cache/`（天气缓存）
- `.env` 和 `models/refit-v1/*.joblib`

备份 SQLite 时建议先停止服务，或使用 `sqlite3 app.db ".backup 'backup.db'"`，避免只复制主文件而遗漏 WAL 中的未合并数据。前端 `dist/` 是构建产物，可在每次发布时重新生成。

如果数据集不在仓库默认搜索路径，显式传入：

```bash
python -m app.scripts.bootstrap --reset --csv /path/to/household_electricity_consumption.csv
```

`bootstrap` 会依次完成：

1. 只执行 `db/01_business.sql` 建库。
2. 导入 CSV，处理 Latin-1 编码、去重、质量标记和家庭画像。
3. 创建管理员与普通用户，并按平均温度分桶分配种子家庭。
4. 校验 `models/refit-v1/` 下的两阶段模型产物；运行时不训练模型。

`db/02_log.sql` 作为预留文件保留，但初始化、ORM 和运行逻辑均不使用。

## Built-in Accounts

| 用户名 | 密码 | 角色 | 家庭 |
|---|---|---|---|
| `admin` | `admin123` | `admin` | 全部 500 户 |
| `demo1` | `demo123` | `user` | 5 户 |
| `demo2` | `demo123` | `user` | 5 户 |

## Data Sources

系统支持多套互相隔离的数据源，每个数据源就是一个独立的 SQLite 文件。

- `default` 数据源指向项目根目录的 `app.db`，由 `bootstrap` 创建，包含上表全部三个账号。
- 每次通过管理员控制台或 CLI 导入 CSV，都会在 `data_sources/` 下新建一个 SQLite 文件，写入同一套业务表结构，并且**只初始化 `admin` / `admin123` 一个账号**。
- 管理员可在控制台删除已导入的数据源（默认数据源与当前会话正在使用的数据源除外），删除会释放连接并移除对应的 `.db` 文件。
- 数据源清单保存在 `data_sources/sources.json`；`data_sources/` 已被 `.gitignore` 忽略。
- 登录时必须选择数据源，JWT 会携带数据源 ID（`ds` 声明）。此后所有接口都只读写该数据源，一个数据源的令牌无法读取另一个数据源的数据。
- 删除某个数据源的 `.db` 文件后，该数据源的令牌会返回 `401 DATASOURCE_UNAVAILABLE`，登录下拉框中会标记为「文件缺失」。

界面上的入口：

- 登录页「数据源」下拉框（无需登录即可读取 `GET /api/v1/datasources`）。
- 管理控制台的「数据源」卡片列出全部数据源及家庭/读数规模，「新建数据源」卡片上传 CSV 后直接生成新库。
- 侧栏底部与账户弹层显示当前会话所用的数据源。

## Scripts

```bash
python -m app.scripts.init_db --reset
python -m app.scripts.import_csv --path /path/to/data.csv
python -m app.scripts.import_csv --path /path/to/data.csv --new-source "Campus 2026"
python -m app.scripts.seed_demo
```

`--new-source` 会按 6.19 节的规则新建数据源；不带该参数时仍把数据导入 `default` 数据源。

服务启动时仅加载 `models/refit-v1/` 下的两阶段模型并执行推理，不提供训练或重训接口。

## Prediction

预测模型来自 `model_training/`（REFIT 20 户、2013–2015、346 个户月）：

- 阶段①：历史 Ridge(L2) 与「最近观测」按 gap-aware 权重混合，给出月度日均电量 `E`；
- 阶段②：共权重线性回归混合最近 24h 形状、该户历史平均形状与月气候态，给出形状 `S`；
- 服务端输出 `E`、`E×S` 的 24 小时曲线与月总电量。

`POST /api/v1/ai/predict` 只需 `household_id`：从该家庭**最后一条用电记录**之后连续预测 3 个月的日均与月总用电，并返回**下一个月**的 24 小时平均功率曲线（`months[0]`）。24 小时曲线依赖小时级读数：数据源只有日粒度时不下发曲线。各月温度取 Loughborough 月平均温度，由 Open-Meteo 接口获取；目标月尚未归档时使用最近 5 年同月气候态，网络不可用时回退到随仓库提供的参考数据或内置气候均值。温度结果缓存在 `cache/weather_loughborough.json`，`WEATHER_MODE=offline` 可完全离线。

推理实现与 `model_training/scripts/08_predict_final.py` 一致，已用 5 组输入（含跳月、短历史、无历史）逐值比对。模型训练与验证细节见 [model_training/README.md](../model_training/README.md)。

## Tests

测试使用独立临时 SQLite 数据库与临时模型文件，不会污染本地 `app.db`。

```bash
pytest
ruff check app tests main.py
```

## Structure

```text
app/
  routers/        # auth / datasources / households / consumption / ai / reports / admin
  services/       # 聚合、导入、预测模型、温度、种子数据、数据源注册表
  scripts/        # 建库、导入、一键初始化
  models.py       # SQLAlchemy ORM
  main.py         # FastAPI 应用入口
db/               # 业务表 SQL（02 预留但不使用）
data_sources/     # 导入生成的多套 SQLite 数据源（已忽略）
docs/             # API 文档与 ER 图
models/           # refit-v1 两阶段模型产物（level + 24h shape）
prototype/        # 静态界面原型
frontend/         # Vue 3 + TypeScript 正式前端
tests/            # 自包含 API 测试
```

## Data Quality

导入时按 `household_id + appliance_id + reading_date + reading_time` 去重。温度与季节明显不符的记录会标记为 `seasonal_temp_outlier`，但仍保留在业务表。家庭成员数、平均温度、日均用电等画像在导入后刷新到 `household_profiles`。

## Documentation

- [可交互数据库 ER 图](docs/ER.html)
- [API 接口文档](docs/API.md)
- [界面原型](prototype/index.html)
- [iPadOS 风格视觉参考](prototype/ipados-vue.html)

## Database

- [业务表与视图](db/01_business.sql)
- [预留审计表（当前不执行、不使用）](db/02_log.sql)

初始化数据库只执行：

```bash
sqlite3 app.db < db/01_business.sql
```

`db/02_log.sql` 先保留在仓库中，但不要执行，也不要让应用依赖其中的表。
CSV 导入同时支持管理员上传 API 和 CLI/bootstrap；导入批次记录写入业务库的 `import_batches` 表。

直接用浏览器打开 `docs/ER.html` 即可查看 ER 图；页面支持拖拽实体、缩放画布、搜索表/字段、点击查看约束与关系，以及导出 SVG。

模型采用离线预训练方案：FastAPI 服务启动时加载 `models/refit-v1/stage1_history_ridge.joblib` 与 `stage2_shared_lr_gapaware.joblib`，只执行推理。

阶段①用温度、人口、月份以及 `lag1` / `lag12` / `hist_mean` / `has_lag1` 预测月度日均电量，并按目标月与最近观测月的间隔（gap）对「最近观测」降权：`w = max(0, 0.5 − 0.15·(gap−1))`。
阶段②用共权重线性回归给出 24 小时形状，跳月超过 2 个月时向 `0.7H + 0.3C` 收缩；**若该数据源没有小时级历史，则不输出 24 小时曲线**（`shape_basis: "unavailable"`），只给月度日均与月总电量。

历史总用电优先使用 `Aggregate`，缺失时才回退到分项汇总，避免重复计算；`/appliances` 与 `/consumption/breakdown` 不把 `Aggregate` 当作电器。
