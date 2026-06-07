from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "LedgerOne"
    API_V1_STR: str = "/api/v1"

    # Auth
    SECRET_KEY: str = "dev-secret-change-me-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    # Storage: when set, use Postgres (PgRepo); otherwise fall back to JSON files.
    # Note: URL-encode special chars in the password (e.g. '@' -> '%40').
    DATABASE_URL: str | None = None

    # Bunny.net storage for receipt uploads. Leave key/zone blank to fall back to
    # local disk (served at /uploads).
    BUNNY_API_KEY: str = ""
    BUNNY_STORAGE_ZONE: str = ""
    BUNNY_REGION: str = ""  # "" => storage.bunnycdn.com; else "de" | "ny" | "sg" | ...
    BUNNY_CDN_URL: str = ""  # public pull-zone base, e.g. https://brainxlearning.b-cdn.net
    RECEIPTS_PREFIX: str = "brainx_accounts"  # folder inside the storage zone

    # Local fallback when Bunny is not configured (served at /uploads).
    UPLOAD_DIR: str = "uploads"

    # OCR (PaddleOCR). When false, uploads still work — just no auto-fill.
    OCR_ENABLED: bool = True

    # CORS — Vite dev origins (5173 default, 5174 fallback when 5173 is taken)
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
    ]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
