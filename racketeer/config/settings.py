"""Application settings and configuration."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Racketeer application settings."""

    # Server configuration
    port: int = 3333
    host: str = "0.0.0.0"
    cors_origins: str = "*"

    # Docker configuration
    docker_socket: str = "unix:///var/run/docker.sock"

    # Database configuration
    database_url: str = "postgresql://bridgeide:bridgeide_secret@db:5432/bridgeide"

    # Project configuration
    projects_config_path: str = "racketeer/config/projects.json"

    # Logging
    log_level: str = "INFO"

    # Heartbeat interval for idle tracking
    heartbeat_interval_seconds: int = 60

    # Redis configuration
    redis_url: str = "redis://redis:6379"

    # Container lifecycle configuration
    idle_timeout_seconds: int = 600
    due_date_poll_interval_seconds: int = 300
    canvas_base_url: str = ""
    node_id: str = "local"
    server_addr: str = "localhost:3333"

    # Service URLs
    doorman_url: str = "http://doorman:3334"
    foundry_url: str = "http://foundry:3335"

    # Terminal defaults
    default_terminal_rows: int = 30
    default_terminal_cols: int = 80
    default_shell: str = "/bin/bash"

    model_config = SettingsConfigDict(
        env_prefix="RACKETEER_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )
