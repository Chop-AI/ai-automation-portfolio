from pathlib import Path

from dotenv import load_dotenv
import os

ROOT = Path(__file__).resolve().parents[1]


def load_settings():
    load_dotenv(ROOT / ".env")
    key = (os.getenv("JETAPI_API_KEY") or "").strip()
    base = (os.getenv("JETAPI_BASE_URL") or "https://jetapi.org/v1").strip().rstrip("/")
    model = (os.getenv("JETAPI_MODEL") or "gpt-6.1-terra").strip()
    return {"root": ROOT, "api_key": key, "base_url": base, "model": model}
