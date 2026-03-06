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

    # Cerberus integration
    cerberus_url: str = "http://cerberus:3336"
    cerberus_internal_token: str = ""
    heartbeat_interval_seconds: int = 60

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
