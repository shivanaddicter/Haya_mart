"""Unified LLM service supporting Google Gemini API (primary) and Ollama Llama 3.2 (local fallback)."""

import json
import os
import requests
from langchain_ollama import ChatOllama
from app.ai.prompts import STORE_FAQ_CONTEXT, build_chat_prompt


def _load_training_examples_text() -> str:
    """Load curated HAYA MART Q&A training patterns for few-shot prompt conditioning."""
    path = os.path.join(os.path.dirname(__file__), "training_data.json")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            rows = json.load(fh)
        lines = ["TRAINED HAYA MART ASSISTANT GUIDELINES:"]
        for row in rows[:6]:
            lines.append(f"- [{row.get('intent')}] Q: {row.get('question')} -> {row.get('answer_pattern')}")
        return "\n".join(lines)
    except Exception:
        return ""


class HybridLLMService:
    """Selects Google Gemini API when GEMINI_API_KEY is set, else local Ollama Llama 3.2."""

    def __init__(
        self,
        gemini_api_key: str = "",
        gemini_model: str = "gemini-3.5-flash-lite",
        ollama_base_url: str = "http://localhost:11434",
        ollama_model: str = "llama3.2",
        provider: str = "auto",
    ):
        self.gemini_api_key = (gemini_api_key or "").strip()
        self.gemini_model = gemini_model or "gemini-3.5-flash-lite"
        self.base_url = ollama_base_url.rstrip("/")
        self.model = ollama_model or "llama3.2"
        self.provider = (provider or "auto").lower()
        self._prompt = build_chat_prompt()
        self._training_guide = _load_training_examples_text()

    def has_valid_gemini_key(self) -> bool:
        key = self.gemini_api_key
        if not key or "your_gemini_api_key" in key.lower() or key.lower().startswith("changeme"):
            return False
        return len(key) >= 16

    def check_gemini_health(self) -> dict:
        configured = self.has_valid_gemini_key()
        return {
            "configured": configured,
            "model": self.gemini_model,
            "provider": "google-gemini",
        }

    def check_health(self, timeout: float = 0.5) -> dict:
        """Report both Gemini configuration status and local Ollama server connectivity."""
        gemini_info = self.check_gemini_health()
        ollama_info = {
            "connected": False,
            "base_url": self.base_url,
            "configured_model": self.model,
            "available_models": [],
            "model_available": False,
            "error": None,
        }
        try:
            resp = requests.get(f"{self.base_url}/api/tags", timeout=timeout)
            if resp.status_code == 200:
                models = [m.get("name", "") for m in resp.json().get("models", [])]
                base_match = any(m == self.model or m.startswith(f"{self.model}:") for m in models)
                ollama_info.update(
                    {
                        "connected": True,
                        "available_models": models,
                        "model_available": base_match,
                    }
                )
            else:
                ollama_info["error"] = f"HTTP {resp.status_code}"
        except Exception as exc:
            ollama_info["error"] = str(exc)

        active_provider = (
            "gemini"
            if (self.provider in ("auto", "gemini") and gemini_info["configured"])
            else ("ollama" if ollama_info["connected"] else "rag-grounded")
        )
        return {
            **ollama_info,
            "active_provider": active_provider,
            "gemini": gemini_info,
        }

    def _generate_with_gemini(
        self,
        user_message: str,
        store_context: str,
        history_text: str,
        timeout: float,
    ) -> tuple[str | None, str | None]:
        """Call Google Gemini via LangChain ChatGoogleGenerativeAI with google-genai fallback."""
        faq_and_training = STORE_FAQ_CONTEXT
        if self._training_guide:
            faq_and_training = f"{STORE_FAQ_CONTEXT}\n\n{self._training_guide}"

        candidates = [self.gemini_model]
        for fallback_model in ("gemini-3.5-flash-lite", "gemini-flash-latest"):
            if fallback_model not in candidates:
                candidates.append(fallback_model)

        last_err = None
        for model_name in candidates:
            try:
                from langchain_google_genai import ChatGoogleGenerativeAI

                llm = ChatGoogleGenerativeAI(
                    model=model_name,
                    google_api_key=self.gemini_api_key,
                    temperature=0.2,
                    max_output_tokens=600,
                    timeout=timeout,
                )
                chain = self._prompt | llm
                ai_msg = chain.invoke(
                    {
                        "faq_context": faq_and_training,
                        "store_context": store_context,
                        "history": history_text or "None",
                        "user_message": user_message,
                    }
                )
                content = getattr(ai_msg, "content", "")
                if isinstance(content, list):
                    content = "\n".join(
                        part.get("text", str(part)) if isinstance(part, dict) else str(part)
                        for part in content
                    )
                text = (content or "").strip()
                if text:
                    self.gemini_model = model_name
                    return text, None
            except Exception as lc_exc:
                try:
                    from google import genai
                    from google.genai import types

                    client = genai.Client(api_key=self.gemini_api_key)
                    prompt_msgs = self._prompt.format_messages(
                        faq_context=faq_and_training,
                        store_context=store_context,
                        history=history_text or "None",
                        user_message=user_message,
                    )
                    sys_text = prompt_msgs[0].content
                    user_text = prompt_msgs[1].content
                    resp = client.models.generate_content(
                        model=model_name,
                        contents=user_text,
                        config=types.GenerateContentConfig(
                            system_instruction=sys_text,
                            temperature=0.2,
                            max_output_tokens=600,
                        ),
                    )
                    text = (getattr(resp, "text", "") or "").strip()
                    if text:
                        self.gemini_model = model_name
                        return text, None
                    last_err = "Empty Gemini response"
                except Exception as sdk_exc:
                    last_err = f"{lc_exc} | {sdk_exc}"

        return None, last_err or "Empty Gemini response"

    def _generate_with_ollama(
        self,
        user_message: str,
        store_context: str,
        history_text: str,
        timeout: float,
    ) -> tuple[str | None, str | None]:
        health = self.check_health(timeout=1.5)
        if not health["connected"]:
            return None, health.get("error") or "Ollama server unavailable"

        avail = health.get("available_models") or []
        active_model = self.model if health.get("model_available") else (avail[0] if avail else self.model)

        try:
            llm = ChatOllama(
                base_url=self.base_url,
                model=active_model,
                temperature=0.2,
                num_predict=450,
                client_kwargs={"timeout": timeout},
            )
            chain = self._prompt | llm
            ai_msg = chain.invoke(
                {
                    "faq_context": STORE_FAQ_CONTEXT,
                    "store_context": store_context,
                    "history": history_text or "None",
                    "user_message": user_message,
                }
            )
            content = (getattr(ai_msg, "content", "") or "").strip()
            if content:
                return content, None
            return None, "Empty response from Ollama"
        except Exception as exc:
            return None, str(exc)

    def generate(
        self,
        user_message: str,
        store_context: str,
        history_text: str = "",
        timeout: float = 25.0,
    ) -> tuple[str | None, str, str | None]:
        """Generate grounded reply using Gemini (if configured) or Ollama, returning (text, provider, error)."""
        last_error = None

        if self.provider in ("auto", "gemini") and self.has_valid_gemini_key():
            text, err = self._generate_with_gemini(user_message, store_context, history_text, timeout)
            if text:
                return text, "gemini", None
            last_error = err

        if self.provider in ("auto", "ollama"):
            text, err = self._generate_with_ollama(user_message, store_context, history_text, timeout)
            if text:
                return text, "ollama", None
            last_error = last_error or err

        return None, "rag-grounded", last_error


# Backward-compatible alias
OllamaLLMService = HybridLLMService
