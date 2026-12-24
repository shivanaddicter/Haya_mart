"""Flask API blueprint for HAYA MART AI Shopping Assistant."""

import time
from collections import defaultdict, deque
from threading import Lock
from flask import Blueprint, current_app, jsonify, request
from flask_login import current_user
from app.ai import get_ai_bundle, get_ai_training_status, run_ai_training
from app.extensions import db
from app.models import Product
from app.utils import admin_required

ai_chat_bp = Blueprint("ai_chat", __name__, url_prefix="/api/ai")

_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_RATE_LOCK = Lock()


def _is_rate_limited(client_key: str, max_per_minute: int) -> bool:
    now = time.monotonic()
    cutoff = now - 60.0
    with _RATE_LOCK:
        bucket = _RATE_BUCKETS[client_key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= max_per_minute:
            return True
        bucket.append(now)
        return False


@ai_chat_bp.route("/chat", methods=["POST"])
def chat():
    """Handle natural-language shopping queries via RAG + Gemini/Ollama + live MySQL verification."""
    client_ip = request.headers.get("X-Forwarded-For", request.remote_addr or "local").split(",")[0].strip()
    limit = int(current_app.config.get("AI_RATE_LIMIT_PER_MINUTE", 25))
    if _is_rate_limited(client_ip, limit):
        return (
            jsonify(
                {
                    "success": False,
                    "reply": "Too many messages sent in a short time. Please wait a moment and try again.",
                    "products": [],
                }
            ),
            429,
        )

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return (
            jsonify(
                {
                    "success": False,
                    "reply": "Invalid JSON request body.",
                    "products": [],
                }
            ),
            400,
        )

    message = payload.get("message")
    history = payload.get("history") if isinstance(payload.get("history"), list) else []

    try:
        bundle = get_ai_bundle()
        response_data, status_code = bundle["chatbot"].handle_message(
            raw_message=message,
            current_user=current_user,
            history=history,
        )
        return jsonify(response_data), status_code
    except Exception:
        return (
            jsonify(
                {
                    "success": False,
                    "reply": "Sorry, the AI assistant encountered an internal error. Please try again.",
                    "products": [],
                }
            ),
            500,
        )


@ai_chat_bp.route("/reindex", methods=["POST"])
@admin_required
def reindex():
    """Rebuild vector index from the live MySQL catalog (Admin only)."""
    try:
        bundle = get_ai_bundle()
        stats = bundle["vector_store"].reindex_all_products()
        return jsonify({"success": True, "stats": stats}), 200
    except Exception as exc:
        return jsonify({"success": False, "message": f"Reindex failed: {exc}"}), 500


@ai_chat_bp.route("/train", methods=["POST"])
@admin_required
def train():
    """Train/sync the HAYA MART AI knowledge base (MySQL catalog + coupons + FAQs + Q&A dataset) (Admin only)."""
    try:
        manifest = run_ai_training()
        return jsonify({"success": True, "manifest": manifest}), 200
    except Exception as exc:
        return jsonify({"success": False, "message": f"Training failed: {exc}"}), 500


@ai_chat_bp.route("/health", methods=["GET"])
def health():
    """Report Gemini API, Ollama, vector store, embeddings, training manifest, and MySQL catalog health."""
    bundle = get_ai_bundle()
    llm_health = bundle["llm"].check_health(timeout=0.5)
    vector_store = bundle["vector_store"]
    manifest = get_ai_training_status()
    try:
        mysql_product_count = Product.query.filter_by(is_active=True).count()
    except Exception:
        mysql_product_count = 0

    return (
        jsonify(
            {
                "success": True,
                "status": "ok",
                "active_provider": llm_health.get("active_provider"),
                "gemini": llm_health.get("gemini"),
                "ollama": {
                    "connected": llm_health.get("connected"),
                    "base_url": llm_health.get("base_url"),
                    "configured_model": llm_health.get("configured_model"),
                    "available_models": llm_health.get("available_models"),
                    "model_available": llm_health.get("model_available"),
                    "error": llm_health.get("error"),
                },
                "vector_store": {
                    "backend": vector_store.backend_name,
                    "chunks_indexed": vector_store.count(),
                },
                "embeddings_backend": bundle["embeddings"].backend_name,
                "mysql_active_products": mysql_product_count,
                "database_backend": db.engine.dialect.name,
                "database_persistent": not bool(
                    current_app.config.get("USING_EPHEMERAL_VERCEL_DB")
                ),
                "training_manifest": manifest,
            }
        ),
        200,
    )
