"""Settings and model clients for V2.0. All model calls go through OpenRouter."""
import os
from pathlib import Path

# Use the operating system's certificate store for HTTPS (Windows, macOS). Without this, Python checks
# certificates against its own bundle and fails with "Connection error." behind antivirus or company
# networks that inspect HTTPS traffic, even when curl and the browser work.
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "market_events.db"
CHROMA_DIR = ROOT / "data" / "chroma"
GRAPH_PATH = ROOT / "data" / "knowledge_graph.json"
COLLECTION = "market_events_text"

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
CHAT_MODEL = os.getenv("CHAT_MODEL", "openai/gpt-4.1-mini")
EMBED_MODEL = os.getenv("EMBED_MODEL", "openai/text-embedding-3-small")

CHUNK_SIZE = 900        # characters (~200 tokens): one event briefing section per chunk
CHUNK_OVERLAP = 120
TOP_K = 6               # chunks passed to the answer model after hybrid fusion


def api_key() -> str:
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        try:
            import streamlit as st
            key = st.secrets.get("OPENROUTER_API_KEY")
        except Exception:
            key = None
    if not key:
        raise RuntimeError("Set OPENROUTER_API_KEY (environment variable or .streamlit/secrets.toml).")
    # A pasted key often carries a space, line break or quotes: in a header they make the request fail
    # with "Connection error." before it leaves the machine.
    key = key.strip().strip('"').strip("'").strip("<>").strip()
    if not key.isascii() or any(c.isspace() for c in key):
        raise RuntimeError("OPENROUTER_API_KEY contains a space, line break or non-ASCII character. Set it again.")
    return key


def get_llm(temperature: float = 0.0):
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=CHAT_MODEL, base_url=OPENROUTER_BASE, api_key=api_key(),
                      temperature=temperature, timeout=60, max_retries=2, max_tokens=1200)


def get_embeddings(model: str | None = None):
    from langchain_openai import OpenAIEmbeddings
    # check_embedding_ctx_length=False sends raw strings (OpenRouter does not accept token arrays).
    return OpenAIEmbeddings(model=model or EMBED_MODEL, base_url=OPENROUTER_BASE, api_key=api_key(),
                            check_embedding_ctx_length=False, chunk_size=128)
