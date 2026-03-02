from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "sqlite:///jobmatch.db"
    api_auth_key: str = ""
    anthropic_api_key: str = ""
    redis_url: str = "redis://localhost:6379"
    enable_background_jobs: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    enable_email: bool = False
    log_level: str = "INFO"
    app_name: str = "JobMatch AI"
    app_version: str = "3.0.0"
    environment: str = "development"  # 'development' or 'production'

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def cors_origins(self) -> list:
        """Return CORS origins based on environment."""
        if self.is_production:
            # Restrict to your domain in production
            return [
                "https://yourdomain.com",  # Update with your domain
                "https://www.yourdomain.com",
            ]
        # Allow all in development
        return ["*"]

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
