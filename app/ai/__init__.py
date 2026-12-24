"""AI Shopping Assistant registry, model training, and ChromaDB synchronization helpers."""

from flask import current_app
from app.ai.chatbot import ShoppingChatbot
from app.ai.embeddings import EmbeddingService
from app.ai.llm import HybridLLMService
from app.ai.rag import ShoppingRAGPipeline
from app.ai.trainer import read_training_manifest, train_ai_model
from app.ai.vector_store import ProductVectorStore


def init_ai_services(app) -> dict:
    """Attach EmbeddingService, ProductVectorStore, HybridLLMService (Gemini + Ollama), RAG, and Chatbot to app."""
    gemini_key = app.config.get("GEMINI_API_KEY", "")
    embedding_service = EmbeddingService(
        model_name=app.config.get("EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2"),
        local_only=bool(app.config.get("TESTING", False)),
        gemini_api_key=gemini_key,
        gemini_embedding_model=app.config.get("GEMINI_EMBEDDING_MODEL", "text-embedding-004"),
    )
    vector_store = ProductVectorStore(
        persist_directory=app.config.get("CHROMA_DB_PATH", "instance/chroma_db"),
        embedding_service=embedding_service,
        ephemeral=bool(app.config.get("TESTING", False)),
    )
    llm_service = HybridLLMService(
        gemini_api_key=gemini_key,
        gemini_model=app.config.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        ollama_base_url=app.config.get("OLLAMA_BASE_URL", "http://localhost:11434"),
        ollama_model=app.config.get("OLLAMA_MODEL", "llama3.2"),
        provider=app.config.get("AI_PROVIDER", "auto"),
    )
    rag_pipeline = ShoppingRAGPipeline(
        vector_store=vector_store,
        llm_service=llm_service,
        top_k=int(app.config.get("AI_TOP_K", 5)),
    )
    chatbot = ShoppingChatbot(rag_pipeline=rag_pipeline)

    bundle = {
        "embeddings": embedding_service,
        "vector_store": vector_store,
        "llm": llm_service,
        "rag": rag_pipeline,
        "chatbot": chatbot,
        "persist_dir": app.config.get("CHROMA_DB_PATH", "instance/chroma_db"),
    }
    app.extensions["haya_ai"] = bundle
    return bundle


def get_ai_bundle() -> dict:
    bundle = current_app.extensions.get("haya_ai")
    if bundle is None:
        bundle = init_ai_services(current_app)
    return bundle


def run_ai_training() -> dict:
    """Train and sync the RAG knowledge base from live MySQL catalog and Q&A dataset."""
    bundle = get_ai_bundle()
    return train_ai_model(bundle, persist_dir=bundle["persist_dir"])


def get_ai_training_status() -> dict | None:
    bundle = get_ai_bundle()
    return read_training_manifest(bundle["persist_dir"])


def sync_product_to_vector_store(product) -> None:
    """Safely synchronize a created/updated product record into ChromaDB."""
    try:
        bundle = get_ai_bundle()
        bundle["vector_store"].upsert_product(product)
    except Exception:
        pass


def remove_product_from_vector_store(product_id: int) -> None:
    """Safely delete a removed product's vectors from ChromaDB."""
    try:
        bundle = get_ai_bundle()
        bundle["vector_store"].delete_product(product_id)
    except Exception:
        pass
