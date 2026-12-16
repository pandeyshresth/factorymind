# ◆ FactoryMind — AI Maintenance Copilot + Analytics Platform

When a machine breaks down, technicians lose time searching manuals and old records while the downtime keeps growing. In FactoryMind, a technician describes the problem by text or voice, even in informal shop-floor wording. The AI answers from the uploaded manuals with the **cause and fix, plus page citations**. An agent drafts a **work order** that moves forward **only after a supervisor approves it**. The dashboard shows **downtime, MTTR, MTBF, Pareto** and **ML failure risk (with SHAP explanations)**.

![Dashboard](docs/screenshots/dashboard.png)

```
Sensor risk ↑ → fix from the manual (RAG) → agent work order draft → supervisor approve → technician repair → dashboard update
```

| | |
|---|---|
| **Backend** | Python · FastAPI · SQLAlchemy 2 · Alembic · JWT auth with 3 roles |
| **AI** | Hybrid RAG (BM25 + pgvector, RRF fusion) · LangGraph agent · LLM provider of your choice (Anthropic / OpenAI / **offline mode with no key**) |
| **Data** | PostgreSQL + pgvector (HNSW index) · read-only DB role for Ask-your-data · SQLite for quick local runs |
| **ML** | Logistic regression baseline → XGBoost · TreeSHAP explanations · leakage-safe features |
| **Frontend** | React + TypeScript + Recharts (supervisor/admin) · Flutter (technician) |
| **Ops** | Docker Compose · GitHub Actions CI (SQLite **and** Postgres) · pytest (43 tests) · ruff · RAG eval harness · LLM cost/latency traces |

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
| **RAG** | Upload (PDF/MD/TXT) → section-aware chunking → embeddings → query normalization → hybrid search (BM25 + vector, RRF) → answers with **[n] citations (doc, page, section)** → **refusal** ("I don't know") when the manuals don't cover the question | Must ✅ |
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

**RAG eval:** three question sets, all with `--top-k 3`, offline mode + hashing embeddings.

| Set | Questions | Hit@3 | Top-1 | Refusal acc. | False refusal | Faithfulness |
|---|---|---|---|---|---|---|
| Original (`questions.jsonl`) | 48 in-scope + 12 out-of-scope | 100% | 95.8% | 91.7% | 0.0% | 95.1% |
| Dev, used for tuning (`questions_dev.jsonl`) | 33 + 7, informal wording | 100% | 90.9% | 100% | 0.0% | 95.4% |
| **Held-out field set** (`questions_field.jsonl`) | 38 + 6, informal wording, no fault codes | 94.7% | **92.1%** | **83.3%** | **5.3%** | 98.5% |

Latency is about 1 ms per query and LLM cost is $0 in offline mode.

**Fixing informal questions (before → after on the held-out field set):**

| Metric | Before | After |
|---|---|---|
| False refusal (valid question answered with "I don't know") | 52.6% | **5.3%** |
| Top-1 accuracy | 71.1% | **92.1%** |
| Refusal accuracy (off-topic questions) | 66.7% | **83.3%** |

The problem: technicians often type informal questions that mix romanized Hindi words with English, while the manuals are formal English, and exact-word search cannot match them. The fix, in `backend/app/rag/query_normalize.py`: drop filler words, map informal words to the English terms the manuals use (a word meaning "hot" expands to hot / overheat / heat), and count coverage per original word in the refusal check, ignoring machine names. All tuning was done on the dev set only. The field set was measured once at the end.

> ⚠ Honest caveats: all three question sets were written by the project author, and the original set was written together with the manuals, so real-world numbers will be lower. The 5 remaining field-set failures are genuine meaning gaps (e.g. a question about "how many minutes an end mill can run" vs the manual's "tool life of 200 minutes") that keyword methods cannot close; multilingual or LLM embeddings are the next step. Collect real technician questions and re-measure. Reproduce with `python ../evals/run_eval.py --top-k 3 --questions ../evals/questions_field.jsonl`; failures are listed in `evals/results/*.json`.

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
    rag/          chunking, embeddings, ingest (+injection guard), query normalization, hybrid retrieve, grounded answer
    analytics/    MTTR/MTBF/Pareto, alerts + anomaly, Ask-your-data (safe text-to-SQL)
    ml/           features (leak-safe), train (baseline + XGBoost), predict (+SHAP)
    llm/          provider-agnostic client + cost/latency tracing
    db/ core/     models, session, config, security, role deps
    seed.py       demo data
  backend/migrations/   Alembic (pgvector extension, HNSW index, read-only role)
  backend/tests/        43 pytest tests
  web/                  React dashboard
  mobile/               Flutter technician app
  evals/                questions*.jsonl (original, dev, held-out field) + run_eval.py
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
- Better embeddings (OpenAI / multilingual bge-m3) and measuring the improvement over hashing + query normalization
- Ingestion via a Redis queue worker (currently FastAPI BackgroundTasks; Redis is in compose but unused)
- Langfuse tracing (the `llm_traces` table does basic latency/cost tracking today)
- Whisper on the server, photo diagnosis, refresh tokens / httpOnly cookies, rate limiting
- Deployment (Render / Railway / Fly.io + managed Postgres) and a live link

## Data & licences
- Sample manuals in `data/manuals/` were written for this demo and are not real vendor documents.
- Repair logs and the sensor stream are **synthetic/simulated**, and the dashboard says so.
- UCI AI4I 2020 dataset: CC BY 4.0, cite Matzka (2020).
