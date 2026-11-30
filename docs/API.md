# 家庭用电量分析 API 接口文档

> 版本：v0.1  
> 日期：2026-11-24  
> 状态：草稿  
> 技术栈：FastAPI + SQLite + SQLAlchemy/SQLModel + scikit-learn
> Base URL：`/api/v1`  
> 在线文档：FastAPI 启动后访问 `/docs` 和 `/redoc`

---

## 1. 概述

本接口文档对应 Technical Project - Household Electricity Consumption Analysis。

系统提供两类账户：

- `user`：可拥有一个或多个家庭；每个家庭只能有一个所有者，用户只能访问自己的家庭。
- `admin`：可访问全部家庭数据，并管理用户、家庭归属、数据导入和质量摘要。

系统支持多个互相隔离的 **数据源**（data source）。每个数据源是一个独立的 SQLite 文件：`default` 数据源为项目根目录的 `app.db`，每次 CSV 导入都会在 `data_sources/` 下新建一个数据库，且新数据库只内置 `admin` / `admin123` 一个账号。登录时必须选择数据源，JWT 与所选数据源绑定，后续所有接口都只读写该数据源。

核心约束：

- 所有业务接口除登录、数据源列表和健康检查外，都需要 JWT。
- 普通用户只能查询、对比自己有权访问的家庭；预测也必须指定有权限访问的家庭。
- 对比接口最多允许 5 个家庭。
- 不向普通用户暴露原始读数接口，只提供聚合结果。
- 所有日期使用 `YYYY-MM-DD`，聚合周期使用 `YYYY-MM-DD`、`YYYY-MM`、`YYYY`。
- 缺失周期不返回 0，直接省略；前端按缺失显示为空档。

---

## 2. 功能清单

| 编号 | 功能 | 角色 | 优先级 |
|---|---|---|---|
| F01 | 用户名密码登录，签发 JWT | 全部 | P0 |
| F02 | 获取当前用户信息 | 全部 | P0 |
| F03 | 查看可访问家庭列表与详情 | User / Admin | P0 |
| F04 | 默认展示单户每日用电 | User | P0 |
| F05 | 按日、月、年聚合查看 | User | P0 |
| F06 | 最多 5 户同时对比，不同颜色 | User | P0 |
| F07 | 按电器类型筛选，例如排除冰箱 | User | P0 |
| F08 | 全部家庭平均用电曲线叠加 | User / Admin | P0 |
| F09 | 选择家庭，从最后一条读数起预测未来 3 个月的日均/月总用电 + 下个月 24h 曲线 | User | P0 |
| F10 | 查看预训练模型版本与离线评估指标 | User / Admin | P1 |
| F11 | 导出月度/年度汇总报告（加分项） | User | P2 |
| F12 | 管理员创建/禁用用户 | Admin | P1 |
| F13 | 管理员给用户批量设置家庭归属 | Admin | P0 |
| F14 | CSV 导入、去重、质量标记 | Admin / CLI | P1 |
| F15 | 按平均温度分桶生成演示用户 | CLI | P1 |
| F16 | 电器用电占比 breakdown | User | P1 |
| F17 | 多数据源：登录时选择数据源 | 全部 | P1 |
| F18 | CSV 导入自动创建新 SQLite 数据源（仅内置 admin） | Admin / CLI | P1 |
| F19 | 管理员查看数据源列表与规模 | Admin | P1 |

优先级说明：

- `P0`：必须完成，直接影响核心需求和演示。
- `P1`：管理和完整演示需要，时间不足可简化。
- `P2`：加分项或时间允许再做。

---

## 3. 通用约定

### 3.1 认证

登录时必须指定数据源（`data_source`，缺省为 `default`），账号只在该数据源内校验。登录成功后返回 JWT：

```http
Authorization: Bearer <access_token>
```

JWT payload 至少包含：

```json
{
  "sub": "1",
  "role": "user",
  "ds": "default",
  "exp": 1760000000
}
```

`ds` 为登录时选择的数据源 ID。服务端只按该声明打开对应 SQLite 文件，请求头无法覆盖它，因此一个数据源的令牌不能读取另一个数据源的数据。若数据源文件已被删除，接口返回 `401 DATASOURCE_UNAVAILABLE`，需要重新登录。

### 3.2 日期与聚合

| 参数 | 类型 | 说明 |
|---|---|---|
| `start_date` | string | 开始日期，`YYYY-MM-DD` |
| `end_date` | string | 结束日期，`YYYY-MM-DD` |
| `granularity` | string | `day`、`month`、`year`，默认 `day` |

默认日期范围：

- `day`：最近 30 天
- `month`：最近 12 个月
- `year`：最近 5 年

开始日期晚于结束日期返回 `400 INVALID_DATE_RANGE`。

### 3.3 家庭选择

`household_ids` 使用重复查询参数，不使用逗号分隔：

```http
GET /api/v1/consumption/series?household_ids=94&household_ids=435
```

