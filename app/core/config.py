from typing import List, Union
from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Civic Issue Spatial Routing System"
    VERSION: str = "0.1.0"
    API_V1_STR: str = "/api/v1"
    DEBUG: bool = True

    # CORS Settings
    BACKEND_CORS_ORIGINS: List[Union[str, AnyHttpUrl]] = ["*"]

    # Database Settings
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "civic_admin"
    POSTGRES_PASSWORD: str = "civic_password123"
    POSTGRES_DB: str = "civic_routing_db"
    DATABASE_URL: str = (
        "postgresql+asyncpg://civic_admin:civic_password123@localhost:5432/civic_routing_db"
    )

    # OpenRouter LLM Settings
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_MODEL: str = "meta-llama/llama-3.3-70b-instruct:free"

    # Spatial Routing Settings
    DEFAULT_SEARCH_RADIUS_KM: float = 15.0
    MAX_SEARCH_RADIUS_KM: float = 50.0
    GEO_SRID: int = 4326

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
