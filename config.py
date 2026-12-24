"""Application configuration classes for HAYA MART."""

import os
from datetime import timedelta
from urllib.parse import quote_plus
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))


def _normalize_db_url(raw_url: str) -> str:
    """Normalize provider connection URIs for SQLAlchemy 2.0 (Postgres/MySQL)."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    if url.startswith("mysql://"):
        return "mysql+pymysql://" + url[len("mysql://") :]
    return url


def _resolve_persistent_db_url() -> str | None:
    """Return a shared database URI from Postgres/MySQL env vars if configured."""
    for env_key in (
        "DATABASE_URL_POOLED",
        "DATABASE_URL",
        "POSTGRES_PRISMA_URL",
        "POSTGRES_URL",
        "SQLALCHEMY_DATABASE_URI",
    ):
        raw = os.getenv(env_key)
        if raw and raw.strip():
            return _normalize_db_url(raw)

    if os.getenv("MYSQL_HOST"):
        user = os.getenv("MYSQL_USER", "root")
        password = quote_plus(os.getenv("MYSQL_PASSWORD", ""))
        host = os.getenv("MYSQL_HOST", "localhost")
        port = os.getenv("MYSQL_PORT", "3306")
        db_name = os.getenv("MYSQL_DATABASE", "haya_mart")
        return f"mysql+pymysql://{user}:{password}@{host}:{port}/{db_name}?charset=utf8mb4"
    return None


def _build_mysql_uri() -> str:
    """Build SQLAlchemy URI from Postgres/MySQL env vars, Vercel /tmp fallback, or local MySQL."""
    persistent_url = _resolve_persistent_db_url()
    if persistent_url:
        return persistent_url

    if IS_VERCEL:
        return "sqlite:////tmp/haya_mart.db"

    user = os.getenv("MYSQL_USER", "root")
    password = quote_plus(os.getenv("MYSQL_PASSWORD", ""))
    host = os.getenv("MYSQL_HOST", "localhost")
    port = os.getenv("MYSQL_PORT", "3306")
    db_name = os.getenv("MYSQL_DATABASE", "haya_mart")
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{db_name}?charset=utf8mb4"


_USING_EPHEMERAL_VERCEL_DB = IS_VERCEL and _resolve_persistent_db_url() is None


class Config:
    """Base configuration shared across environments."""

    SECRET_KEY = os.getenv("SECRET_KEY", "haya-mart-dev-secret-change-in-production")
    USING_EPHEMERAL_VERCEL_DB = _USING_EPHEMERAL_VERCEL_DB
    SQLALCHEMY_DATABASE_URI = _build_mysql_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = (
        {}
        if _USING_EPHEMERAL_VERCEL_DB
        else {
            "pool_pre_ping": True,
            "pool_recycle": 280,
        }
    )

    # Flask-WTF CSRF Protection
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600

    # Secure Session Cookies
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "False").lower() == "true"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_DURATION = timedelta(days=14)
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)

    # File Uploads
    UPLOAD_FOLDER = (
        "/tmp/haya_mart_uploads"
        if IS_VERCEL
        else os.path.join(BASE_DIR, "app", "static", "images", "uploads")
    )
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB max upload
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}

    # Razorpay Payment Gateway
    RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
    RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")

    # Store Business Rules
    FREE_SHIPPING_THRESHOLD = 999.00
    STANDARD_SHIPPING_FEE = 79.00
    TAX_RATE = 0.18  # 18% GST included/calculated cleanly
    CURRENCY_SYMBOL = "₹"
    CURRENCY_CODE = "INR"

    # Seed Admin Defaults
    ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@hayamart.com")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Admin@12345")

    # AI Shopping Assistant (Gemini API + Ollama + LangChain + ChromaDB + Sentence-Transformers)
    AI_PROVIDER = os.getenv("AI_PROVIDER", "auto")  # auto | gemini | ollama
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    GEMINI_EMBEDDING_MODEL = os.getenv("GEMINI_EMBEDDING_MODEL", "text-embedding-004")
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
    EMBEDDING_MODEL_NAME = os.getenv(
        "EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2"
    )
    CHROMA_DB_PATH = os.getenv(
        "CHROMA_DB_PATH",
        "/tmp/haya_mart_chroma" if IS_VERCEL else os.path.join(BASE_DIR, "instance", "chroma_db"),
    )
    AI_TOP_K = int(os.getenv("AI_TOP_K", "5"))
    AI_RATE_LIMIT_PER_MINUTE = int(os.getenv("AI_RATE_LIMIT_PER_MINUTE", "25"))


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True


class TestingConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = True
    RAZORPAY_KEY_ID = ""
    RAZORPAY_KEY_SECRET = ""
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "TEST_DATABASE_URI",
        f"sqlite:///{os.path.join(BASE_DIR, 'test_haya_mart.db')}",
    )
    SQLALCHEMY_ENGINE_OPTIONS = {}


config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
    "default": DevelopmentConfig,
}

