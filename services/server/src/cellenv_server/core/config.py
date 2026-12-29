from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from cellenv.template import MAX_STOP_S

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class Settings(BaseSettings):
    """Every setting comes from a CELLENV_* environment variable (or .env). See .env.example."""

    model_config = SettingsConfigDict(env_prefix="CELLENV_", env_file=".env", extra="ignore")

    # network
    host: str = "127.0.0.1"
    port: int = 8700
    cors_origins: list[str] = ["http://localhost:5173"]   # Vite dev server
    api_token: SecretStr | None = None                    # required when host is not loopback

    # data: everything the server writes lives under data_dir, so backup = copy this folder
    data_dir: Path = Path("cellenv-data")

    # lab
    lab_name: str = "Lab"                                  # shown in the console header
    builtin_sim: bool = True                              # a built-in simulator device (sim-01) for first runs
    policy_file: Path | None = None                       # first lab policy (cellenv-envelope/1 JSON), imported once
    audit_key: SecretStr | None = None                    # HMAC-signs audit entries when set
    audit_verify_keys: list[SecretStr] = []               # keys that only check: replaced ones, and the agents' own
    gateway_key: SecretStr | None = None                  # signs what this gateway tells an agent to do, when set
    audit_witness: Path | None = None                     # a file outside data_dir that is told the chain's head

    # scheduling and agents
    heartbeat_s: float = 5.0
    unreachable_after_s: float = 60.0
    agent_lost_after_s: float = 1800.0
    lease_factor: float = 1.2                             # lease = estimate x factor + rest
    rest_s_hardware: float = 300.0                        # culture rest between runs on real devices
    max_stop_s: float = Field(MAX_STOP_S, gt=0)           # the longest a cancel or a shutdown may take to stop a run
    # a run that leaves a culture this much less active holds its template on that culture; 1 never holds
    activity_drop_hold: float = Field(0.3, gt=0, le=1)
    require_validation: bool = Field(
        True, description="Refuse a run on a real device that has no validation record that still stands")
    # How far a hole of a film may sit from the electrode it is matched to. A validation measures the same
    # thing on the film it was run with, which says nothing about the next film: this is the limit every
    # filmed submission is held to. 0 turns the check off and leaves the distances on the record.
    film_error_um: float = Field(75.0, ge=0)
    # no study is preregistered without its ethics approval (board, number, dates)
    require_approval: bool = False
    public_url: str | None = None                         # how agents reach this server, for upload URLs

    # ops
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "text"] = "json"
    console_dist: Path | None = None                      # override; default is the console packaged in the wheel

    @model_validator(mode="after")
    def _exposed_needs_token(self):
        if self.host not in LOOPBACK and self.api_token is None:
            raise ValueError("CELLENV_API_TOKEN is required when CELLENV_HOST is not a loopback address")
        return self

    @model_validator(mode="after")
    def _witness_outside_the_data(self):
        if self.audit_witness and self.audit_witness.resolve().is_relative_to(self.data_dir.resolve()):
            raise ValueError("CELLENV_AUDIT_WITNESS must be outside CELLENV_DATA_DIR: whatever rewrites or restores "
                             "the data folder would take the witness with it")
        return self

    @property
    def runs_dir(self) -> Path:
        return self.data_dir / "runs"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "cellenv.db"

    @property
    def culture_ledger(self) -> Path:
        return self.data_dir / "culture-charge.jsonl"

    @property
    def audit_key_bytes(self) -> bytes | None:
        return self.audit_key.get_secret_value().encode() if self.audit_key else None

    @property
    def gateway_key_bytes(self) -> bytes | None:
        return self.gateway_key.get_secret_value().encode() if self.gateway_key else None

    @property
    def audit_keys(self) -> list[bytes]:
        """Every key a signature may be checked with, the current one first."""
        return ([self.audit_key_bytes] if self.audit_key_bytes else []) + \
            [k.get_secret_value().encode() for k in self.audit_verify_keys]


@lru_cache
def get_settings() -> Settings:
    return Settings()
