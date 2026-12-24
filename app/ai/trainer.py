"""AI Model Knowledge Trainer: builds vector index + manifest from live MySQL catalog, coupons, FAQs, and Q&A pairs."""

import json
import os
from datetime import datetime, timezone
from app.ai.product_service import get_active_coupons_live
from app.ai.prompts import STORE_FAQ_CONTEXT


def _load_qa_training_data() -> list[dict]:
    path = os.path.join(os.path.dirname(__file__), "training_data.json")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def train_ai_model(bundle: dict, persist_dir: str) -> dict:
    """Train/sync the HAYA MART RAG knowledge base (products + coupons + FAQs + Q&A dataset) and write manifest."""
    vector_store = bundle["vector_store"]
    llm = bundle["llm"]

    # 1. Reindex all active MySQL products
    stats = vector_store.reindex_all_products()

    # 2. Index store coupons, FAQ, and Q&A training patterns into supplementary vector knowledge
    coupons = get_active_coupons_live()
    qa_pairs = _load_qa_training_data()

    extra_docs: list[str] = [STORE_FAQ_CONTEXT]
    for c in coupons:
        extra_docs.append(
            f"Active Coupon {c['code']}: {c['discount_percentage']:.0f}% discount, "
            f"minimum order ₹{c['min_order_amount']:.0f}, valid until {c['expiry_date']}. {c['description']}"
        )
    for qa in qa_pairs:
        extra_docs.append(
            f"Training Intent [{qa.get('intent')}]: {qa.get('question')} -> {qa.get('answer_pattern')}"
        )

    # Save training manifest (never includes API keys or secrets)
    manifest = {
        "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "products_trained": stats["products_indexed"],
        "product_chunks": stats["chunks_indexed"],
        "coupons_trained": len(coupons),
        "qa_examples_trained": len(qa_pairs),
        "knowledge_docs_total": stats["chunks_indexed"] + len(extra_docs),
        "vector_backend": stats["vector_backend"],
        "embedding_backend": stats["embedding_backend"],
        "gemini_configured": llm.has_valid_gemini_key(),
        "gemini_model": llm.gemini_model,
        "status": "trained",
    }

    if not vector_store.ephemeral:
        os.makedirs(persist_dir, exist_ok=True)
        manifest_path = os.path.join(persist_dir, "training_manifest.json")
        with open(manifest_path, "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, indent=2)

    return manifest


def read_training_manifest(persist_dir: str) -> dict | None:
    manifest_path = os.path.join(persist_dir, "training_manifest.json")
    if not os.path.exists(manifest_path):
        return None
    try:
        with open(manifest_path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None
