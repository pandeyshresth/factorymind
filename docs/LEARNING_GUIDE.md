# Learning guide: be able to explain every part yourself

Goal of the project: *"Understand every part well enough to explain it in an interview without stopping."*
This guide tells you in which order to read the code, which experiments to run, and what to say in an interview or viva.

> This code is a starting point. Read one part a week, break it, rebuild it, and measure your own numbers. In an interview, only talk about what you did and measured yourself.

---

## Week-by-week reading order

| Weeks | Read | Do it yourself |
|---|---|---|
| 1-2 | `core/config.py`, `core/security.py`, `core/deps.py`, `api/auth.py`, `tests/test_auth.py` | Add a new `viewer` role that can only see the dashboard. Write a test. |
| 3-5 | `rag/chunking.py` → `embeddings.py` → `ingest.py` → `query_normalize.py` → `retrieve.py` → `answer.py` | Run the eval with `chunk_size` 400/800/1200 and make a table |
| 6 | `evals/run_eval.py`, `questions*.jsonl` | Collect 30 questions from real technicians, worded the way they actually ask |
| 7-9 | `agents/maintenance_agent.py`, `api/incidents.py`, `tests/test_workflow.py` | Add a conditional edge to the graph: if the manual search refuses, go to an `escalate` node |
| 10-11 | `web/src/` (api.ts → auth.tsx → main.tsx → pages) | Add an "assigned to me" filter on the Work orders page |
| 12-13 | `analytics/metrics.py`, `test_mttr_mtbf_by_hand` | Work out MTTR/MTBF for 3 incidents on paper, then match it with the test |
| 14-15 | `ml/features.py` → `train.py` → `predict.py`, `analytics/alerts.py` | Train on the real AI4I data and understand the confusion matrix |
| 16-17 | `mobile/lib/` | `flutter create .`, run the app, create an incident from a phone |
| 18 | `analytics/ask_data.py`, `test_unsafe_sql_blocked` | Think of 5 attack queries that could break the validator and write tests |
| 19 | `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`, `migrations/` | Deploy to Render/Railway and put the live link in the README |
| 20 | README, demo video | Done when a friend can set it up using only the README |

---

## Core concepts in plain words

### RAG (Retrieval-Augmented Generation)
An LLM does not know your manuals. For each question we find the right pieces (chunks) of the manuals and tell the LLM "answer only from these, and cite the source with [n]". This gives 3 benefits: answers use fresh data, sources can be verified, and the model never needs retraining.

**RAG vs fine-tuning:** use RAG when the knowledge keeps changing (new manuals arrive) and you need citations. Use fine-tuning to teach the model a *style, format or behaviour* (for example, always reply in JSON) or domain language. They are often combined. Fine-tuning does not reliably "memorise" facts and gives no source.

### How was the chunk size chosen?
A troubleshooting section in a manual is usually 500-1500 characters. If chunks are too small, "Symptom" ends up in one chunk and "Steps" in another. If they are too big, retrieval brings in irrelevant text and wastes tokens. So we start with 800 chars + 150 overlap, split at section headings (section-aware), and **tune by watching the hit rate on the eval set**. *Interview line:* "I tried 400/800/1200; at 800 hit@3 was X%, and these are my measured numbers."