规则：

- 至少 1 个，最多 5 个。
- 超过 5 个返回 `400 TOO_MANY_HOUSEHOLDS`。
- 只要有一个家庭不属于当前用户，返回 `403 FORBIDDEN_HOUSEHOLD`。
- Admin 不受家庭归属限制。

### 3.4 电器筛选

使用重复查询参数：

```http
GET /api/v1/consumption/series?exclude_appliance_ids=1&exclude_appliance_ids=2
```

| 参数 | 说明 |
|---|---|
| `include_appliance_ids` | 只包含这些电器 |
| `exclude_appliance_ids` | 排除这些电器 |

`include_appliance_ids` 和 `exclude_appliance_ids` 不能同时出现，否则返回 `400 INVALID_APPLIANCE_FILTER`。

### 3.5 分页

| 参数 | 默认 | 限制 |
|---|---|---|
| `page` | 1 | 大于等于 1 |
| `page_size` | 20 | 1–100 |

分页响应结构：

```json
{
  "items": [],
  "total": 0,
  "page": 1,
  "page_size": 20
}
```

### 3.6 错误响应

```json
{
  "detail": {
    "code": "FORBIDDEN_HOUSEHOLD",
    "message": "One or more households are not accessible."
  }
}
```

---

## 4. 错误码

| HTTP | code | 场景 |
|---|---|---|
| 400 | `INVALID_DATE_RANGE` | 开始日期晚于结束日期 |
| 400 | `INVALID_HOUSEHOLD_ID` | 预测请求的 `household_id` 不是正整数 |
| 400 | `NO_READINGS` | 预测所选家庭没有任何用电读数 |
| 400 | `TOO_MANY_HOUSEHOLDS` | 对比超过 5 户 |
| 400 | `INVALID_APPLIANCE_FILTER` | include 和 exclude 同时出现 |
| 400 | `IMPORT_EMPTY` | CSV 没有可导入的有效行，未创建数据源 |
| 401 | `AUTH_INVALID_CREDENTIALS` | 用户名或密码错误，或账号不属于所选数据源 |
| 401 | `AUTH_TOKEN_EXPIRED` | Token 过期或无效 |
| 400 | `DATASOURCE_IN_USE` | 不能删除当前会话正在使用的数据源 |
| 400 | `DATASOURCE_DEFAULT_PROTECTED` | 不能删除默认数据源 |
| 401 | `DATASOURCE_UNAVAILABLE` | 令牌绑定的数据源文件已被删除 |
| 403 | `FORBIDDEN_HOUSEHOLD` | 访问非本人家庭 |
| 403 | `FORBIDDEN_ADMIN` | 非管理员访问管理接口 |
| 404 | `HOUSEHOLD_NOT_FOUND` | 家庭不存在 |
| 404 | `USER_NOT_FOUND` | 用户不存在 |
| 404 | `DATASOURCE_NOT_FOUND` | 登录时选择的数据源不存在 |
| 409 | `USERNAME_EXISTS` | 用户名重复 |
| 409 | `DATASOURCE_UNAVAILABLE` | 登录时所选数据源文件缺失 |
| 409 | `DATASOURCE_DELETE_FAILED` | 数据源文件仍被占用，稍后重试 |
| 422 | `VALIDATION_ERROR` | 请求参数格式错误 |
| 503 | `MODEL_NOT_READY` | 模型未加载 |
| 500 | `IMPORT_FAILED` | CSV 导入失败 |
| 500 | `DATASOURCE_CONFIG_INVALID` | `DATABASE_URL` 不是 SQLite 文件 |

---

## 5. 接口总表

| Method | Path | 权限 | 说明 |
|---|---|---|---|
| GET | `/datasources` | Public | 登录页可选数据源列表 |
| POST | `/auth/login` | Public | 登录（需选择数据源） |
| GET | `/auth/me` | User/Admin | 当前用户 |
| POST | `/auth/change-password` | User/Admin | 修改密码，P1 |
| GET | `/households` | User/Admin | 可访问家庭列表 |
| GET | `/households/{household_id}` | User/Admin | 家庭详情 |
| GET | `/appliances` | User/Admin | 电器类型列表 |
| GET | `/consumption/series` | User/Admin | 单户/多户聚合序列 |
| GET | `/consumption/average` | User/Admin | 平均曲线 |
| GET | `/consumption/breakdown` | User/Admin | 电器占比，P1 |
| GET | `/ai/model` | User/Admin | 模型信息 |
| POST | `/ai/predict` | User/Admin | 未来 3 个月预测 + 下月 24h 曲线 |
| GET | `/reports/summary` | User/Admin | 导出汇总，P2 |
| GET | `/admin/users` | Admin | 用户列表 |
| POST | `/admin/users` | Admin | 创建用户 |
| PATCH | `/admin/users/{user_id}` | Admin | 修改角色/状态 |
| POST | `/admin/users/{user_id}/households` | Admin | 批量设置家庭归属 |
| GET | `/admin/households` | Admin | 全部家庭 |
| POST | `/admin/imports` | Admin | 上传 CSV，创建新数据源，P1 |
| GET | `/admin/imports` | Admin | 当前数据源的导入历史，P1 |
| GET | `/admin/datasources` | Admin | 全部数据源及规模，P1 |
| DELETE | `/admin/datasources/{source_id}` | Admin | 删除数据源文件，P1 |

