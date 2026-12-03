from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./research_paper.db"
    cors_origins: str = "http://localhost:5173"
    proctoring_warning_threshold: int = Field(default=3, ge=1, le=20)
    proctoring_event_cooldown_seconds: int = Field(default=15, ge=0, le=3600)
    proctoring_no_face_duration_seconds: int = Field(default=10, ge=1, le=300)
    sentence_transformer_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    resume_ocr_enabled: bool = True
    resume_ocr_max_pages: int = Field(default=20, ge=1, le=100)
    resume_ocr_dpi: int = Field(default=200, ge=100, le=400)
    data_retention_days: int = Field(default=365, ge=1, le=3650)
    resume_text_retention_days: int = Field(default=180, ge=1, le=3650)
    auth_enabled: bool = False
    auth_jwt_secret: str = ""
    auth_jwt_algorithm: str = "HS256"
    auth_access_token_minutes: int = Field(default=60, ge=5, le=1440)
    bootstrap_admin_email: str = ""
    bootstrap_admin_password: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