### How are hallucinations caught?
1. **Relevance gate:** if retrieval is weak, the LLM is not called at all and the answer is "I don't know".
2. **Prompt contract:** the model must answer only from the excerpts and write `I_DONT_KNOW` otherwise.
3. **Citation check:** sources not cited with [n] in the answer are dropped. An answer without citations is suspicious.
4. **Eval:** a faithfulness metric (are the answer's bullets grounded in the cited chunk?) and refusal accuracy on out-of-scope questions.
5. Upgrade: Ragas or LLM-as-judge faithfulness scores.

### Hybrid search + RRF
Vector search captures *meaning*. BM25 captures *exact words* ("E-217", "VM-CF-20"). RRF merges both ranked lists with `1/(60+rank)`. No score normalisation is needed because only ranks are used.

### Query normalization (the fix you can talk about)
Technicians on the shop floor often type informal questions that mix romanized Hindi words with English, while the manuals are written in formal English. Hashing embeddings and BM25 only match exact words, so on a set of 44 floor-style questions the system refused **52.6%** of valid questions, even though it had already found the right section.

The fix (`rag/query_normalize.py`):
1. Drop filler words that carry no search meaning.
2. Map informal words to the English terms the manuals use (for example, a word meaning "hot" expands to hot / overheat / heat).
3. In the refusal check, count coverage **per original word**, so a word expanded into several synonyms still counts as one word, and ignore machine names (the search is already filtered by machine type, so they prove nothing).

Method: the word list and rules were tuned only on a **separate dev set** (`questions_dev.jsonl`), and the held-out set (`questions_field.jsonl`) was measured once at the end. Result on the held-out set: false refusals 52.6% → 5.3%, top-1 71.1% → 92.1%. *Interview line:* "I found the failure with my own eval, fixed it, and proved the fix on data I did not tune on."

### Why pgvector and not a separate vector DB?
The data is already in Postgres (machines, incidents). One query can do vector search + a `machine_type` filter + a join, with transactions, one backup and one less service to run. The HNSW index is fast enough up to millions of chunks. At hundreds of millions of vectors or very high QPS, consider Qdrant/Pinecone.

### Why is accuracy misleading on imbalanced data?
In the AI4I data, 96.6% of rows are "no failure". A model that always says "no failure" gets 96.6% accuracy but never catches a single failure. So we report **recall** (how many real failures were caught), **precision** (how many alerts were right) and **PR-AUC**. The threshold is tuned on the validation set (best F1) instead of the 0.5 default. The business question is: is a missed failure (downtime) more expensive than a false alarm (technician time)? The threshold comes from that trade-off.

### Data leakage (TWF/HDF/PWF/OSF/RNF)
These columns give the *type* of failure, i.e. the answer itself. Using them as inputs makes the model score ~100% but fail in production, because these values are not known in real time. `features.py` has an `assert` that keeps them out of the features.

### SHAP
For each prediction, SHAP shows how much each feature pushed the risk up or down. XGBoost has TreeSHAP built in (`pred_contribs=True`), so no extra library is needed. The dashboard's "Tool wear × torque (overstrain)" comes from it, and it is why a supervisor can trust the model.

### MTTR / MTBF
- MTTR = total repair time / repairs. Example: 1h + 3h repairs → 2h.
- MTBF = total uptime / failures. Example: 10 days = 240h, downtime 4h → (240−4)/2 = 118h.
- Availability = uptime / total time = 236/240 = 98.3%.
This exact example is in `test_mttr_mtbf_by_hand`.

### Human-in-the-loop agent
The agent has no "execute" tool at all. It only drafts, and the status machine (`pending_approval → approved → in_progress → done`) is enforced on the server. Hiding buttons in the UI is not enough: the API itself returns 403/409 to a technician.

### Text-to-SQL safety (defense in depth)
The LLM cannot be trusted, so there are 3 layers: (1) sqlglot parses the query and checks it is a single SELECT on allowed tables, (2) the `fm_readonly` database role only has SELECT on 6 tables, (3) a READ ONLY transaction + timeout + LIMIT. If one layer fails, the next one still protects the data.

---

## Interview questions: how to structure the answer
| Question | Structure |
|---|---|
| What is RAG, and when is it better than fine-tuning? | The section above, then your example: "manuals change + citations needed → RAG" |
| How did you choose the chunk size? | Section-aware 800/150 → your eval table → trade-off |
| How do you catch hallucinations? | 5 layers: gate, prompt contract, citation filter, eval, refusal test |
| How did you handle informal or mixed-language questions? | Problem found by eval (52.6% false refusals) → query normalization → dev/test split → 5.3% |
| Why pgvector? | One DB, filters + joins, HNSW, simple ops. Also say when you would switch |
| Why is accuracy misleading? | 96.6% baseline example → recall/PR-AUC → threshold trade-off |
| What if you had 10x users? | Ingestion on a Redis queue; several API workers (stateless JWT); Postgres full-text (tsvector) instead of the BM25 cache; embedding cache; semantic cache for LLM answers; a read replica for analytics; rate limiting; Langfuse for cost per tenant |
| What was the hardest bug? | **Tell your own real bug.** An example from this build: pgvector `cosine_distance` did not work on a custom TypeDecorator, and only the Postgres tests caught it. Fix: the `<=>` operator with a typed bindparam. That is why CI runs on both databases |

## Questions to ask a mentor or interviewer
- What will my team and project be?
- What should I study before joining?
- What is the team's tech stack and code review process?
- What do you expect from an intern in the first month?
