from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics import ask_data, metrics
from app.api.schemas import AskIn
from app.core.deps import audit, require_role
from app.db.models import LLMTrace, User
from app.db.session import get_db

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/downtime")
def downtime(days: int = Query(90, ge=1, le=730), bucket: str = Query("week", pattern="^(day|week)$"),
             db: Session = Depends(get_db), _: User = Depends(require_role("supervisor"))):
    rel = metrics.reliability(db, days)
    return {**rel, "series": metrics.downtime_series(db, days, bucket), "pareto": metrics.pareto(db, days)}


@router.get("/pareto")
def pareto(days: int = Query(90, ge=1, le=730), db: Session = Depends(get_db),
           _: User = Depends(require_role("supervisor"))):
    return metrics.pareto(db, days)


@router.post("/ask")
def ask(body: AskIn, db: Session = Depends(get_db), user: User = Depends(require_role("supervisor"))):
    res = ask_data.ask(body.question)
    audit(db, user, "ask_data", question=body.question, ok=res["ok"], sql=res.get("sql"))
    db.commit()
    return res


@router.get("/llm-usage")
def llm_usage(db: Session = Depends(get_db), _: User = Depends(require_role("admin"))):
    rows = db.execute(select(LLMTrace.kind, func.count(), func.avg(LLMTrace.latency_ms), func.sum(LLMTrace.cost_usd))
                      .group_by(LLMTrace.kind)).all()
    return [{"kind": k, "calls": c, "avg_latency_ms": round(lat or 0, 1), "cost_usd": round(cost or 0, 4)}
            for k, c, lat, cost in rows]
