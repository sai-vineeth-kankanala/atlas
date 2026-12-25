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


settings = Settings()