---

## 6. 接口明细

### 6.0 数据源列表

```http
GET /api/v1/datasources
```

无需认证：登录页必须先展示可选数据源。

响应 `200`：

```json
{
  "items": [
    {
      "id": "default",
      "name": "默认数据源",
      "is_default": true,
      "available": true,
      "created_at": null,
      "household_count": 500
    },
    {
      "id": "campus-2026",
      "name": "Campus 2026",
      "is_default": false,
      "available": true,
      "created_at": "2026-11-28T16:40:00+08:00",
      "household_count": 96
    }
  ]
}
```

- `default` 恒为第一项且始终返回，`available=false` 表示对应 SQLite 文件尚未创建或已被删除。
- 只有管理员接口 `GET /admin/datasources` 才返回 `reading_count`。

### 6.1 登录

```http
POST /api/v1/auth/login
Content-Type: application/json
```

请求：

```json
{
  "username": "demo1",
  "password": "demo123",
  "data_source": "default"
}
```

`data_source` 可省略，缺省为 `default`。账号只在该数据源内校验：新导入的数据源只有 `admin` / `admin123`，因此 `demo1` 在该数据源登录会返回 `401 AUTH_INVALID_CREDENTIALS`。

响应 `200`：

```json
{
  "access_token": "<jwt-token>",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": 1,
    "username": "demo1",
    "display_name": "Demo 1",
    "role": "user"
  },
  "data_source": "default",
  "data_source_name": "默认数据源"
}
```

错误：

- `401 AUTH_INVALID_CREDENTIALS`：账号密码错误，或账号不属于所选数据源。
- `404 DATASOURCE_NOT_FOUND`：所选数据源 ID 不存在。
- `409 DATASOURCE_UNAVAILABLE`：数据源已登记但 SQLite 文件缺失。

### 6.2 当前用户

```http
GET /api/v1/auth/me
Authorization: Bearer <token>
```

响应 `200`：

```json
{
  "id": 1,
  "username": "demo1",
  "display_name": "Demo 1",
  "role": "user",
  "is_active": true,
  "data_source": "default",
  "data_source_name": "默认数据源"
}
```

### 6.3 修改密码

```http
POST /api/v1/auth/change-password
Authorization: Bearer <token>
Content-Type: application/json
```

请求：

```json
{
  "current_password": "demo123",
  "new_password": "demo456"
}
```

响应 `204 No Content`。

错误：

- `400 INVALID_CURRENT_PASSWORD`
- `422 VALIDATION_ERROR`

### 6.4 家庭列表

```http
GET /api/v1/households?search=94&page=1&page_size=20
Authorization: Bearer <token>
```

查询参数：

| 参数 | 类型 | 说明 |
|---|---|---|
| `search` | string | 按家庭 ID 或显示名搜索 |
| `page` | int | 页码 |
| `page_size` | int | 每页数量 |

响应 `200`：

```json
{
  "items": [
    {
      "household_id": 94,
      "display_name": "Home 94",
      "size_median": 3,
      "avg_temp_c": 14.7,
      "avg_daily_kwh": 1.52,
      "reading_count": 201,
      "first_date": "2023-01-01",
      "last_date": "2023-12-28"
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 20
}
```

说明：

- User 只返回 `households.owner_user_id = 当前用户` 的家庭。
- Admin 返回全部家庭。
- `size_median` 是该家庭所有读数中 `household_size` 的中位数，不是单一固定值。

### 6.5 家庭详情

```http
GET /api/v1/households/94
Authorization: Bearer <token>
```

响应 `200`：

```json
{
  "household_id": 94,
  "display_name": "Home 94",
  "size_median": 3,
  "avg_temp_c": 14.7,
  "avg_daily_kwh": 1.52,
  "reading_count": 201,
  "first_date": "2023-01-01",
  "last_date": "2023-12-28",
  "appliances": [
    {"appliance_id": 1, "appliance_name": "Fridge", "reading_count": 20},
    {"appliance_id": 2, "appliance_name": "Air Conditioning", "reading_count": 21}
  ]
}
```

错误：

- `403 FORBIDDEN_HOUSEHOLD`
- `404 HOUSEHOLD_NOT_FOUND`

### 6.6 电器列表

```http
GET /api/v1/appliances
Authorization: Bearer <token>
```

响应 `200`：

