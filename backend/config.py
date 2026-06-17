import json

from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "SENTINEL"
    DATABASE_URL: str = "postgresql+asyncpg://sentinel:sentinel@db:5432/sentinel"
    REDIS_URL: str = "redis://redis:6379/0"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    SECRET_KEY: str = "change-me-in-production"
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]
    LOG_LEVEL: str = "INFO"
    # Hours a SAR has to be filed after detection (NFIU practice). Used to set deadlines.
    SAR_FILING_WINDOW_HOURS: int = 72
    # LLM resilience: cap concurrent Gemini calls (keeps parallel agents under the
    # per-minute rate limit) and retry transient 429/503 with backoff.
    LLM_MAX_CONCURRENCY: int = 2
    LLM_MAX_RETRIES: int = 4

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors(cls, v):
        """Accept a JSON array, a comma-separated string, or a list from the env."""
        if isinstance(v, str):
            v = v.strip()
            if not v:
                return ["http://localhost:3000"]
            if v.startswith("["):
                try:
                    return json.loads(v)
                except json.JSONDecodeError:
                    pass
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    class Config:
        env_file = ".env"
        extra = "ignore"  # tolerate frontend-oriented vars (e.g. NEXT_PUBLIC_*) in a shared .env


settings = Settings()
