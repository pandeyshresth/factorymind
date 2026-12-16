# ◆ FactoryMind — AI Maintenance Copilot + Analytics Platform

Jab koi machine kharab hoti hai to technician manuals aur purane records me jawab dhundta rehta hai, aur utni der downtime badhta rehta hai. FactoryMind me technician text ya voice se problem batata hai. AI uploaded manuals se **wajah aur fix page citation ke saath** deta hai. Ek agent **work order draft** karta hai jo **supervisor ke approve karne ke baad hi** aage badhta hai. Dashboard par **downtime, MTTR, MTBF, Pareto** aur **ML failure risk (SHAP explanation ke saath)** dikhta hai.

![Dashboard](docs/screenshots/dashboard.png)

```
Sensor risk ↑ → manual se fix (RAG) → agent work order draft → supervisor approve → technician repair → dashboard update
```

| | |
|---|---|
| **Backend** | Python · FastAPI · SQLAlchemy 2 · Alembic · JWT auth with 3 roles |
| **AI** | Hybrid RAG (BM25 + pgvector, RRF fusion) · LangGraph agent · LLM provider of your choice (Anthropic / OpenAI / **offline mode with no key**) |
| **Data** | PostgreSQL + pgvector (HNSW index) · read-only DB role for Ask-your-data · SQLite for quick local runs |
| **ML** | Logistic regression baseline → XGBoost · TreeSHAP explanations · leakage-safe features |
| **Frontend** | React + TypeScript + Recharts (supervisor/admin) · Flutter (technician) |
| **Ops** | Docker Compose · GitHub Actions CI (SQLite **and** Postgres) · pytest (37 tests) · ruff · RAG eval harness · LLM cost/latency traces |

---

## 1. Quick start (5 minutes, no API key needed)

### Option A: Docker (recommended)
```bash
cp .env.example .env          # change JWT_SECRET
docker compose up --build
```
- Web dashboard: http://localhost:5173
- API docs (Swagger): http://localhost:8000/docs

### Option B: Local, without Docker
```bash
# Terminal 1: backend
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m app.seed --reset        # demo users, machines, manuals, 180 days of repair logs, trains the model
uvicorn app.main:app --reload

# Terminal 2: web
cd web
npm install
npm run dev                       # http://localhost:5173
```

### Demo logins (seed data)
| Role | Email | Password | What they see |
|---|---|---|---|
| Supervisor | supervisor@factorymind.local | Super@12345 | Dashboard, approvals, Ask-your-data |
| Technician | tech@factorymind.local | Tech@12345 | Copilot, report incident, own work |
| Admin | admin@factorymind.local | Admin@12345 | Everything + manual upload + users |

### Turning on a real LLM
Set these in `.env`, then restart:
```
LLM_PROVIDER=anthropic         # or openai
ANTHROPIC_API_KEY=sk-...
EMBEDDING_PROVIDER=openai      # optional: better semantic search (needs OPENAI_API_KEY, then re-run seed)
```
**Offline mode** (the default) works without any key. Answers are extractive, built from the structure of the manual (causes plus steps), and Ask-your-data uses rule templates. That is why tests and CI run free.

### Live sensor demo
```bash
python scripts/simulate_sensors.py --degrade CNC-03 --interval 3
```
Over a few minutes, CNC-03's risk goes up and an alert appears. On the dashboard, click "Create work order" to run the full loop.

---

## 2. Features (from the master plan)

| Module | What's built | Priority |
|---|---|---|
| **RAG** | Upload (PDF/MD/TXT) → section-aware chunking → embeddings → hybrid search (BM25 + vector, RRF) → answers with **[n] citations (doc, page, section)** → **refusal** ("mujhe nahi pata") when the manuals don't cover the question | Must ✅ |
| **Agent** | LangGraph: `load_incident → check_history → search_manual → diagnose → draft_work_order`. Status stays `pending_approval` until a supervisor approves | Must ✅ |
| **Apps** | JWT login, roles (technician < supervisor < admin), React dashboard, Flutter app | Must ✅ |
| **Analytics** | Downtime trend, MTTR, MTBF, availability, Pareto (80/20) | Must ✅ |
| **Prediction** | Logistic baseline + XGBoost, threshold tuned on the validation set, SHAP top factors per reading | Should ✅ |
| **Alerts** | Simulated sensor stream, high-risk alert + robust z-score anomaly alert, deduplication | Should ✅ |
| **Voice** | Flutter on-device speech-to-text (en_IN). Server-side Whisper is the upgrade path | Could ◐ |
| **Photo** | Not built (vision model) | Could ✗ |
| **Ask your data** | NL → SQL → **sqlglot validation** (SELECT only, allowed tables, blocked functions, forced LIMIT) → read-only role + READ ONLY transaction + statement timeout → chart | Could ✅ |

## 3. Safety (master plan section 8)
- **Agent never acts on its own.** Every work order starts as `pending_approval`. Technicians get a 403 on approve, and a 409 if they try to start work before approval.
- **Prompt injection:** lines that look like instructions inside an uploaded manual ("ignore previous instructions…") are stripped at ingest and flagged on the document. The LLM sees context inside `<document>` tags and is told it is untrusted data. There is a test for this.
- **Ask-your-data:** three layers of defense: (1) sqlglot AST checks, (2) a Postgres `fm_readonly` role with SELECT on 6 tables only, (3) a READ ONLY transaction plus `statement_timeout`. The `users`, `audit_logs` and `chunks` tables can never be queried.
- **Dangerous steps** (electrical, hydraulic, stored energy) trigger a LOTO + supervisor-confirmation warning.
- **Secrets** live in `.env` only (git-ignored). The app refuses to start outside dev with the default JWT secret.
- **Audit log** records logins, chats, uploads, approvals and SQL queries.