```json
{
  "items": [
    {
      "appliance_id": 1,
      "name": "Fridge",
      "reading_count": 9931,
      "avg_energy_kwh": 0.30
    },
    {
      "appliance_id": 2,
      "name": "Air Conditioning",
      "reading_count": 10067,
      "avg_energy_kwh": 3.50
    }
  ]
}
```

说明：`avg_energy_kwh` 是全局统计，可用于前端筛选器的辅助展示。

### 6.7 聚合序列

单户默认日用电：

```http
GET /api/v1/consumption/series?household_ids=94&granularity=day&start_date=2023-12-01&end_date=2023-12-31
Authorization: Bearer <token>
```

最多 5 户对比：

```http
GET /api/v1/consumption/series
  ?household_ids=94
  &household_ids=435
  &household_ids=466
  &granularity=day
  &start_date=2023-01-01
  &end_date=2023-12-31
  &exclude_appliance_ids=1
Authorization: Bearer <token>
```

响应 `200`：

```json
{
  "granularity": "day",
  "start_date": "2023-01-01",
  "end_date": "2023-12-31",
  "items": [
    {
      "household_id": 94,
      "display_name": "Home 94",
      "period": "2023-01-01",
      "kwh": 12.3,
      "reading_count": 8,
      "color_index": 0
    },
    {
      "household_id": 435,
      "display_name": "Home 435",
      "period": "2023-01-01",
      "kwh": 10.8,
      "reading_count": 7,
      "color_index": 1
    }
  ],
  "meta": {
    "unit": "kWh",
    "max_households": 5,
    "excluded_appliance_ids": [1]
  }
}
```

说明：

- `period` 格式：日 `YYYY-MM-DD`，月 `YYYY-MM`，年 `YYYY`。
- `color_index` 按请求顺序分配 `0–4`，前端用固定调色板映射。
- 缺失周期不返回记录，不返回 0。
- 单户时 `color_index` 固定为 0。

错误：

- `400 TOO_MANY_HOUSEHOLDS`
- `400 INVALID_DATE_RANGE`
- `400 INVALID_APPLIANCE_FILTER`
- `403 FORBIDDEN_HOUSEHOLD`

### 6.8 平均曲线

```http
GET /api/v1/consumption/average
  ?granularity=day
  &start_date=2023-01-01
  &end_date=2023-12-31
  &scope=all
  &exclude_appliance_ids=1
Authorization: Bearer <token>
```

查询参数：

| 参数 | 类型 | 说明 |
|---|---|---|
| `granularity` | string | `day`、`month`、`year` |
| `scope` | string | `all` 或 `accessible`，默认 `all` |
| `include_appliance_ids` | int[] | 只包含这些电器 |
| `exclude_appliance_ids` | int[] | 排除这些电器 |

响应 `200`：

```json
{
  "granularity": "day",
  "scope": "all",
  "items": [
    {
      "period": "2023-01-01",
      "avg_kwh": 1.48,
      "household_count": 498,
      "expected_households": 500
    }
  ],
  "meta": {
    "unit": "kWh",
    "excluded_appliance_ids": [1]
  }
}
```

说明：

- `scope=all`：全部家庭匿名平均，只返回聚合值，不返回户 ID。
- `scope=accessible`：只统计当前用户可访问的家庭。
- `household_count`：当天有数据的家庭数。
- `expected_households`：统计范围应有的家庭总数，用于显示覆盖率。
- 平均必须先按 `household_id + period` 汇总，再对家庭求平均，不能直接对原始行求平均。

错误：

- `400 INVALID_DATE_RANGE`
- `400 INVALID_APPLIANCE_FILTER`

### 6.9 电器占比

```http
GET /api/v1/consumption/breakdown
  ?household_ids=94
  &household_ids=95
  &start_date=2023-01-01
  &end_date=2023-12-31
Authorization: Bearer <token>
```

响应 `200`：

```json
{
  "household_id": null,
  "household_ids": [94, 95],
  "start_date": "2023-01-01",
  "end_date": "2023-12-31",
  "total_kwh": 312.4,
  "items": [
    {
      "appliance_id": 1,
      "appliance_name": "Fridge",
      "kwh": 18.2,
      "share": 0.058
    },
    {
      "appliance_id": 2,
      "appliance_name": "Air Conditioning",
      "kwh": 120.1,
      "share": 0.384
    }
  ]
}
```

说明：支持重复传入 `household_ids` 聚合多个家庭（最多 5 户）；单户请求仍兼容
`household_id=94`，此时 `household_id` 为 94，`household_ids` 为 `[94]`。
`share` 保留 3 位小数；`items` 按 `kwh` 降序。

### 6.10 模型信息

```http
GET /api/v1/ai/model
Authorization: Bearer <token>
```

服务启动时加载 REFIT 两阶段模型产物（`models/refit-v1/`），本接口只返回模型元数据，不触发训练或重训。

响应 `200`：

