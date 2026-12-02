from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Cấu hình AI service (QĐ-HARNESS-002, QĐ-HARNESS-007, QĐ-HARNESS-014)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    cors_origins: str = ""
    be_base_url: str = "http://127.0.0.1:8001"
    router_mode: Literal["small_only", "hybrid", "cloud_only"] = "small_only"

    small_model_base_url: str = "http://localhost:11434/v1"
    small_model_name: str = "qwen2.5:3b"
    small_recover_tool_calls: bool = False
    # Restore literal text and explicit time/priority phrases in small-model tool args.
    small_repair_args: bool = False
    # Search for the task in code when the small model skips tools on a delete command.
    small_delete_fallback: bool = False
    # Search instead when the small model answers a search command by creating something.
    small_search_guard: bool = False
    # Run fully understood commands (including several at once) in code for the small model.
    small_command_parser: bool = False
    small_health_interval_s: float = Field(default=30.0, gt=0)
    small_timeout_s: float = 180.0
    small_max_concurrency: int = 1
    small_queue_timeout_s: float = 300.0

    cloud_model: str = ""
    cloud_api_key: str = ""
    cloud_backup_model: str = ""
    cloud_backup_api_key: str = ""
    cloud_timeout_s: float = 30.0

    supabase_db_url: str = ""
    supabase_url: str = ""
    supabase_anon_key: str = ""

    daily_message_limit: int = 60
    max_tool_steps: int = 6
    max_schema_retries: int = 2
    pending_ttl_min: int = 30
    proactive_daily_limit: int = 3
    max_response_tokens: int = 800
    be_timeout_s: float = 10.0
    settings_cache_ttl_s: int = 60
    tz: str = "Asia/Ho_Chi_Minh"


@lru_cache
def get_settings() -> Settings:
    """Trả về singleton Settings đọc từ môi trường."""
    return Settings()
