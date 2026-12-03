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

This repository includes the FastAPI service, SQLite schema, CSV import, accounts and role permissions, offline model inference, the core P0/P1 APIs and self-contained tests.

API fields, permissions, error codes and response structures follow `docs/API.md` v0.1 as the single contract. The implementation and tests are aligned with that document.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python -m app.scripts.bootstrap --reset
uvicorn app.main:app --reload
```

After startup:

- API docs: <http://127.0.0.1:8000/docs>
- ReDoc: <http://127.0.0.1:8000/redoc>

The prototype is not registered as a backend route. Open `prototype/index.html` directly to view it.

The iPadOS-style translucent sidebar static mockup is available at `prototype/ipados-vue.html`. It is kept as a visual reference only and is not part of the production frontend build.

## Frontend

The production frontend lives in `frontend/` and uses Vue 3, TypeScript, Vite, Vue Router and ECharts. The interface uses a full-screen iPadOS-style translucent sidebar layout and includes Overview, Analysis, AI Forecast, Reports and the Admin Console. Trend charts, 24-hour profiles, appliance breakdowns, sparklines and donut charts are all rendered on demand with ECharts.

All cards use the official Vue Bits Spotlight Card (`frontend/src/components/SpotlightCard.vue`). The spotlight follows the pointer, highlights the card edge, supports proximity sensing and press flares, and respects `prefers-reduced-motion`. It is applied to the login showcase and login form, overview metrics/trend/score/appliance mix/comparison/insights, analysis breakdown and quality cards, forecast form/result/curve cards, report cards, and admin statistics and management cards. The component supports a custom root tag through `as`, so the login form remains a native `<form>` with normal submission semantics.

The interface supports instant Chinese / English switching. Language buttons are available at the top-right of the login page and in the authenticated header. The selection is persisted in browser `localStorage`, and dates, people counts, appliance names, chart tooltips and status messages are updated immediately.

```bash
cd frontend
npm install
npm run dev
```

Development URL: <http://127.0.0.1:5173/>. Vite proxies `/api` to `http://127.0.0.1:8000` by default. The app restores the JWT session from the current tab on startup. Without a valid session, it shows the full-screen login page with branding on the left and the login form on the right. A data source must be selected before entering an account from that source. Households, series, predictions, reports and admin operations all call FastAPI directly; the frontend contains no demo data or offline fallback data.

The advanced options on the login page can change the API Base URL. To point to a separately deployed API, copy `frontend/.env.example` and set `VITE_API_BASE_URL`.

Permission behavior:

- `user`: loads only owned households and can compare up to 5 households at once.
- `admin`: loads all households through pagination and displays the Admin Console entry. Admins can create/deactivate users, change roles, transfer household ownership, validate or import CSV files, inspect import history, and create or inspect data sources.
- A regular user visiting `#/admin` directly is redirected to Overview.

```bash
npm run typecheck
npm run build
```

`frontend/dist/` is a deployable static artifact. `prototype/ipados-vue.html` is retained as the approved visual reference and is not included in the production build.

## Deployment

Same-origin deployment is recommended for production: serve `frontend/dist/` with Nginx and reverse-proxy `/api/` to a local Uvicorn process. Keep the SQLite database, imported data sources and weather cache on persistent local storage. The backend only supports SQLite, so run a single Uvicorn process to avoid write-lock contention between workers.

Prerequisites: Python 3.11+, Node.js 20 LTS and Nginx.

Note: `models/*.joblib` is ignored by `.gitignore`. The following model files must be uploaded to the server separately:

```text
models/refit-v1/stage1_history_ridge.joblib
models/refit-v1/stage2_shared_lr_gapaware.joblib
```

### 1. Backend Environment

```bash
cd /srv/watthome
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and verify at least the following settings:

```dotenv
DATABASE_URL=sqlite:////srv/watthome/app.db
JWT_SECRET=replace-this-secret-with-at-least-32-bytes
ACCESS_TOKEN_EXPIRE_MINUTES=60
PREDICTION_MODEL_DIR=/srv/watthome/models/refit-v1
WEATHER_CACHE_PATH=/srv/watthome/cache/weather_loughborough.json
DATA_SOURCES_DIR=/srv/watthome/data_sources
CORS_ORIGINS=["https://energy.example.com"]
```

The directory containing `app.db`, plus `data_sources/` and `cache/`, must be writable by the system user running the backend. For the first deployment or a full rebuild:

```bash
python -m app.scripts.bootstrap --reset \
  --csv /srv/watthome/data/household_electricity_consumption.csv