```json
{
  "version": "refit-v1",
  "trained_at": null,
  "target": "avg_daily_kwh",
  "location": "Loughborough, UK",
  "dataset": "REFIT 20 households, 2013-2015 (346 household-months)",
  "input_fields": [
    "last_reading_date",
    "household_size",
    "monthly_temperature_c"
  ],
  "features": [
    "Outdoor Temperature (°C)",
    "Household Size",
    "Month",
    "lag1",
    "lag12",
    "hist_mean",
    "has_lag1"
  ],
  "metrics": {
    "mae": 1.508,
    "rmse": 2.132,
    "r2": 0.7189,
    "share_mae": 0.00675,
    "profile_rmse_kw": 0.1346
  },
  "training_rows": 346,
  "validation_rows": 231,
  "level_model": "Ridge(L2) + persistence blend (gap-aware)",
  "shape_model": "Shared-weight LinearRegression + gap-aware",
  "gap_start": 2,
  "gap_decay": 3.0,
  "weights": {
    "intercept": -0.0007,
    "prev": 0.4346,
    "hist_mean": 0.3907,
    "clim": 0.1914
  },
  "notes": "level = w*last_obs + (1-w)*History Ridge, w=max(0,0.5-0.15*(gap-1)); ..."
}
```

指标含义：`mae`/`rmse`/`r2` 为阶段①（日均电量）在 rolling-origin 测试集上的评估；`share_mae` 与 `profile_rmse_kw` 为阶段②（24h 形状）指标。模型说明见 `model_training/README.md`。

错误：

- `503 MODEL_NOT_READY`

### 6.11 未来三个月预测

```http
POST /api/v1/ai/predict
Authorization: Bearer <token>
Content-Type: application/json
```

请求只需指定家庭；模型从该家庭**最后一条用电记录**之后连续预测 3 个月，并给出下一个月的 24 小时曲线：

```json
{
  "household_id": 1,
  "household_size": 3
}
```

- `household_id` 必填，用于权限校验、历史取数和锚点月份。
- `household_size` 可选（`1–20`）；缺省取该家庭画像的中位人数，再退回最近一条读数的人数。

响应 `200`：

```json
{
  "household_id": 1,
  "display_name": "Home 1",
  "household_size": 3,
  "anchor_month": "2015-06",
  "last_reading_date": "2015-06-30",
  "history": [
    {
      "period": "2015-01",
      "daily_average_energy_kwh": 11.42,
      "reading_days": 29
    }
  ],
  "months": [
    {
      "period": "2015-07",
      "daily_average_energy_kwh": 6.802,
      "monthly_energy_estimate_kwh": 210.9,
      "days_assumed": 31,
      "temperature_c": 18.0,
      "temperature_source": "open-meteo-archive",
      "gap_months": 1,
      "average_daily_power_curve_kw": [0.322, 0.335, 0.326],
      "level_model": "w=0.500*last_obs + 0.500*History Ridge",
      "shape_model": "Shared-weight LR",
      "shape_basis": "observed"
    }
  ],
  "location": "Loughborough, UK",
  "model_version": "refit-v1",
  "warnings": []
}
```

说明：

- `anchor_month` 是最后一条读数所在月份；`months` 固定 3 项，从 `anchor_month` 的下一个月开始连续排列。
- 每项 `months` 都包含日均电量、月总电量（`日均 × 当月天数`）和 24 个 `average_daily_power_curve_kw`；**第一项即“接下来一个月”**，作为默认展示的 24h 曲线。
- `gap_months` 是目标月与最近观测月的间隔（1/2/3）。阶段①按 `w = max(0, 0.5 − 0.15·(gap−1))` 在“最近观测”和“历史 Ridge”之间加权，`level_model` 字段回显实际权重。
- `shape_basis`：`observed` 表示该家庭有小时级历史、24h 形状由阶段②共权重回归给出；`unavailable` 表示该数据源没有小时级历史（例如只有日粒度数据），此时**不返回 24h 曲线**，`average_daily_power_curve_kw` 为空数组，仍返回月度日均与月总电量，并在 `warnings` 中说明。
- `average_daily_power_curve_kw` 的 24 个值之和等于该月日均电量（kWh→kW 按 1 小时折算）。
- 历史取数优先使用电器名为 `Aggregate` 的读数；该月没有 `Aggregate` 时才汇总分项电器，避免重复计算。
- `history` 返回最近 6 个实际月，仅用于界面参考。

错误：

- `403 FORBIDDEN_HOUSEHOLD`
- `400 NO_READINGS`：该家庭没有任何读数
- `503 MODEL_NOT_READY`

### 6.12 预测用月平均温度

预测的每个月都需要一个月平均温度，由服务端的温度模块解析，来源按以下顺序确定并回显在 `temperature_source`：

| 值 | 含义 |
|---|---|
| `open-meteo-archive` | Open-Meteo 历史接口返回该月实测月均温（目标月已完整过去） |
| `open-meteo-climatology` | Open-Meteo 最近 5 年同月均值（目标月尚未归档/属于未来） |
| `local-reference` | 网络不可用，改用随仓库提供的 Loughborough 参考文件 |
| `builtin` | 参考文件缺失，使用内置的 Loughborough 月气候均值 |

