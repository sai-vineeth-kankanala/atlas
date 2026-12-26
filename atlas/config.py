"""Settings loaded from the .env file (never commit .env)."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL", "postgresql+psycopg://atlas:atlas_dev_password@localhost:5432/atlas"
    )
    token_encryption_key: str = os.getenv("TOKEN_ENCRYPTION_KEY", "")
    google_credentials_file: str = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    token_file: str = os.getenv("TOKEN_FILE", "data/google_token.bin")

    # Week 2: the AI brain. "ollama" = free and local (default), "claude" = paid cloud API (optional)
    ai_provider: str = os.getenv("AI_PROVIDER", "ollama")
    ollama_url: str = os.getenv("OLLAMA_URL", "http://localhost:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    anthropic_model: str = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")
    ollama_keep_alive: str = os.getenv("OLLAMA_KEEP_ALIVE", "30m")  # keep the model loaded so answers are fast

    # Week 5: voice. Speech to text runs locally with faster-whisper.
    whisper_model: str = os.getenv("WHISPER_MODEL", "base.en")      # base.en is fast; small.en is more accurate
    whisper_device: str = os.getenv("WHISPER_DEVICE", "cpu")        # "cuda" needs NVIDIA's CUDA 12 + cuDNN 9 libraries
    whisper_compute: str = os.getenv("WHISPER_COMPUTE", "int8")     # use "float16" with cuda


settings = Settings()