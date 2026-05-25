"""LLM provider factory — OpenAI, Groq, ya local Ollama."""

from __future__ import annotations

import os

from langchain_core.language_models import BaseChatModel


def get_provider() -> str:
    return os.getenv("LLM_PROVIDER", "groq").strip().lower()


def validate_chat_config(provider: str | None = None) -> str:
    """Chat mode ke liye config check. Provider name return karta hai."""
    provider = (provider or get_provider()).lower()

    if provider == "openai":
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError(
                "OpenAI: set a valid OPENAI_API_KEY in your .env file.\n"
                "Or switch provider: LLM_PROVIDER=groq / ollama"
            )
    elif provider == "groq":
        key = os.getenv("GROQ_API_KEY", "").strip()
        if not key or "your-key" in key or key == "gsk-your-key-here":
            raise RuntimeError(
                "Groq: set a valid GROQ_API_KEY in your .env file.\n"
                "Get a free key: https://console.groq.com/keys"
            )
        if not key.startswith("gsk_"):
            raise RuntimeError(
                "Groq API key must start with 'gsk_'. Check your copy-paste in .env."
            )
    elif provider in {"ollama", "local"}:
        pass  # local server, API key nahi chahiye
    else:
        raise RuntimeError(
            f"Unknown LLM_PROVIDER='{provider}'. "
            "Use: openai | groq | ollama"
        )

    return provider


def get_llm(provider: str | None = None) -> BaseChatModel:
    """Env / argument se sahi LangChain chat model return karein."""
    provider = (provider or get_provider()).lower()

    if provider == "groq":
        from langchain_groq import ChatGroq

        return ChatGroq(
            model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
            temperature=0,
            api_key=os.getenv("GROQ_API_KEY", "").strip(),
        )

    if provider in {"ollama", "local"}:
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=os.getenv("OLLAMA_MODEL", "llama3.2"),
            base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
            temperature=0,
        )

    # default: openai
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        temperature=0,
        api_key=os.getenv("OPENAI_API_KEY"),
    )


def provider_label(provider: str | None = None) -> str:
    p = (provider or get_provider()).lower()
    if p == "groq":
        return f"Groq ({os.getenv('GROQ_MODEL', 'llama-3.3-70b-versatile')})"
    if p in {"ollama", "local"}:
        return f"Ollama ({os.getenv('OLLAMA_MODEL', 'llama3.2')})"
    return f"OpenAI ({os.getenv('OPENAI_MODEL', 'gpt-4o-mini')})"
