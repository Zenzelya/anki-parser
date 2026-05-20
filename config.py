from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    redis_host: str = "redis"
    redis_port: int = 6379

    worker_concurrency: int = 2
    http_timeout: float = 30.0
    wiktionary_request_delay: float = 1.0  # секунд между запросами к Wiktionary
    http_port: int = 8000

    # Default translation languages
    default_translation_langs: list[str] = ["ru", "en", "de"]

    # Path to pre-built spaCy context lookup index per language
    de_lookup_index: str = ""

    @property
    def redis_opts(self) -> dict:
        return {"host": self.redis_host, "port": self.redis_port}


settings = Settings()
