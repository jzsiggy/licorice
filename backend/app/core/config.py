from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, loaded from environment / .env."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    env: str = "development"
    database_url: str = "postgresql+psycopg://licorice:licorice@localhost:5432/licorice"
    redis_url: str = "redis://localhost:6379/0"
    frontend_origin: str = "http://localhost:5173"
    # Run Celery tasks inline (synchronously) instead of via a worker. Convenient
    # for local dev / the PoC; set false in prod and run a real worker.
    celery_eager: bool = True

    # Object storage
    s3_endpoint_url: str = "http://localhost:9000"
    s3_public_endpoint_url: str = "http://localhost:9000"
    s3_region: str = "us-east-1"
    # Blank by default so prod uses the ECS task role (boto3's default chain);
    # local dev sets these to minioadmin via .env (see .env.example).
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "licorice-documents"

    # Auth (Clerk)
    clerk_secret_key: str = ""
    clerk_publishable_key: str = ""
    clerk_jwks_url: str = ""
    clerk_issuer: str = ""

    # LLM
    anthropic_api_key: str = ""
    voyage_api_key: str = ""

    # Email (Resend) — used from Phase 1
    resend_api_key: str = ""
    resend_webhook_secret: str = ""
    # Domain that deal inbox addresses are generated on. Must match the domain
    # you've configured for receiving in Resend.
    inbound_email_domain: str = "deals.licorice.ai"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
