# Architecture

```
 Flutter app (technician)          React dashboard (supervisor / admin)
          \                                  /
           \______  FastAPI  (JWT, roles, audit log)  ______/
           /         |              |              \
   LangGraph agent   Analytics      ML service      Ingestion (BackgroundTasks)
   (draft only)      MTTR/MTBF/     XGBoost +       PDF/MD -> chunks -> embeddings
        |            Pareto/        TreeSHAP              |
   RAG: hybrid       text-to-SQL        |                 |
   BM25 + pgvector       |              |                 |
        \________________ PostgreSQL + pgvector (HNSW) ____/
                     |                         |
          fm_readonly role (Ask-your-data)   llm_traces (latency, tokens, cost)
```

## Request flows

### 1. Technician asks a question (`POST /chat`)
1. If a machine was chosen, its `type` is used as a filter (only that machine type's manuals plus `general` ones).
2. **Hybrid search** (`rag/retrieve.py`):
   - Vector: query embedding → cosine similarity (on Postgres, the pgvector `<=>` operator with the HNSW index)
   - BM25: keyword score (exact fault codes like `E-217` and part numbers)
   - **RRF** fusion: `score = Σ 1/(60 + rank)`. No score normalisation needed.
   - Fault-code metadata boost: if the question contains `E-217` and a chunk's section heading contains it too, that chunk moves up.
3. **Relevance gate** (`is_relevant`): if the keyword overlap and vector score are both weak, the copilot refuses ("I don't know"). This is the first line of defense against hallucination.
4. **Answer**:
   - LLM mode: excerpts go inside `<document n=…>` tags. The system prompt says to answer only from them, cite with [n], and reply `I_DONT_KNOW` when the answer isn't there.
   - Offline mode: the "Likely causes" and "Step N." parts of the best section are extracted, and safety lines from related chunks are added.
5. Only the sources that were actually cited are returned. A safety warning is added if dangerous keywords appear.

### 2. Incident → work order (`POST /work-orders/draft`)
LangGraph `StateGraph`:
```
load_incident → check_history → search_manual → diagnose → draft_work_order → END
```
- `check_history`: resolved incidents on the same machine type, ranked by token overlap with a bonus for the same fault code. Duplicate fixes are removed.
- `diagnose`: LLM JSON (causes, steps, parts, minutes, confidence), or a rule-based fallback.
- The draft is saved with `status = pending_approval`. **The graph has no tool that can execute anything**, which is human-in-the-loop by design.

State machine:
```
pending_approval --(supervisor approve)--> approved --> in_progress --> done (incident resolved, resolution saved = future history)
                 \--(supervisor reject)--> rejected
```
When a work order is marked done, its resolution goes back into history, so the next diagnosis for the same fault gets better. That is the learning loop.

### 3. Sensor reading → risk → alert (`POST /sensors/ingest`)
1. Store the reading → build features (`temp_diff`, `power_w`, `wear_x_torque`, product type)
2. XGBoost probability + `pred_contribs=True` (TreeSHAP) → top 3 positive factors
3. `risk ≥ RISK_ALERT_THRESHOLD` → `high_risk` alert (deduped for 4 hours)
4. Robust z-score (median/MAD over the last 100 readings) ≥ 3.5 → `anomaly` alert
5. Supervisor clicks "Create work order" → incident + agent draft → approval loop

### 4. Ask your data (`POST /analytics/ask`)
```
question → (LLM or rule template) → SQL → sqlglot parse
  ✗ not exactly 1 statement   ✗ not SELECT/UNION   ✗ table not in allow-list   ✗ blocked function
  → force LIMIT ≤ 200 → execute as fm_readonly, READ ONLY txn, statement_timeout 5s → rows + chart spec
```

## Data model
`users, machines, documents, chunks(embedding vector(384)), incidents, work_orders(draft JSON), sensor_readings, predictions(top_factors JSON), alerts, audit_logs, llm_traces`

## Design decisions (and what you'd say in an interview)
| Decision | Why | Trade-off |
|---|---|---|
| pgvector instead of Pinecone/Qdrant | One DB for SQL plus vectors, transactions, joins with machine filters, one less service | At very large scale (tens of millions of vectors) a dedicated vector DB can be faster |
| Hybrid search | Fault codes and part numbers need exact match, while symptoms need semantic match | Two indexes to maintain |
| RRF instead of weighted sum | BM25 and cosine scores are on different scales, and RRF only uses ranks | Ignores how big the score gap is |
| Offline mode | Tests and CI are free and deterministic, and the demo works without a key | Weaker semantics than a real LLM |
| BackgroundTasks for ingestion | Simple. A 30 MB PDF takes only seconds | Not durable, so move to a Redis queue worker at scale |
| XGBoost + TreeSHAP | Strong on tabular data, and exact SHAP comes built in (no extra `shap` dependency) | Less useful once sensor time-series get long (then use windowed features or sequence models) |
| Threshold tuned on validation set | The default 0.5 is wrong for imbalanced data | Must be re-tuned when the data distribution drifts |
