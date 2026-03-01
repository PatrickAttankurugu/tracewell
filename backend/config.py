from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "SENTINEL"
    DATABASE_URL: str = "postgresql+asyncpg://sentinel:sentinel@db:5432/sentinel"
    REDIS_URL: str = "redis://redis:6379/0"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"
    SECRET_KEY: str = "change-me-in-production"
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]
    LOG_LEVEL: str = "INFO"

    class Config:
        env_file = ".env"


settings = Settings()
