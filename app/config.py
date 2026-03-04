from pydantic_settings import BaseSettings
import os


class Settings(BaseSettings):
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"
    DATABASE_URL: str = "sqlite:///./data/catalog.db"
    UPLOAD_DIR: str = "./uploads"
    GENERATED_DIR: str = "./generated"
    MAX_FILE_SIZE: int = 50 * 1024 * 1024  # 50MB
    MAX_IMAGES_PER_BATCH: int = 100

    class Config:
        env_file = ".env"


settings = Settings()
