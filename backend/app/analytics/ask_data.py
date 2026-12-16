"""Ask-your-data: natural language -> SAFE SQL -> rows + chart spec.

Guardrails (master plan section 8):
1. Exactly one SELECT statement (parsed and checked with sqlglot).
2. Allowed tables only (users, audit_logs, chunks and llm_traces are never allowed).
3. Dangerous functions block (pg_sleep, pg_read_file, dblink, ...).
4. A LIMIT is always applied (sql_row_limit).
5. Read-only execution: on Postgres a read-only role + READ ONLY transaction + statement_timeout;
   on SQLite PRAGMA query_only.
"""
import re
import time
from decimal import Decimal

import sqlglot
from sqlalchemy import create_engine, text
from sqlglot import exp

from app.core.config import get_settings
from app.db.session import engine as main_engine
from app.llm import client as llm

ALLOWED_TABLES = {"machines", "incidents", "work_orders", "sensor_readings", "predictions", "alerts"}
BLOCKED_FUNCS = re.compile(r"\b(pg_sleep|pg_read_file|pg_ls_dir|lo_import|lo_export|dblink|copy|"
                           r"load_extension|readfile|writefile|set_config|current_setting)\b", re.I)

SCHEMA_DOC = """Tables (read-only):
machines(id, name, type, location, commissioned_at)
incidents(id, machine_id -> machines.id, fault_code, description, reported_by, source, started_at, resolved_at, resolution)
work_orders(id, incident_id -> incidents.id, created_at, updated_at, approved_by,
            status in ['pending_approval','approved','in_progress','done','rejected'])
sensor_readings(id, machine_id, ts, product_type, air_temp, process_temp, rpm, torque, tool_wear)
predictions(id, machine_id, ts, risk, model_version)
alerts(id, machine_id, ts, kind, message, acknowledged)"""


class UnsafeSQL(ValueError):
    pass


def _dialect() -> str:
    return "postgres" if main_engine.dialect.name == "postgresql" else "sqlite"


def minutes_expr(a: str, b: str) -> str:
    if _dialect() == "postgres":
        return f"EXTRACT(EPOCH FROM ({b} - {a})) / 60.0"
    return f"(julianday({b}) - julianday({a})) * 1440.0"


def month_expr(col: str) -> str:
    return f"to_char({col}, 'YYYY-MM')" if _dialect() == "postgres" else f"strftime('%Y-%m', {col})"


def days_ago_expr(n: int) -> str:
    return f"NOW() - INTERVAL '{int(n)} days'" if _dialect() == "postgres" else f"datetime('now', '-{int(n)} days')"


def validate_sql(sql: str) -> str:
    s = get_settings()
    if BLOCKED_FUNCS.search(sql):
        raise UnsafeSQL("Blocked function used")
    try:
        statements = sqlglot.parse(sql, read=_dialect())
    except sqlglot.errors.ParseError as e:
        raise UnsafeSQL(f"Could not parse SQL: {e}") from e
    statements = [st for st in statements if st is not None]
    if len(statements) != 1:
        raise UnsafeSQL("Exactly one statement allowed")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise UnsafeSQL("Only SELECT queries are allowed")
    for bad in (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter, exp.Command):
        if tree.find(bad):
            raise UnsafeSQL(f"{bad.__name__} not allowed")
    cte_names = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for t in tree.find_all(exp.Table):
        name = t.name.lower()
        if name in cte_names:
            continue
        if t.args.get("db") or name not in ALLOWED_TABLES:
            raise UnsafeSQL(f"Table '{t.sql()}' is not allowed")
    # Enforce the LIMIT (or lower it)
    limit = tree.args.get("limit")
    if limit is None or not isinstance(limit.expression, exp.Literal) or int(limit.expression.this) > s.sql_row_limit:
        tree = tree.limit(s.sql_row_limit)
    return tree.sql(dialect=_dialect())


def _ro_engine():
    s = get_settings()
    return create_engine(s.readonly_database_url) if s.readonly_database_url else main_engine


def run_readonly(sql: str) -> tuple[list[str], list[list]]:
    s = get_settings()
    eng = _ro_engine()
    with eng.connect() as conn:
        if eng.dialect.name == "postgresql":
            conn.execute(text("SET TRANSACTION READ ONLY"))
            conn.execute(text(f"SET LOCAL statement_timeout = {int(s.sql_timeout_ms)}"))
        else:
            conn.exec_driver_sql("PRAGMA query_only = ON")
        try:
            res = conn.execute(text(sql))
            cols = list(res.keys())
            rows = [[_jsonable(v) for v in r] for r in res.fetchall()]
        finally:
            if eng.dialect.name != "postgresql":
                conn.exec_driver_sql("PRAGMA query_only = OFF")
            conn.rollback()
    return cols, rows


def _jsonable(v):
    if isinstance(v, Decimal):
        v = float(v)
    if hasattr(v, "isoformat"):
        return v.isoformat()
    if isinstance(v, float):
        return round(v, 3)
    return v


