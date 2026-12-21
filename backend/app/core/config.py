"""Application configuration.

Settings are read from environment variables (and a `.env` file when present)
using pydantic-settings. Defaults are chosen so the backend runs out of the box
with SQLite; switch `DATABASE_URL` to a PostgreSQL DSN for production per
PRD Section 19 / BUILD_PLAN Section 4.
"""

import hashlib
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings

# SHA-256 of API keys that were previously shipped in the repository. Values are
# hashed so the compromised key itself is not repeated in source.
_REJECTED_API_KEY_SHA256 = frozenset(
    {"40ba1b0f97661131193fcac514cd96c88a6b0e55055d405ee338e54b751f3925"}
)


def is_rejected_api_key(value: str) -> bool:
    digest = hashlib.sha256((value or "").strip().encode("utf-8")).hexdigest()
    return digest in _REJECTED_API_KEY_SHA256


class Settings(BaseSettings):
    # ------------------------------------------------------------------ app
    APP_NAME: str = "AI Codebase Cleaner"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # ---------------------------------------------------------------- db
    # Default: SQLite (dev). Production: postgresql+psycopg://user:pass@host:5432/db
    DATABASE_URL: str = "sqlite:///./ai_codebase_cleaner.db"

    # ---------------------------------------------------------------- redis
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"

    # --------------------------------------------------------------- storage
    PROJECTS_STORAGE_DIR: str = "./data/projects"
    SNAPSHOTS_DIR: str = "./data/snapshots"
    WORKTREES_DIR: str = "./data/worktrees"

    # Operator-configured import root: local_path / zip_file_path imports are
    # canonicalized and must resolve inside this directory. Prevents arbitrary
    # server directory traversal (e.g. /etc/.. rmtree of the storage root).
    IMPORT_ROOT: str = "./data"

    # ------------------------------------------------------------- analysis
    MAX_FILE_SIZE_MB: int = 5
    PARSE_TIMEOUT_SECONDS: int = 30

    # Resource caps to prevent exhaustion from attacker-controlled imports.
    MAX_IMPORTED_FILES: int = 5000      # cap total files scanned per project
    MAX_SYMBOLS_PER_PROJECT: int = 50000  # cap total symbols parsed per project
    MAX_GRAPH_NODES: int = 20000        # cap graph nodes per project
    MAX_GRAPH_EDGES: int = 40000        # cap graph edges per project
    GRAPH_DEFAULT_PAGE_SIZE: int = 500  # default nodes/edges per graph page
    GRAPH_MAX_PAGE_SIZE: int = 2000     # max nodes/edges per graph page

    # ------------------------------------------------------- execution sandbox
    # gVisor (runsc) is the default isolation boundary. `auto` uses gVisor when
    # the runtime is present and falls back to an unisolated subprocess only for
    # non-modifying dev commands; code validation requires `isolated=True`.
    SANDBOX_RUNTIME: str = "auto"  # auto | gvisor | local
    SANDBOX_RUNSC_PATH: str = ""  # explicit runsc binary; auto-detected if empty
    SANDBOX_PLATFORM: str = "ptrace"  # ptrace | systrap (gVisor platform)
    SANDBOX_TIMEOUT_SECONDS: int = 120
    SANDBOX_MEMORY_MB: int = 1024
    SANDBOX_CPU_SECONDS: int = 60
    SANDBOX_PYTHON_VENV: str = ""  # auto-detect backend/.venv
    SANDBOX_FLAKINESS_RUNS: int = 10  # repeated runs for timing-sensitive changes (PRD up to 50)

    # ------------------------------------------------------------- security
    SECRET_REDACTION: bool = True
    ALLOWED_HOSTS: str = "*"
    FRONTEND_URL: str = "http://localhost:3000"
    # API key required on all /api/v1 data/state routes (Bearer token or X-API-Key header).
    # System routes (GET /api/v1, GET /api/v1/health, /health, /, /docs) stay public.
    # Required with no default: the process fails at startup if API_KEY is unset.
    API_KEY: str

    @field_validator("API_KEY")
    @classmethod
    def _validate_api_key(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("API_KEY must be set to a non-empty value")
        if is_rejected_api_key(value):
            raise ValueError(
                "API_KEY uses a previously leaked value; generate a new key"
            )
        return value

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
