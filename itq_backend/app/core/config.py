"""
app/core/config.py
Carga la configuración desde el archivo .env usando pydantic-settings.
"""
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    # Metadatos de la aplicación
    APP_NAME: str = "ITQ Conecta API"
    APP_VERSION: str = "1.0.0"
    APP_DESCRIPTION: str = "Backend para el Sistema ITQ Conecta - Módulo Core y Graduación"

    # Celery (tareas asíncronas: notificaciones, correos, parsing de PDFs)
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"

    # CORS: orígenes permitidos separados por comas. "*" no se acepta
    # (con allow_credentials=True es inválido e inseguro).
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173"

    # Correo institucional (SMTP). Sin SMTP_HOST los correos se registran en log y no se envían.
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM: str = "no-reply@itq.edu.ec"
    SMTP_STARTTLS: bool = True
    PAYMENT_RECEIPT_DIR: Path = Path(__file__).resolve().parents[2] / "storage" / "payment_receipts"

    @field_validator("CORS_ORIGINS")
    @classmethod
    def _sin_comodin(cls, v: str) -> str:
        if "*" in [o.strip() for o in v.split(",")]:
            raise ValueError('CORS_ORIGINS no puede contener "*"; liste los orígenes explícitamente.')
        return v

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
