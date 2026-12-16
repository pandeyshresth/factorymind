# Demo script (2-3 minutes)

**Setup before recording:** `docker compose up`, log in as supervisor in one browser tab and as technician in another (incognito). Keep `python scripts/simulate_sensors.py --degrade CNC-03 --interval 2` ready to run in a terminal.

| Time | Screen | Say |
|---|---|---|
| 0:00 | Title | "When a machine breaks down, technicians lose time searching through manuals and old records. FactoryMind gives them the answer with its source, and turns the fix into an approved work order." |
| 0:15 | Terminal → Dashboard | Start the simulator. "CNC-03's sensor stream is simulated. Watch its risk go up." Open an alert: "Risk is 98%, and SHAP says it's because of tool wear × torque, which means overstrain." |
| 0:45 | Technician → Copilot | Ask "E-217 spindle overload, what should I do?", then the Hinglish "machine garam ho rahi hai" (it is understood as overheating). Open the citation: "VM-500 manual, page 2, section 4. Every claim has a source." Then ask "capital of France?": "It refuses. It doesn't make things up." |
| 1:15 | Dashboard → Create work order | "The agent checked past repairs, searched the manual and drafted this." Point out the steps, parts and safety warning. "It can't do anything on its own. The status is pending approval." |
| 1:35 | Supervisor approves → technician marks done | "Only after approval. The resolution goes into history, so the next diagnosis is better." |
| 1:55 | Dashboard KPIs + Ask your data | Ask "Top 5 machines by downtime" and show the SQL: "It runs read-only, on allowed tables only. I have tests that try DROP TABLE and reading the users table." |
| 2:20 | README eval table | "Retrieval hit rate is X%, refusal accuracy is Y%, model recall is Z, all measured. One failure I fixed: pgvector distance didn't work on my custom column type, and only the Postgres CI run caught it." |
| 2:45 | End | GitHub link + live link |

**Golden rule:** say only the numbers you actually measured yourself.
