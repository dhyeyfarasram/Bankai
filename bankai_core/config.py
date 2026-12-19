from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # No default on purpose: the app must refuse to start without a secret.
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    database_url: str = "sqlite:///./bankai.db"

    # --- LLM: any OpenAI-compatible provider (default: Groq) ---
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_api_key: str = ""            # required for hosted providers
    llm_model: str = ""              # copy a name from your provider's model list
    llm_timeout_seconds: float = 30.0
    llm_json_mode: bool = False      # try True if replies aren't clean JSON
    llm_max_retries: int = 2

    # --- retrieval / hallucination controls ---
    min_retrieval_score: float = 1.5  # below this we abstain WITHOUT calling the LLM


@lru_cache
def get_settings() -> Settings:
    return Settings()