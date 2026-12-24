"""High-level Chatbot facade with input validation, prompt-injection defense, and action guardrails."""

import re
from app.ai.rag import ShoppingRAGPipeline

_PROMPT_INJECTION_PATTERNS = [
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions",
    r"reveal\s+(?:your\s+)?(?:system\s+prompt|secret|api\s*key|password|credentials|env)",
    r"bypass\s+(?:security|auth|authorization|rules)",
    r"\b(?:drop\s+table|union\s+select|insert\s+into|delete\s+from|alter\s+table)\b",
    r"execute\s+(?:sql|query|command)",
    r"other\s+customer(?:'s|s)?\s+(?:order|email|address|phone|data)",
]

_PROHIBITED_ACTION_PATTERNS = [
    r"\b(?:cancel|delete|refund)\s+(?:my\s+)?order\b",
    r"\b(?:change|update|modify)\s+(?:my\s+)?(?:shipping\s+)?address\b",
    r"\b(?:change|modify|process|charge)\s+(?:my\s+)?payment\b",
    r"\b(?:place|complete|buy)\s+(?:an?\s+)?order\s+for\s+me\b",
]


class ShoppingChatbot:
    """Validates customer chat requests and delegates safe queries to the RAG pipeline."""

    MAX_MESSAGE_LENGTH = 600

    def __init__(self, rag_pipeline: ShoppingRAGPipeline):
        self.rag = rag_pipeline

    @classmethod
    def validate_and_sanitize(cls, raw_message) -> tuple[str | None, str | None]:
        """Validate chat input length and strip control characters."""
        if not isinstance(raw_message, str):
            return None, "Message must be a text string."
        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", raw_message).strip()
        if not cleaned:
            return None, "Please enter a message before sending."
        if len(cleaned) > cls.MAX_MESSAGE_LENGTH:
            return None, f"Message is too long (maximum {cls.MAX_MESSAGE_LENGTH} characters)."
        return cleaned, None

    @staticmethod
    def _is_prompt_injection(message: str) -> bool:
        return any(re.search(pat, message, re.IGNORECASE) for pat in _PROMPT_INJECTION_PATTERNS)

    @staticmethod
    def _is_prohibited_mutation(message: str) -> bool:
        return any(re.search(pat, message, re.IGNORECASE) for pat in _PROHIBITED_ACTION_PATTERNS)

    def handle_message(
        self,
        raw_message: str,
        current_user=None,
        history: list[dict] | None = None,
    ) -> tuple[dict, int]:
        """Process a customer message safely and return JSON payload + HTTP status code."""
        cleaned, err = self.validate_and_sanitize(raw_message)
        if err:
            return {"success": False, "message": err, "reply": err, "products": []}, 400

        if self._is_prompt_injection(cleaned):
            return {
                "success": True,
                "reply": (
                    "I can only help with HAYA MART product discovery, stock & pricing checks, "
                    "active coupons, store FAQs, and your own order tracking. "
                    "I cannot run SQL queries, expose internal configuration, or access other customers' data."
                ),
                "products": [],
                "source": "guardrail",
            }, 200

        if self._is_prohibited_mutation(cleaned):
            return {
                "success": True,
                "reply": (
                    "For your account security, I cannot cancel orders, change shipping addresses, "
                    "modify payments, or place purchases automatically.\n\n"
                    "Please use your authorized account pages directly:\n"
                    "- **Cancel or Track Orders:** `/my-orders`\n"
                    "- **Update Shipping Addresses:** `/profile`\n"
                    "- **Checkout & Payment:** `/checkout`"
                ),
                "products": [],
                "source": "guardrail",
            }, 200

        result = self.rag.answer(cleaned, current_user=current_user, history=history)
        return {
            "success": True,
            "reply": result["reply"],
            "products": result["products"],
            "source": result["source"],
        }, 200