```

Never use `--reset` against an existing production database. If the data is already present, only verify that both `.joblib` files exist under `models/refit-v1/` and start the service.

### 2. Backend Service

Use systemd to manage Uvicorn:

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

Save it as `/etc/systemd/system/watthome.service`, then run:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now watthome
sudo systemctl status watthome
```

### 3. Frontend Build

```bash
cd /srv/watthome/frontend
npm ci
VITE_API_BASE_URL=/api/v1 npm run build
sudo mkdir -p /var/www/watthome
sudo cp -r dist/. /var/www/watthome/
```

`VITE_API_BASE_URL` is embedded into the frontend build. Keep `/api/v1` when the frontend and API share a domain. For split-domain deployment, use the full API URL, for example `https://api.example.com/api/v1`.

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

Validate and reload Nginx:

```bash
sudo nginx -t
sudo systemctl reload nginx
```

After enabling HTTPS for the domain, update `CORS_ORIGINS` to the actual public origin and restart the backend. For split-domain deployment, add the frontend origin to `CORS_ORIGINS` in addition to setting `VITE_API_BASE_URL`.

### 5. Persistence and Backups

Runtime data that must be backed up or migrated:

- `app.db`, plus `app.db-wal` and `app.db-shm` if present
- `data_sources/` (imported data sources and `sources.json`)
- `cache/` (weather cache)
- `.env` and `models/refit-v1/*.joblib`

For SQLite backups, stop the service first or use `sqlite3 app.db ".backup 'backup.db'"` so unmerged WAL data is not lost. `dist/` is a build artifact and can be regenerated for each release.

If the dataset is not in the default search path, pass it explicitly:

```bash
python -m app.scripts.bootstrap --reset --csv /path/to/household_electricity_consumption.csv
```

`bootstrap` performs the following steps:

1. Runs only `db/01_business.sql` to create the database.
2. Imports the CSV, handling Latin-1 encoding, deduplication, quality flags and household profiles.
3. Creates the administrator and regular users, then assigns seed households by average-temperature bucket.
4. Validates the two-stage model artifacts under `models/refit-v1/`; no training is performed at runtime.

`db/02_log.sql` is reserved but not used by initialization, ORM or runtime logic.

## Built-in Accounts

| Username | Password | Role | Households |
|---|---|---|---|
| `admin` | `admin123` | `admin` | All 500 |
| `demo1` | `demo123` | `user` | 5 |
| `demo2` | `demo123` | `user` | 5 |

## Data Sources

The system supports multiple isolated data sources. Each data source is an independent SQLite file.

- The `default` data source points to `app.db` in the project root, is created by `bootstrap`, and contains all three accounts listed above.
- Each CSV import through the Admin Console or CLI creates a new SQLite file under `data_sources/`. It uses the same business schema and initializes only the `admin` / `admin123` account.
- Administrators can delete imported data sources from the console, except for the default data source and the source used by the current session. Deleting a source closes its connections and removes the corresponding `.db` file.
- The data source manifest is stored in `data_sources/sources.json`; `data_sources/` is ignored by `.gitignore`.
- A data source must be selected at login, and the JWT carries its data source ID (`ds` claim). All subsequent requests read and write only that source. A token from one source cannot read another source's data.
- If a data source's `.db` file is removed, its tokens return `401 DATASOURCE_UNAVAILABLE`, and the login selector marks it as file missing.

UI entry points:

- The Data Source selector on the login page (calls `GET /api/v1/datasources` without authentication).
- The Data Sources card in the Admin Console lists all sources and their household/reading counts. The New Data Source card creates a new database directly from an uploaded CSV.
- The sidebar footer and account popover show the data source used by the current session.

## Scripts

```bash
python -m app.scripts.init_db --reset
python -m app.scripts.import_csv --path /path/to/data.csv
python -m app.scripts.import_csv --path /path/to/data.csv --new-source "Campus 2026"
python -m app.scripts.seed_demo
```

`--new-source` creates a new data source according to the rules in section 6.19. Without it, the CSV is imported into the `default` data source.

