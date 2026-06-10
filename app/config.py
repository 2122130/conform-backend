from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    upload_dir: Path = Path("uploads")
    output_dir: Path = Path("outputs")
    cors_origins: str = "http://localhost:3000"

    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_id: str = ""

    yolo_model: str = "yolov8n.pt"
    whisper_model: str = "base"
    silence_threshold_db: float = -35.0
    min_silence_sec: float = 0.5

    # Supabase (edit_logs data moat)
    supabase_url: str = ""
    supabase_key: str = ""

    # OpenAI orchestrator
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"

    # Railway sets PORT automatically
    port: int = 8000


settings = Settings()
settings.upload_dir.mkdir(parents=True, exist_ok=True)
settings.output_dir.mkdir(parents=True, exist_ok=True)
