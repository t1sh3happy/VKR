from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
from functools import lru_cache

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    telegram_bot_token: str = Field(..., description="Токен Telegram-бота")

    database_url: str = Field(
        default="sqlite+aiosqlite:///./data/db/feedback.db",
        description="URL подключения к БД",
    )

    jwt_secret_key: str = Field(..., description="Секрет для JWT")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    anonymization_secret: str = Field(..., description="Секрет для SHA-256 анонимности")

    dashboard_token: str = Field(
        default="",
        description="Токен для доступа к дашборду. Если пустой — дашборд открыт.",
    )

    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False

    rubert_model: str = "cointegrated/rubert-tiny2-cedr-emotion-detection"
    anomaly_score_threshold: float = 1.0
    anomaly_negative_threshold: float = 0.40

    log_level: str = "INFO"

@lru_cache
def get_settings() -> Settings:
    return Settings()
