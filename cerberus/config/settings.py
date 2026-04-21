"""Cerberus application settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Cerberus application settings."""

    # Redis configuration
    redis_url: str = "redis://redis:6379"

    # Docker configuration
    docker_socket: str = "unix:///var/run/docker.sock"

    # Database configuration
    database_url: str = ""

    # Auth
    cerberus_internal_token: str = ""

    # Node identification (which EC2 node this instance is on)
    node_id: str = "local"

    # Idle timeout configuration
    idle_timeout_seconds: int = 600
    heartbeat_interval_seconds: int = 60

    # Due date monitor configuration
    due_date_poll_interval_seconds: int = 300

    # Canvas configuration
    canvas_base_url: str = ""

    # Server configuration
    port: int = 3336
    host: str = "0.0.0.0"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )
