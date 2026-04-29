"""Foundry configuration."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    foundry_host: str = "0.0.0.0"
    foundry_port: int = 3335
    foundry_database_url: str = "postgresql://bridgeide:bridgeide_secret@db:5432/bridgeide"
    foundry_cors_origins: str = "*"
    foundry_docker_socket: str = "unix:///var/run/docker.sock"
    foundry_environments_path: str = "/app/environments"
    foundry_doorman_url: str = ""
    doorman_secret_key: str = ""
    doorman_jwt_algorithm: str = "HS256"
    foundry_doorman_url: str = "http://doorman:3334"


settings = Settings()  # type: ignore
