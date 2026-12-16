import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import analytics, auth, documents, incidents, machines
from app.core.config import get_settings
from app.db import models  # noqa: F401  (tables register)
from app.db.session import Base, engine
from app.llm import client as llm

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Dev/SQLite convenience. On Postgres, Alembic migrations create the tables.
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(engine)
    if settings.jwt_secret.startswith("change-me") and settings.env != "dev":
        raise RuntimeError("Set JWT_SECRET in .env for non-dev environments")
    yield


app = FastAPI(lifespan=lifespan, title="FactoryMind API", version="1.0.0",
              description="AI Maintenance Copilot + Analytics Platform")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, documents.router, incidents.router, machines.router, analytics.router):
    app.include_router(r)


@app.get("/health")
def health():
    return {"status": "ok", "llm_provider": settings.llm_provider, "llm_available": llm.available(),
            "embedding_provider": settings.embedding_provider, "db": engine.dialect.name}
