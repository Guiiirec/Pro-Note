import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    # Clé Fernet pour chiffrer les identifiants Pronote (python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())")
    ENCRYPTION_KEY = os.environ.get("ENCRYPTION_KEY", "")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'instance' / 'pronote.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Inscription : si défini, un code d'invitation est demandé à la création de compte
    INVITE_CODE = os.environ.get("INVITE_CODE", "")
    # Durée de validité du cache Pronote (minutes)
    CACHE_TTL_MIN = _int("CACHE_TTL_MIN", 15)

    # --- IA ---
    # "local" (modèle sur le VPS via Ollama/llama.cpp), "gemini", ou "auto" (local puis Gemini en secours)
    AI_PROVIDER = os.environ.get("AI_PROVIDER", "auto")
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    # Toute API compatible OpenAI : Ollama (http://127.0.0.1:11434/v1) ou llama.cpp server (http://127.0.0.1:8080/v1)
    LOCAL_LLM_URL = os.environ.get("LOCAL_LLM_URL", "http://127.0.0.1:11434/v1")
    LOCAL_LLM_MODEL = os.environ.get("LOCAL_LLM_MODEL", "qwen-local")
    LOCAL_LLM_TIMEOUT = _int("LOCAL_LLM_TIMEOUT", 240)
    AI_DAILY_LIMIT = _int("AI_DAILY_LIMIT", 30)

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    WTF_CSRF_TIME_LIMIT = None
