from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class Settings(BaseSettings):
    """Every setting comes from a MOSA_* environment variable (or .env). See .env.example."""

    model_config = SettingsConfigDict(env_prefix="MOSA_", env_file=".env", extra="ignore")

    # network
    host: str = "127.0.0.1"
    port: int = 8700
    cors_origins: list[str] = ["http://localhost:5173"]   # Vite dev server
    api_token: SecretStr | None = None                    # required when host is not loopback

    # data: everything the server writes lives under data_dir, so backup = copy this folder
    data_dir: Path = Path("mosa-data")

    # experiment
    backend: str = "sim"
    policy_file: Path | None = None                       # lab policy (mosa-envelope/1 JSON)
    culture_id: str = "unassigned"
    audit_key: SecretStr | None = None                    # HMAC-signs audit entries when set

    # ops
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "text"] = "json"
    console_dist: Path | None = None                      # override; default is the console packaged in the wheel

    @model_validator(mode="after")
    def _exposed_needs_token(self):
        if self.host not in LOOPBACK and self.api_token is None:
            raise ValueError("MOSA_API_TOKEN is required when MOSA_HOST is not a loopback address")
        return self

    @property
    def runs_dir(self) -> Path:
        return self.data_dir / "runs"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "mosa.db"

    @property
    def culture_ledger(self) -> Path:
        return self.data_dir / "culture-charge.jsonl"


@lru_cache
def get_settings() -> Settings:
    return Settings()
