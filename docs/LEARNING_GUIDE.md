# Learning guide: har part ko khud explain kar sako

Master plan ka goal: *"Har part itna samajhna ki interview me bina ruke explain kar sakun."*
Is guide me bataya gaya hai ki kis order me code padhna hai, kya experiment karke dekhna hai, aur interview me kya bolna hai.

> Ye code ek starting point hai. Har week ek part padho, use todo, wapas banao, aur apne numbers measure karo. Interview me wahi bolo jo tumne khud kiya aur measure kiya.

---

## Week-by-week reading order (roadmap ke saath)

| Weeks | Padho | Khud karo |
|---|---|---|
| 1-2 | `core/config.py`, `core/security.py`, `core/deps.py`, `api/auth.py`, `tests/test_auth.py` | Ek naya role `viewer` add karo jo sirf dashboard dekh sake. Test likho. |
| 3-5 | `rag/chunking.py` → `embeddings.py` → `ingest.py` → `retrieve.py` → `answer.py` | `chunk_size` 400/800/1200 karke eval chalao aur table banao |
| 6 | `evals/run_eval.py`, `questions.jsonl` | 30 naye sawal likho jaise asli technician poochega (Hinglish bhi) |
| 7-9 | `agents/maintenance_agent.py`, `api/incidents.py`, `tests/test_workflow.py` | Graph me conditional edge daalo: manual refuse kare to `escalate` node |
| 10-11 | `web/src/` (api.ts → auth.tsx → main.tsx → pages) | Work orders page pe "assigned to me" filter banao |
| 12-13 | `analytics/metrics.py`, `test_mttr_mtbf_by_hand` | 3 incidents ka MTTR/MTBF kaagaz pe nikalo, phir test se match karo |
| 14-15 | `ml/features.py` → `train.py` → `predict.py`, `analytics/alerts.py` | Real AI4I data pe train karo, confusion matrix samjho |
| 16-17 | `mobile/lib/` | `flutter create .`, app chalao, phone se incident banao |
| 18 | `analytics/ask_data.py`, `test_unsafe_sql_blocked` | 5 attack queries socho jo validator tod sakein, test likho |
| 19 | `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`, `migrations/` | Render/Railway pe deploy karo, live link README me daalo |
| 20 | README, demo video | Ek naya dost sirf README padh ke setup kar le, tab done |

---

## Core concepts (simple bhasha me)

### RAG (Retrieval-Augmented Generation)
LLM ko pehle se manual yaad nahi hota. Hum sawal ke hisaab se manual ke sahi tukde (chunks) dhundte hain aur LLM ko bolte hain "sirf inme se jawab do, aur [n] se source batao". Isse 3 fayde hote hain: jawab fresh data pe hota hai, source verify ho sakta hai, aur model ko retrain nahi karna padta.

**RAG vs fine-tuning:** Jab knowledge badalta rehta ho (naye manuals aate rahein) aur citation chahiye, tab RAG. Jab model ka *style/format/behaviour* sikhana ho (jaise hamesha JSON me reply), ya domain ki bhasha sikhani ho, tab fine-tuning. Aksar dono saath chalte hain. Fine-tuning se facts reliably "yaad" nahi hote aur source bhi nahi milta.

### Chunk size kaise chuna?
Manual ka ek troubleshooting section aam taur pe 500-1500 characters ka hota hai. Chunk agar chhota ho to "Symptom" ek chunk me aur "Steps" doosre me chale jaate hain. Agar bada ho to retrieval me irrelevant text aata hai aur tokens kharch hote hain. Isliye 800 chars + 150 overlap se shuru kiya, chunk ko section heading pe todte hain (section-aware), aur **eval set pe hit-rate dekh ke tune** karte hain. *Interview line:* "Maine 400/800/1200 try kiya, 800 pe hit@3 X% tha, aur ye mere measured numbers hain."

### Hallucination kaise pakdi?
1. **Relevance gate:** retrieval weak ho to LLM ko call hi nahi karte, seedha "mujhe nahi pata" bolte hain.
2. **Prompt contract:** model ko bola jaata hai ki sirf excerpts se jawab de aur na mile to `I_DONT_KNOW` likhe.
3. **Citation check:** jo [n] answer me nahi hai wo source hata dete hain. Answer bina citation ke aaye to suspicious hai.
4. **Eval:** faithfulness metric (answer ke bullets cited chunk me grounded hain ya nahi) aur refusal accuracy out-of-scope sawalon pe.
5. Upgrade: Ragas ya LLM-as-judge se faithfulness score nikalna.