- 位置固定为 Loughborough（52.77°N, −1.2°W），时区 `Europe/London`。
- 单月实测为 1 次请求；气候态一次取 5 个完整年份（覆盖 12 个月），结果写入 `cache/weather_loughborough.json`，气候态缓存 180 天。
- `WEATHER_MODE=offline` 可完全禁用网络请求（测试与离线演示）。

### 6.13 导出汇总报告（加分项）

```http
GET /api/v1/reports/summary
  ?granularity=month
  &household_ids=94
  &household_ids=435
  &start_date=2023-01-01
  &end_date=2023-12-31
  &format=csv
Authorization: Bearer <token>
```

查询参数：

| 参数 | 类型 | 说明 |
|---|---|---|
| `granularity` | string | `month` 或 `year` |
| `household_ids` | int[] | 1–5 个家庭 |
| `format` | string | `csv`，`xlsx` 可选 |
| `include_appliance_ids` | int[] | 只包含这些电器 |
| `exclude_appliance_ids` | int[] | 排除这些电器 |

响应头：

```http
200 OK
Content-Type: text/csv; charset=utf-8
Content-Disposition: attachment; filename="consumption_report_2023-01_2023-12.csv"
```

CSV 列：

```text
household_id,period,total_kwh,household_size_median,kwh_per_resident
94,2023-01,312.4,3,104.13
94,2023-02,298.7,3,99.57
```

说明：

- `kwh_per_resident` 使用该家庭在周期内的 `household_size` 中位数计算。
- 缺失周期不导出，或导出空值，具体在实现中固定一种并写进 SRS。

### 6.14 管理员用户列表

```http
GET /api/v1/admin/users?page=1&page_size=20
Authorization: Bearer <admin-token>
```

响应 `200`：

```json
{
  "items": [
    {
      "id": 1,
      "username": "demo1",
      "display_name": "Demo 1",
      "role": "user",
      "is_active": true,
      "household_count": 5
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 20
}
```

### 6.15 管理员创建用户

```http
POST /api/v1/admin/users
Authorization: Bearer <admin-token>
Content-Type: application/json
```

```json
{
  "username": "demo2",
  "password": "demo123",
  "display_name": "Demo 2",
  "role": "user"
}
```

响应 `201`：

```json
{
  "id": 2,
  "username": "demo2",
  "display_name": "Demo 2",
  "role": "user",
  "is_active": true
}
```

错误：

- `409 USERNAME_EXISTS`
- `422 VALIDATION_ERROR`

### 6.16 管理员修改用户

```http
PATCH /api/v1/admin/users/2
Authorization: Bearer <admin-token>
Content-Type: application/json
```

```json
{
  "display_name": "Demo User 2",
  "role": "user",
  "is_active": false
}
```

响应 `200`：

```json
{
  "id": 2,
  "username": "demo2",
  "display_name": "Demo User 2",
  "role": "user",
  "is_active": false
}
```

### 6.17 管理员批量设置家庭归属

```http
POST /api/v1/admin/users/2/households
Authorization: Bearer <admin-token>
Content-Type: application/json
```

```json
{
  "household_ids": [1, 2, 3, 4, 5]
}
```

响应 `200`：

```json
{
  "user_id": 2,
  "owned": [1, 2, 3, 4, 5]
}
```

说明：

- 该接口把 `households.owner_user_id` 批量设为 `user_id`。
- 一个用户可以拥有多个家庭，但每个家庭的 `owner_user_id` 只有一个值。
- 若家庭原先属于其他用户，会转移归属；原用户随即失去访问权限。
- 接口幂等，重复设置不报错。

错误：

- `404 USER_NOT_FOUND`
- `404 HOUSEHOLD_NOT_FOUND`

### 6.18 管理员家庭列表

```http
GET /api/v1/admin/households?page=1&page_size=20
Authorization: Bearer <admin-token>
```

响应结构与普通家庭列表相同，但包含全部 500 户，并额外返回 `owner_user_id`。

### 6.19 管理员导入 CSV（创建新数据源）

```http
POST /api/v1/admin/imports
Authorization: Bearer <admin-token>
Content-Type: multipart/form-data
```

表单字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `file` | file | CSV 文件 |
| `name` | string | 可选，新数据源显示名；缺省用文件名（去扩展名），最终 ID 由名称转写并保证唯一 |
| `dry_run` | bool | 可选，只校验，**不创建数据源** |

真实导入不会写入当前数据源：服务端在 `data_sources/` 下新建一个 SQLite 文件，写入 `db/01_business.sql` 结构、只初始化 `admin` / `admin123` 一个账号，再导入 CSV；成功后才登记到 `sources.json`。导入失败会删除该文件，不留下半成品。

响应 `200`：

