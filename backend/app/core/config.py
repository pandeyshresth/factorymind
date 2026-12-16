"""App settings. Everything comes from .env; never write secrets in code."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), env_file_encoding="utf-8", extra="ignore")

    app_name: str = "FactoryMind"
    env: str = "dev"

    # Database: Postgres+pgvector in docker, SQLite for quick local/tests
    database_url: str = "sqlite:///./factorymind.db"
    # Separate read-only connection for Ask-your-data (a read-only role on Postgres)
    readonly_database_url: str | None = None

    # Auth
    jwt_secret: str = "change-me-in-env-dev-only-secret-0123456789"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 8

    # LLM: "offline" (no key needed), "anthropic" or "openai"
    llm_provider: str = "offline"
    llm_model: str = ""
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    llm_timeout_s: float = 30.0

    # Embeddings: "hashing" (offline, deterministic) or "openai"
    embedding_provider: str = "hashing"
    embedding_dim: int = 384
    openai_embedding_model: str = "text-embedding-3-small"

    # RAG
    chunk_size: int = 800  # characters
    chunk_overlap: int = 150
    top_k: int = 5
    # If the best chunk scores below this, answer "I don't know"
    min_relevance: float = 0.12
    # Share of question words the best chunk must cover (tuned on evals/questions_dev.jsonl)
    min_overlap: float = 0.5
    min_overlap_with_vector: float = 0.25

    # Ask-your-data guardrails
    sql_row_limit: int = 200
    sql_timeout_ms: int = 5000

    # ML
    model_dir: str = "../ml/artifacts"
    risk_alert_threshold: float = 0.6

    upload_dir: str = "./uploads"
    cors_origins: str = "http://localhost:5173,http://localhost:3000"


@lru_cache
def get_settings() -> Settings:
    return Settings()
