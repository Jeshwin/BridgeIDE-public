"""Doorman configuration. All values from environment; no defaults."""

# from pydantic import field_validator
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


CANVAS_SCOPE = (
    "url:GET|/api/v1/users/:id url:GET|/api/v1/courses url:GET|/api/v1/courses/:id "
    "url:GET|/api/v1/users/:user_id/courses url:GET|/api/v1/courses/:course_id/enrollments "
    "url:GET|/api/v1/users/:user_id/enrollments url:GET|/api/v1/courses/:course_id/users "
    "url:GET|/api/v1/courses/:course_id/assignments url:GET|/api/v1/courses/:course_id/assignments/:id "
    "url:GET|/api/v1/courses/:course_id/assignments/:assignment_id/overrides "
    "url:GET|/api/v1/courses/:course_id/group_categories "
    "url:GET|/api/v1/group_categories/:group_category_id/groups "
    "url:GET|/api/v1/courses/:course_id/groups url:GET|/api/v1/users/self/groups "
    "url:GET|/api/v1/groups/:group_id/users "
    "url:GET|/api/v1/groups/:group_id/memberships"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    canvas_base_url: str
    canvas_client_id: str
    canvas_client_secret: str
    canvas_redirect_uri: str
    frontend_url: str
    doorman_secret_key: str
    doorman_token_encryption_key: str
    doorman_jwt_algorithm: str
    doorman_jwt_expiry_hours: float
    doorman_database_url: str
    doorman_host: str
    doorman_port: int
    doorman_cors_origins: str

    # Dev-only flag -- never set in production
    dev_auth_bypass: bool


settings = Settings()  # type: ignore
