from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str | None = None
    """Custom base URL (Azure OpenAI, proxies). Leave unset for standard api.openai.com."""

    service_api_key: str | None = None
    """If set, requests must include header X-Service-Key with this value."""


def get_settings() -> Settings:
    return Settings()
