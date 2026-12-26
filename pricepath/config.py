from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    database_path: Path = Path(os.getenv("DATABASE_PATH", "./data/pricepath.db"))
    database_url: str = os.getenv("DATABASE_URL", "").strip()
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    doca_retail_url: str = os.getenv(
        "DOCA_RETAIL_URL", "https://fcainfoweb.nic.in/Reports/DB/DBprices.aspx"
    )
    doca_wholesale_url: str = os.getenv(
        "DOCA_WHOLESALE_URL", "https://fcainfoweb.nic.in/Reports/DB/DBprices_W.aspx"
    )
    ceda_base_url: str = os.getenv(
        "CEDA_BASE_URL", "https://agmarknet.ceda.ashoka.edu.in/api"
    ).rstrip("/")
    ceda_api_base_url: str = os.getenv(
        "CEDA_API_BASE_URL", "https://api.ceda.ashoka.edu.in/v1"
    ).rstrip("/")
    ceda_api_key: str = os.getenv("CEDA_API_KEY", "").strip()
    ceda_enabled: bool = os.getenv("CEDA_ENABLED", "true").lower() == "true"
    ceda_arrivals_enabled: bool = os.getenv("CEDA_ARRIVALS_ENABLED", "true").lower() == "true"
    ceda_state: str = os.getenv("CEDA_STATE", "Telangana")
    ceda_lookback_days: int = int(os.getenv("CEDA_LOOKBACK_DAYS", "730"))
    ceda_commodities: tuple[str, ...] = tuple(
        item.strip()
        for item in os.getenv("CEDA_COMMODITIES", "Rice,Onion,Tomato,Potato").split(",")
        if item.strip()
    )
    sync_interval_seconds: int = int(os.getenv("SYNC_INTERVAL_SECONDS", "21600"))
    # CEDA describes Agri Market Data as monthly updated; avoid daily re-queries.
    ceda_sync_interval_seconds: int = int(os.getenv("CEDA_SYNC_INTERVAL_SECONDS", "2592000"))
    ceda_rate_limit_backoff_seconds: int = int(os.getenv("CEDA_RATE_LIMIT_BACKOFF_SECONDS", "86400"))
    auto_sync_on_start: bool = os.getenv("AUTO_SYNC_ON_START", "true").lower() == "true"
    # Hosted AI uses Google's Gemini Interactions API. Keep its key server-side.
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    gemini_base_url: str = os.getenv(
        "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
    ).rstrip("/")
    gemini_timeout_seconds: int = int(os.getenv("GEMINI_TIMEOUT_SECONDS", "25"))
    ai_explain_bridge_token: str = os.getenv("AI_EXPLAIN_BRIDGE_TOKEN", "").strip()
    ollama_enabled: bool = os.getenv("OLLAMA_ENABLED", "false").lower() == "true"
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
    ollama_timeout_seconds: int = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "20"))
    seed_demo_data: bool = os.getenv("SEED_DEMO_DATA", "true").lower() == "true"
    simulator_interval_seconds: int = int(os.getenv("SIMULATOR_INTERVAL_SECONDS", "10"))
    cors_origins: tuple[str, ...] = tuple(
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
        if origin.strip()
    )
    api_write_token: str = os.getenv("API_WRITE_TOKEN", "").strip()
    ai_daily_request_limit: int = int(os.getenv("AI_DAILY_REQUEST_LIMIT", "200"))


settings = Settings()