### Hybrid search + RRF
Vector search *meaning* pakadta hai ("machine garam" ≈ "overheat"). BM25 *exact words* pakadta hai ("E-217", "VM-CF-20"). RRF dono ranked lists ko jodta hai: `1/(60+rank)`. Isme scores ko normalise nahi karna padta kyunki sirf rank use hoti hai.

### pgvector kyu, alag vector DB kyu nahi?
Data already Postgres me hai (machines, incidents). Ek hi query me vector search + `machine_type` filter + join ho jaata hai, transactions milte hain, backup ek hi jagah hota hai, aur ek service kam chalani padti hai. Lakhon chunks tak HNSW index kaafi fast hai. Crores of vectors ya bahut high QPS pe Qdrant/Pinecone sochna padega.

### Accuracy imbalanced data me dhokha kyu deti hai?
Is data me 96.2% rows "no failure" hain. Jo model hamesha "no failure" bole uski accuracy 96.2% aayegi, lekin wo ek bhi failure nahi pakdega. Isliye **recall** (kitne asli failures pakde), **precision** (kitne alerts sahi the) aur **PR-AUC** report karte hain. Threshold bhi validation set pe tune karte hain (best F1), 0.5 default nahi lete. Business me sawal ye hai: ek missed failure (downtime) mehenga hai ya ek false alarm (technician ka time)? Threshold usi trade-off se aata hai.

### Data leakage (TWF/HDF/PWF/OSF/RNF)
Ye columns failure ka *type* batate hain, yaani answer khud hi. Inhe input bana diya to model ~100% score karega lekin production me kaam nahi karega, kyunki real time pe ye values pata hi nahi hoti. `features.py` me `assert` laga hai jo inhe features me aane nahi deta.

### SHAP
Har prediction ke liye ye batata hai ki har feature ne risk kitna badhaya ya ghataya. XGBoost me TreeSHAP built-in hai (`pred_contribs=True`), isliye alag library ki zaroorat nahi padi. Dashboard pe "Tool wear × torque (overstrain)" isi se aata hai, aur supervisor ko model pe bharosa isi wajah se hota hai.

### MTTR / MTBF
- MTTR = total repair time / repairs. Example: 1h + 3h repair → 2h.
- MTBF = total uptime / failures. Example: 10 din = 240h, downtime 4h → (240−4)/2 = 118h.
- Availability = uptime / total time = 236/240 = 98.3%.
Ye exact example `test_mttr_mtbf_by_hand` me hai.

### Human-in-the-loop agent
Agent ke paas koi "execute" tool hai hi nahi. Wo sirf draft banata hai, aur status machine (`pending_approval → approved → in_progress → done`) server pe enforce hoti hai. UI chhupa dena kaafi nahi hai: API khud technician ko 403/409 deti hai.

### Text-to-SQL safety (defense in depth)
LLM pe bharosa nahi kar sakte, isliye 3 parat hain: (1) sqlglot se parse karke check ki sirf SELECT ho aur allowed tables hon, (2) DB role `fm_readonly` jiske paas sirf 6 tables pe SELECT hai, (3) READ ONLY transaction + timeout + LIMIT. Ek parat fail ho to doosri bacha leti hai.

---

## Interview sawal: jawab ka dhaancha
| Sawal | Bolne ka structure |
|---|---|
| RAG kya hai, fine-tuning se kab behtar? | Upar wala section. Phir apna example do: "manuals badalte hain + citation chahiye → RAG" |
| Chunk size kaise chuna? | Section-aware 800/150 → apni eval table → trade-off |
| Hallucination kaise pakdi? | 5 parat: gate, prompt contract, citation filter, eval, refusal test |
| pgvector kyu? | Ek DB, filters+joins, HNSW, ops simple. Kab badloge, ye bhi batao |
| Accuracy dhokha kyu? | 96.2% baseline example → recall/PR-AUC → threshold trade-off |
| 10x users aaye to? | Ingestion Redis queue pe; API ke multiple workers (stateless JWT); BM25 cache ki jagah Postgres full-text (tsvector); embeddings cache; LLM responses ke liye semantic cache; read replica analytics ke liye; rate limiting; Langfuse se cost per tenant |
| Sabse mushkil bug? | **Apna asli bug batao.** Example jo build me aaya: pgvector `cosine_distance` custom TypeDecorator pe kaam nahi karta tha, sirf Postgres tests ne pakda. Fix: `<=>` operator + typed bindparam. Isliye CI dono DBs pe chalta hai |

## Mentor se poochne wale sawal
- Meri team aur project kya hoga?
- Joining se pehle kya padhun?
- Team ka tech stack aur code review process kya hai?
- Intern se pehle mahine me kya expect karte hain?