At startup, the service loads only the two-stage model under `models/refit-v1/` and performs inference. There are no training or retraining endpoints.

## Prediction

The prediction model comes from `model_training/` (REFIT, 20 households, 2013–2015, 346 household-months):

- Stage 1: a history Ridge(L2) model is blended with the latest observation using gap-aware weights to estimate monthly average daily energy `E`.
- Stage 2: a shared-weight linear regression blends the latest 24-hour shape, the household's historical average shape and the monthly climate shape to estimate shape `S`.
- The service returns `E`, the 24-hour curve for `E×S`, and the monthly total energy.

`POST /api/v1/ai/predict` only requires `household_id`. It predicts the average daily and monthly total energy for the next 3 months after the household's last reading and returns the 24-hour average power curve for the next month (`months[0]`). The 24-hour curve requires hourly readings; if the data source only has daily granularity, the curve is omitted. Monthly temperatures use Loughborough monthly averages from the Open-Meteo API. For future months that are not yet archived, the most recent 5-year climate normals are used. If the network is unavailable, the service falls back to bundled reference data or built-in climate means. Temperature results are cached in `cache/weather_loughborough.json`, and `WEATHER_MODE=offline` enables fully offline operation.

The inference implementation matches `model_training/scripts/08_predict_final.py` and has been value-checked against 5 input groups, including gap months, short history and no history. See [model_training/README.md](../model_training/README.md) for training and validation details.

## Tests

Tests use temporary SQLite databases and temporary model files, so local `app.db` is not modified.

```bash
pytest
ruff check app tests main.py
```

## Structure

```text
app/
  routers/        # auth / datasources / households / consumption / ai / reports / admin
  services/       # aggregation, imports, prediction, weather, seed data, data source registry
  scripts/        # database setup, import, one-step bootstrap
  models.py       # SQLAlchemy ORM
  main.py         # FastAPI application entry
db/               # business schema SQL (02 reserved and unused)
data_sources/     # generated isolated SQLite data sources (ignored)
docs/             # API documentation and ER diagram
models/           # refit-v1 two-stage model artifacts (level + 24h shape)
prototype/        # static UI prototypes
frontend/         # Vue 3 + TypeScript production frontend
tests/            # self-contained API tests
```

## Data Quality

Imports are deduplicated by `household_id + appliance_id + reading_date + reading_time`. Records with temperatures clearly inconsistent with the season are marked `seasonal_temp_outlier` but remain in the business tables. Household size, average temperature, average daily energy and other profiles are refreshed into `household_profiles` after import.

## Documentation

- [Interactive database ER diagram](docs/ER.html)
- [API documentation](docs/API.md)
- [UI prototype](prototype/index.html)
- [iPadOS-style visual reference](prototype/ipados-vue.html)

## Database

- [Business tables and views](db/01_business.sql)
- [Reserved audit tables (not executed or used)](db/02_log.sql)

Initialization executes only:

```bash
sqlite3 app.db < db/01_business.sql
```

`db/02_log.sql` is retained in the repository but must not be executed, and the application must not depend on its tables.
CSV imports support both the administrator upload API and the CLI/bootstrap path. Import batches are recorded in the `import_batches` business table.

Open `docs/ER.html` directly in a browser to inspect the ER diagram. The page supports dragging entities, zooming, searching tables/fields, inspecting constraints and relationships, and exporting SVG.

The model uses offline pre-trained artifacts. At startup, FastAPI loads `models/refit-v1/stage1_history_ridge.joblib` and `stage2_shared_lr_gapaware.joblib` and only performs inference.

Stage 1 uses temperature, population, month and `lag1` / `lag12` / `hist_mean` / `has_lag1` to predict monthly average daily energy, and downweights the latest observation based on the gap to the target month: `w = max(0, 0.5 − 0.15·(gap−1))`.
Stage 2 uses shared-weight linear regression to estimate the 24-hour shape. For gaps longer than 2 months it shrinks toward `0.7H + 0.3C`. If the data source has no hourly history, no 24-hour curve is emitted (`shape_basis: "unavailable"`), and only monthly average daily and monthly total energy are returned.

Historical total energy uses `Aggregate` first and falls back to appliance-level totals only when needed to avoid double counting. `/appliances` and `/consumption/breakdown` do not treat `Aggregate` as an appliance.
