from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./quiz.db"
    mongodb_url: str = "mongodb://127.0.0.1:27017"
    mongodb_db_name: str = "quiz_editor"
    cors_origins: str = "http://localhost:5173,http://localhost:5174"
    ai_service_url: str = "http://127.0.0.1:8100"
    ai_service_api_key: str | None = None
    jwt_secret_key: str = "change-me-in-production-use-long-random-string"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7

    # Local RAG (user uploads) + Wikidata / Wikipedia for AI generation context (env: RAG_ENABLED, …)
    rag_enabled: bool = True
    rag_top_k: int = Field(default=8, ge=1, le=50)
    rag_chunk_size: int = Field(default=1000, ge=200, le=8000)
    rag_chunk_overlap: int = Field(default=150, ge=0, le=2000)
    rag_embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    wiki_context_enabled: bool = True
    wiki_max_entities: int = Field(default=5, ge=1, le=20)
    wiki_timeout: float = Field(default=15.0, ge=3.0, le=120.0)
    wiki_language: str = "ru"
    http_user_agent: str = "QuizEditor/1.0 (https://github.com/example/quiz-editor; dev@localhost)"
    ai_context_max_chars: int = Field(default=40_000, ge=8_000, le=200_000)
    ai_source_url_max_chars: int = Field(default=50_000, ge=2_000, le=500_000)
    ai_source_url_timeout: float = Field(default=25.0, ge=5.0, le=120.0)

    # Картинки к вопросам: каталог на диске (в Docker см. volume в docker-compose).
    question_media_dir: str = "./data/question_images"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