```json
{
 "import_id": 1,
 "status": "completed",
 "filename": "household_electricity_consumption.csv",
 "total_rows": 100000,
 "inserted_rows": 99996,
 "rejected_rows": 4,
 "duplicate_rows": 4,
 "quality_flagged_rows": 29607,
 "data_source": "household-electricity-consumption",
 "data_source_name": "household_electricity_consumption"
}
```

`dry_run=true` 时 `status` 为 `dry_run`，`data_source` 与 `data_source_name` 为 `null`。

错误：

- `400 IMPORT_EMPTY`：CSV 没有一行可导入，此时不会创建数据源，也不会留下文件。
- `500 IMPORT_FAILED`：CSV 结构非法或导入过程失败，已创建的文件会被删除。

说明：

- 导入阶段处理 Latin-1 编码。
- 按 `household_id + appliance_id + reading_date + reading_time` 去重；新数据库从空表开始，因此重复行只来自文件内部。
- CLI：`python -m app.scripts.import_csv --path ... --new-source "名称"` 与接口行为一致；不带 `--new-source` 时仍导入 `default` 数据源。

### 6.20 管理员导入历史

```http
GET /api/v1/admin/imports?page=1&page_size=20
Authorization: Bearer <admin-token>
```

返回**当前数据源**的导入批次。由于每次导入都建立新库，新批次记录在其所属数据源内。

响应 `200`：

```json
{
  "items": [
    {
      "import_id": 1,
      "filename": "household_electricity_consumption.csv",
      "status": "completed",
      "total_rows": 100000,
      "inserted_rows": 99996,
      "rejected_rows": 4,
      "imported_at": "2026-11-24T14:00:00+08:00"
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 20
}
```

### 6.21 管理员数据源列表

```http
GET /api/v1/admin/datasources
Authorization: Bearer <admin-token>
```

响应 `200`：`items` 在 6.0 的字段基础上追加 `created_by`、`import_filename`、`reading_count`。

```json
{
  "items": [
    {
      "id": "default",
      "name": "默认数据源",
      "is_default": true,
      "available": true,
      "created_at": null,
      "created_by": null,
      "import_filename": null,
      "household_count": 500,
      "reading_count": 99996
    }
  ]
}
```

### 6.22 管理员删除数据源

```http
DELETE /api/v1/admin/datasources/{source_id}
Authorization: Bearer <admin-token>
```

响应 `204 No Content`。服务端先释放该库的连接池，再删除 `<id>.db` 及其 `-wal`/`-shm` 文件，最后才从 `sources.json` 移除条目；删除失败不会留下半删状态。

保护规则：

- `default` 数据源不能删除（`400 DATASOURCE_DEFAULT_PROTECTED`）。
- 当前会话自身所属的数据源不能删除（`400 DATASOURCE_IN_USE`），避免把自己踢下线。
- 文件仍被占用时返回 `409 DATASOURCE_DELETE_FAILED`，可稍后重试。

被删除数据源的令牌在后续请求中返回 `401 DATASOURCE_UNAVAILABLE`，前端会自动回到登录页。

---

## 7. 权限模型

### 7.1 角色

| 角色 | 权限 |
|---|---|
| `user` | 访问 `households.owner_user_id = 当前用户` 的家庭；可对比、导出；预测也必须校验家庭归属 |
| `admin` | 访问全部家庭；管理用户、家庭归属、导入、质量摘要 |

### 7.2 家庭归属校验

所有涉及 `household_ids` 的接口都要执行：

```text
requested_ids ⊆ accessible_ids
```

- Admin：`accessible_ids` 为全部家庭。
- User：`accessible_ids` 来自 `households.owner_user_id = user.id` 的家庭。
- 校验失败返回 `403 FORBIDDEN_HOUSEHOLD`。
- 错误响应不返回具体非本人家庭 ID，避免泄露数据存在性。

### 7.3 平均曲线权限

- `scope=all`：匿名聚合，只返回均值、家庭数量，不返回家庭 ID。
- `scope=accessible`：只统计当前用户可访问的家庭。
- 若课程要求严格数据隔离，可把 User 的默认 `scope` 改为 `accessible`，Admin 才允许 `all`。

### 7.4 原始数据

- 不提供普通用户的原始读数接口。
- 普通用户只能访问聚合后的序列、占比和预测结果。
- 如需要原始数据，只能通过 Admin 导入历史或后台脚本。

---

## 8. 主要数据结构

### 8.1 HouseholdSummary

```json
{
  "household_id": 94,
  "display_name": "Home 94",
  "size_median": 3,
  "avg_temp_c": 14.7,
  "avg_daily_kwh": 1.52,
  "reading_count": 201,
  "first_date": "2023-01-01",
  "last_date": "2023-12-28"
}
```

### 8.2 ConsumptionSeriesItem

```json
{
  "household_id": 94,
  "display_name": "Home 94",
  "period": "2023-01-01",
  "kwh": 12.3,
  "reading_count": 8,
  "color_index": 0
}
```