## 4. Measured results

**RAG eval:** `python ../evals/run_eval.py --top-k 3` (60 questions: 48 in-scope, 12 out-of-scope)

| Config | Hit@3 | Top-1 | Refusal acc. | False refusal | Faithfulness | p50 latency |
|---|---|---|---|---|---|---|
| offline + hashing embeddings | 100% | 93.8% | 91.7% | 4.2% | 94.9% | <1 ms |
| offline + hashing, **field-style set** (44 Hinglish/vague questions) | 94.7% | 71.1% | 66.7% | **52.6%** | 100% | <1 ms |
| *your run with LLM + OpenAI embeddings* | | | | | | |

> ⚠ Honest caveat: the first 60 questions and the manuals were written together, so those numbers are optimistic. The **field-style set** (`evals/questions_field.jsonl`: 38 in-scope + 6 out-of-scope, phrased like a technician on the floor, mostly Hinglish, no fault codes) shows the real weakness: retrieval still finds the right section (Hit@3 94.7%), but the relevance threshold refuses half of the valid Hinglish questions, because hashing embeddings only match exact words. Next fix: multilingual embeddings / an LLM, then re-tune `min_relevance` on a separate validation set (not on this test set). Run it with `python ../evals/run_eval.py --top-k 3 --questions ../evals/questions_field.jsonl`. Failures are listed in `evals/results/*.json`.

**Failure model** (real **UCI AI4I 2020** data, 10k rows, 3.39% failures, stratified 70/15/15 split, threshold tuned on validation, numbers on the 1,500-row test set):

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC |
|---|---|---|---|---|---|
| Always "no failure" | — | 0.00 | — | — | — (accuracy 96.6%!) |
| Logistic regression | 0.51 | 0.39 | 0.44 | 0.44 | 0.94 |
| **XGBoost** | **0.88** | **0.88** | **0.88** | **0.88** | **0.98** |

XGBoost test confusion matrix: 45 failures caught, 6 missed, 6 false alarms out of 1,449 normal rows. Leaky columns (TWF, HDF, PWF, OSF, RNF) are excluded from the features.

Reproduce: `python scripts/download_ai4i.py && cd backend && python -m app.ml.train --data ../data/ai4i2020.csv`. If `data/ai4i2020.csv` exists, `python -m app.seed` also trains on it instead of the synthetic generator.

## 5. Project structure
```
factorymind/
  backend/app/
    api/          REST endpoints (auth, documents+chat, incidents+work orders, machines/sensors/alerts, analytics)
    agents/       LangGraph maintenance agent
    rag/          chunking, embeddings, ingest (+injection guard), hybrid retrieve, grounded answer
    analytics/    MTTR/MTBF/Pareto, alerts + anomaly, Ask-your-data (safe text-to-SQL)
    ml/           features (leak-safe), train (baseline + XGBoost), predict (+SHAP)
    llm/          provider-agnostic client + cost/latency tracing
    db/ core/     models, session, config, security, role deps
    seed.py       demo data
  backend/migrations/   Alembic (pgvector extension, HNSW index, read-only role)
  backend/tests/        37 pytest tests
  web/                  React dashboard
  mobile/               Flutter technician app
  evals/                questions.jsonl + run_eval.py
  data/manuals/         sample manuals (written for this demo)
  scripts/              sensor simulator, AI4I download, manual → PDF
  docs/                 architecture, learning guide, demo script
```

## 6. API
| Method | Path | Role |
|---|---|---|
| POST | `/auth/login` · GET `/auth/me` | all |
| POST | `/documents` (upload) · DELETE `/documents/{id}` | admin |
| POST | `/chat` | all |
| POST/GET | `/incidents` · POST `/incidents/{id}/resolve` | all |
| POST | `/work-orders/draft` | all |
| POST | `/work-orders/{id}/approve` · `/reject` | supervisor+ |
| POST | `/work-orders/{id}/status` (in_progress / done) | all (only after approval) |
| POST | `/sensors/ingest` | supervisor+ (service account) |
| GET | `/machines/{id}/risk` · `/risk/overview` · `/ml/model` · `/alerts` | all |
| POST | `/alerts/{id}/work-order` | supervisor+ |
| GET | `/analytics/downtime` · `/analytics/pareto` · POST `/analytics/ask` | supervisor+ |

Full interactive docs: http://localhost:8000/docs

## 7. What's next (honest list)
- Real manuals (check their licence) plus real eval questions from technicians
- Better embeddings (OpenAI / bge-small) and measuring the improvement over hashing
- Ingestion via a Redis queue worker (currently FastAPI BackgroundTasks; Redis is in compose but unused)
- Langfuse tracing (the `llm_traces` table does basic latency/cost tracking today)
- Whisper on the server, photo diagnosis, refresh tokens / httpOnly cookies, rate limiting
- Deployment (Render / Railway / Fly.io + managed Postgres) and a live link

## Data & licences
- Sample manuals in `data/manuals/` were written for this demo and are not real vendor documents.
- Repair logs and the sensor stream are **synthetic/simulated**, and the dashboard says so.
- UCI AI4I 2020 dataset: CC BY 4.0, cite Matzka (2020).