def _rule_based(q: str) -> dict | None:
    """Templates for common questions, used in offline mode."""
    ql = q.lower()
    n = int(m.group(1)) if (m := re.search(r"\b(?:top|last|past)\s+(\d{1,3})\b", ql)) else None
    days = int(m.group(1)) if (m := re.search(r"(\d{1,3})\s*(?:days|din)", ql)) else 90
    dt = minutes_expr("i.started_at", "i.resolved_at")
    where_days = f"i.started_at >= {days_ago_expr(days)}"
    if "downtime" in ql and ("machine" in ql or "top" in ql):
        return {"sql": f"SELECT m.name AS machine, ROUND(SUM({dt}) / 60.0, 1) AS downtime_hours "
                       f"FROM incidents i JOIN machines m ON m.id = i.machine_id "
                       f"WHERE i.resolved_at IS NOT NULL AND {where_days} "
                       f"GROUP BY m.name ORDER BY downtime_hours DESC LIMIT {n or 10}",
                "chart": {"type": "bar", "x": "machine", "y": "downtime_hours"},
                "explanation": f"Machines ranked by total repair downtime in the last {days} days."}
    if "mttr" in ql or "repair time" in ql:
        return {"sql": f"SELECT m.name AS machine, ROUND(AVG({dt}) / 60.0, 2) AS mttr_hours, COUNT(*) AS repairs "
                       f"FROM incidents i JOIN machines m ON m.id = i.machine_id "
                       f"WHERE i.resolved_at IS NOT NULL AND {where_days} GROUP BY m.name ORDER BY mttr_hours DESC",
                "chart": {"type": "bar", "x": "machine", "y": "mttr_hours"},
                "explanation": "Mean time to repair per machine (avg of resolved_at - started_at)."}
    if "fault" in ql or "common" in ql or "pareto" in ql:
        return {"sql": f"SELECT i.fault_code, COUNT(*) AS incidents FROM incidents i WHERE {where_days} "
                       f"GROUP BY i.fault_code ORDER BY incidents DESC LIMIT {n or 10}",
                "chart": {"type": "bar", "x": "fault_code", "y": "incidents"},
                "explanation": "Most frequent fault codes."}
    if ("month" in ql or "trend" in ql or "mahine" in ql) and "incident" in ql:
        return {"sql": f"SELECT {month_expr('i.started_at')} AS month, COUNT(*) AS incidents FROM incidents i "
                       f"GROUP BY month ORDER BY month",
                "chart": {"type": "line", "x": "month", "y": "incidents"},
                "explanation": "Incidents per month."}
    if "work order" in ql or "work_order" in ql or "pending" in ql:
        return {"sql": "SELECT status, COUNT(*) AS work_orders FROM work_orders GROUP BY status ORDER BY work_orders DESC",
                "chart": {"type": "bar", "x": "status", "y": "work_orders"},
                "explanation": "Work orders by status."}
    if "risk" in ql:
        return {"sql": "SELECT m.name AS machine, ROUND(MAX(p.risk), 3) AS max_risk FROM predictions p "
                       "JOIN machines m ON m.id = p.machine_id GROUP BY m.name ORDER BY max_risk DESC LIMIT 10",
                "chart": {"type": "bar", "x": "machine", "y": "max_risk"},
                "explanation": "Highest predicted failure risk per machine."}
    if "incident" in ql and ("count" in ql or "kitne" in ql or "how many" in ql):
        return {"sql": f"SELECT m.name AS machine, COUNT(*) AS incidents FROM incidents i "
                       f"JOIN machines m ON m.id = i.machine_id WHERE {where_days} GROUP BY m.name ORDER BY incidents DESC",
                "chart": {"type": "bar", "x": "machine", "y": "incidents"},
                "explanation": f"Incident count per machine, last {days} days."}
    return None


def ask(question: str) -> dict:
    t0 = time.perf_counter()
    plan, mode = None, "rule"
    if llm.available():
        try:
            plan = llm.complete_json(
                f"You translate questions into ONE {_dialect()} SELECT query.\n{SCHEMA_DOC}\n"
                "Never touch other tables. Use clear column aliases. Return JSON: "
                '{"sql": str, "chart": {"type": "bar|line|table", "x": str, "y": str}, "explanation": str}',
                question, kind="text_to_sql")
            mode = "llm"
        except llm.LLMError:
            plan = None
    if plan is None:
        plan = _rule_based(question)
    if plan is None or not plan.get("sql"):
        return {"ok": False, "error": "Could not understand this question. Try: 'top 5 machines by downtime', "
                                      "'most common faults', 'MTTR by machine', 'incidents per month'.", "mode": mode}
    try:
        safe_sql = validate_sql(plan["sql"])
        cols, rows = run_readonly(safe_sql)
    except UnsafeSQL as e:
        return {"ok": False, "error": f"Query blocked by safety check: {e}", "sql": plan["sql"], "mode": mode}
    except Exception as e:  # DB error / timeout
        return {"ok": False, "error": f"Query failed: {str(e)[:200]}", "sql": plan["sql"], "mode": mode}
    return {"ok": True, "sql": safe_sql, "columns": cols, "rows": rows, "chart": plan.get("chart"),
            "explanation": plan.get("explanation", ""), "mode": mode,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}
