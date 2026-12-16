import json

from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "Tracewell"
    DATABASE_URL: str = "postgresql+asyncpg://tracewell:tracewell@db:5432/tracewell"
    REDIS_URL: str = "redis://redis:6379/0"
    # Which model runs the six investigation agents: "anthropic" (default), "gemini" or
    # "none". When the selected provider has no API key, the agents use their
    # deterministic fallbacks.
    LLM_PROVIDER: str = "anthropic"
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-5-5"
    # output_config.effort: low | medium | high | xhigh | max. Empty = model default.
    ANTHROPIC_EFFORT: str = "medium"
    ANTHROPIC_MAX_TOKENS: int = 16000
    # Server-side refusal fallback (beta). On a policy decline the API re-runs the
    # request on a fallback model inside the same call.
    ANTHROPIC_FALLBACKS: bool = True
    # Gemini stays available for the agents (LLM_PROVIDER=gemini) and still powers the
    # Copilot and the precedent-matching embeddings when GEMINI_API_KEY is set.
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    SECRET_KEY: str = "change-me-in-production"
    # Token for admin endpoints (X-Admin-Token header), such as POST /api/v1/seed.
    # Empty disables those endpoints.
    ADMIN_TOKEN: str = ""
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]
    LOG_LEVEL: str = "INFO"
    # Hours a SAR has to be filed after detection (NFIU practice). Used to set deadlines.
    SAR_FILING_WINDOW_HOURS: int = 72
    # LLM resilience: cap concurrent model calls (keeps parallel agents under the
    # per-minute rate limit) and retry transient 429/5xx with backoff.
    LLM_MAX_CONCURRENCY: int = 2
    LLM_MAX_RETRIES: int = 4
    # Public demo protection for endpoints that can trigger model calls (new alert,
    # re-run, SAR draft, Copilot). Per client IP: at most LLM_RATE_LIMIT_PER_IP requests
    # per LLM_RATE_LIMIT_WINDOW_SECONDS. Across all clients: at most LLM_DAILY_CAP
    # requests per UTC day. 0 disables a limit. Counters live in process memory (the
    # API runs as one uvicorn process). Set TRUST_PROXY_HEADERS only behind a proxy
    # that overwrites X-Forwarded-For (Caddy in deploy/ does).
    LLM_RATE_LIMIT_PER_IP: int = 5
    LLM_RATE_LIMIT_WINDOW_SECONDS: int = 3600
    LLM_DAILY_CAP: int = 200
    TRUST_PROXY_HEADERS: bool = False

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