### 8.3 AveragePoint

```json
{
  "period": "2023-01-01",
  "avg_kwh": 1.48,
  "household_count": 498,
  "expected_households": 500
}
```

### 8.4 PredictRequest

```json
{
  "household_id": 1,
  "household_size": 3
}
```

### 8.5 PredictResponse

```json
{
  "household_id": 1,
  "display_name": "Home 1",
  "household_size": 3,
  "anchor_month": "2015-06",
  "last_reading_date": "2015-06-30",
  "history": [
    {
      "period": "2015-05",
      "daily_average_energy_kwh": 11.09,
      "reading_days": 31
    }
  ],
  "months": [
    {
      "period": "2015-07",
      "daily_average_energy_kwh": 6.802,
      "monthly_energy_estimate_kwh": 210.9,
      "days_assumed": 31,
      "temperature_c": 18.0,
      "temperature_source": "open-meteo-archive",
      "gap_months": 1,
      "average_daily_power_curve_kw": [
        0.322, 0.335, 0.326, 0.306, 0.303, 0.377,
        0.4, 0.546, 0.604, 0.522, 0.493, 0.524,
        0.531, 0.533, 0.476, 0.516, 0.646, 0.851,
        0.891, 0.76, 0.67, 0.578, 0.478, 0.363
      ],
      "level_model": "w=0.500*last_obs + 0.500*History Ridge",
      "shape_model": "Shared-weight LR",
      "shape_basis": "observed"
    }
  ],
  "location": "Loughborough, UK",
  "model_version": "refit-v1",
  "warnings": []
}
```

### 8.6 ErrorResponse

```json
{
  "detail": {
    "code": "FORBIDDEN_HOUSEHOLD",
    "message": "One or more households are not accessible."
  }
}
```

---

## 9. 实现建议

### 9.1 FastAPI 依赖

- `get_current_user()`：解析 JWT，加载用户。
- `require_admin()`：校验 `role == "admin"`。
- `ensure_household_access(user, household_ids)`：执行家庭归属校验。
- `get_db()`：提供 SQLAlchemy/SQLModel session。

### 9.2 SQL 聚合

- 单户/多户序列：

```sql
SELECT household_id, reading_date, SUM(energy_kwh) AS kwh, COUNT(*) AS reading_count
FROM energy_readings
WHERE household_id IN (...)
  AND reading_date BETWEEN :start AND :end
  AND appliance_id NOT IN (...)
GROUP BY household_id, reading_date
ORDER BY reading_date, household_id;
```

- 平均曲线必须两阶段：

```sql
WITH home_daily AS (
  SELECT household_id, reading_date, SUM(energy_kwh) AS kwh
  FROM energy_readings
  WHERE reading_date BETWEEN :start AND :end
    AND appliance_id NOT IN (...)
  GROUP BY household_id, reading_date
)
SELECT reading_date, AVG(kwh) AS avg_kwh, COUNT(*) AS household_count
FROM home_daily
GROUP BY reading_date
ORDER BY reading_date;
```

### 9.3 索引

- `energy_readings (household_id, reading_date)`
- `energy_readings (reading_date, appliance_id)`
- `households (owner_user_id)`：加速“当前用户拥有哪些家庭”的过滤。

### 9.4 缓存

- 平均曲线和电器列表可以加 60 秒内存缓存或 Redis 缓存。
- 10 万行数据不强制预聚合；如果 SVVP 压测超过 500ms，再加物化日汇总表。

### 9.5 CORS 与部署

- 开发环境允许前端 `http://localhost:5173`。
- 生产/演示使用 `uvicorn app.main:app --host 0.0.0.0 --port 8000`。
- OpenAPI 文档保留 `/docs`，演示时可直接展示接口。

---

## 10. 验收清单

- [ ] User A 登录后只能看到 `owner_user_id = A` 的家庭。
- [ ] 修改 URL 中的家庭 ID 返回 `403`。
- [ ] 单户默认日用电正常显示。
- [ ] 日/月/年聚合切换正确。
- [ ] 5 户对比正常，6 户返回 `400`。
- [ ] 排除冰箱后序列和平均曲线同步变化。
- [ ] 平均曲线返回 `household_count` 和 `expected_households`。
- [ ] 预测接口只需家庭 ID，返回最后一条读数之后的 3 个月日均/月总用电，以及下一个月的 24 小时曲线。
- [ ] 预测各月温度来自温度服务（Open-Meteo 实测或气候态），并回显 `temperature_source`。
- [ ] 只有日粒度数据的数据源预测时 `shape_basis` 为 `unavailable`、不返回 24h 曲线，并给出告警。
- [ ] 管理员可创建用户并批量设置家庭归属。
- [ ] CSV 导入 10 万行，4 条重复被拒绝，质量摘要数据一致。
- [ ] `/docs` 能展示全部接口并可直接调试。
