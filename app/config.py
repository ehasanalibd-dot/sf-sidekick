from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql://postgres:password@localhost:5432/sf_sidekick"
    
    # Salesforce OAuth
    SF_CLIENT_ID: str = ""
    SF_CLIENT_SECRET: str = ""
    SF_CALLBACK_URL: str = "http://localhost:5001/auth/salesforce/callback"
    
    # OpenRouter
    OPENROUTER_API_KEY: str = ""
    
    # Twilio WhatsApp
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_WHATSAPP_NUMBER: str = "+14155238886"
    
    # WhatsApp Webhook
    WHATSAPP_VERIFY_TOKEN: str = "sf_sidekick_verify_2026"
    
    # App
    APP_SECRET_KEY: str = "change-this-in-production"
    APP_PORT: int = 5001
    
    model_config = {
        "env_file": ".env",
        "env_ignore_default": True
    }


@lru_cache()
def get_settings():
    return Settings()


settings = get_settings()
