"""Keeps the Google token encrypted on disk."""
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


class TokenStore:
    def __init__(self, path: str, key: str):
        if not key:
            raise ValueError(
                "TOKEN_ENCRYPTION_KEY is missing in .env. Generate one with:\n"
                '  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
            )
        self._path = Path(path)
        self._fernet = Fernet(key.encode())

    def save(self, token_json: str) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_bytes(self._fernet.encrypt(token_json.encode()))

    def load(self) -> str | None:
        if not self._path.exists():
            return None
        try:
            return self._fernet.decrypt(self._path.read_bytes()).decode()
        except InvalidToken as exc:
            raise ValueError(
                f"{self._path} can't be decrypted with this TOKEN_ENCRYPTION_KEY. "
                "Delete the file and sign in again."
            ) from exc