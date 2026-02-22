"""System settings with environment variable overrides."""

from __future__ import annotations

import logging
import os

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


def _env_int(key: str, default: int) -> int:
    """Read an integer from environment variable."""
    val = os.environ.get(key)
    if val is not None:
        try:
            return int(val)
        except ValueError:
            logger.warning("Invalid integer for %s: %s, using default %d", key, val, default)
    return default


def _env_float(key: str, default: float) -> float:
    """Read a float from environment variable."""
    val = os.environ.get(key)
    if val is not None:
        try:
            return float(val)
        except ValueError:
            logger.warning("Invalid float for %s: %s, using default %f", key, val, default)
    return default


def _env_bool(key: str, default: bool) -> bool:
    """Read a boolean from environment variable."""
    val = os.environ.get(key)
    if val is not None:
        return val.lower() in ("true", "1", "yes")
    return default


class Settings(BaseModel):
    """System-wide settings for the multi-agent framework."""

    max_retries: int = Field(default=3, description="Maximum retry attempts for failed tasks")
    task_timeout: float = Field(default=300.0, description="Task timeout in seconds")
    queue_size: int = Field(default=100, description="Default agent inbox queue size")
    tracing_enabled: bool = Field(default=True, description="Enable distributed tracing")
    metrics_interval: int = Field(default=60, description="Metrics collection interval in seconds")
    log_level: str = Field(default="INFO", description="Logging level")

    @classmethod
    def from_env(cls) -> Settings:
        """Create settings from environment variables with defaults."""
        return cls(
            max_retries=_env_int("MULTIAGENT_MAX_RETRIES", 3),
            task_timeout=_env_float("MULTIAGENT_TASK_TIMEOUT", 300.0),
            queue_size=_env_int("MULTIAGENT_QUEUE_SIZE", 100),
            tracing_enabled=_env_bool("MULTIAGENT_TRACING_ENABLED", True),
            metrics_interval=_env_int("MULTIAGENT_METRICS_INTERVAL", 60),
            log_level=os.environ.get("MULTIAGENT_LOG_LEVEL", "INFO"),
        )


# Singleton default settings
_default_settings: Settings | None = None


def get_settings() -> Settings:
    """Get the global settings instance (lazy-initialized from env)."""
    global _default_settings
    if _default_settings is None:
        _default_settings = Settings.from_env()
    return _default_settings


def reset_settings() -> None:
    """Reset the global settings (for testing)."""
    global _default_settings
    _default_settings = None
