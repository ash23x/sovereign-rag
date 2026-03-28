"""
Sovereign RAG — Configuration
All paths via environment variables. Docker-ready from birth.
"""
import os
from dotenv import load_dotenv

# Load .env from project root
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env'))


class Config:
    # Paths — override via env vars for Docker
    CORPUS_PATH = os.environ.get("SRAG_CORPUS", os.path.join(os.path.dirname(os.path.dirname(__file__)), "corpus"))
    CHROMA_PATH = os.environ.get("SRAG_CHROMA", os.path.join(os.path.dirname(os.path.dirname(__file__)), "chromadb"))
    PDF_ROOTS = os.environ.get("SRAG_PDF_ROOTS", CORPUS_PATH).split(";")
    MANIFEST_PATH = os.environ.get("SRAG_MANIFEST", os.path.join(os.path.dirname(os.path.dirname(__file__)), "manifest.json"))

    # Ollama (local inference)
    OLLAMA_URL = os.environ.get("SRAG_OLLAMA_URL", "http://localhost:11434")
    EMBED_MODEL = os.environ.get("SRAG_EMBED_MODEL", "nomic-embed-text:latest")
    CHAT_MODEL = os.environ.get("SRAG_CHAT_MODEL", "llama3.1:8b")
    EMBED_DIM = 768  # Nomic v1.5 output dimensions

    # Anthropic Cloud (optional — when you want the big brain)
    ANTHROPIC_KEY = os.environ.get("SRAG_ANTHROPIC_KEY") or os.environ.get("ANTHROPIC_API_KEY", "")
    CLOUD_DEFAULT_MODEL = os.environ.get("SRAG_CLOUD_MODEL", "claude-sonnet-4-6")

    # ChromaDB collection names
    PAPERS_COLLECTION = "srag_papers"
    CHUNKS_COLLECTION = "srag_chunks"

    # Search defaults
    DEFAULT_RESULTS = 5
    MIN_SIMILARITY = 0.55
    CHUNK_SIZE = 500
    CHUNK_OVERLAP = 50

    # Crawler — exclude system dirs
    EXCLUDE_DIRS = {"__pycache__", ".git", ".DS_Store"}

    # API
    API_HOST = os.environ.get("SRAG_API_HOST", "0.0.0.0")
    API_PORT = int(os.environ.get("SRAG_API_PORT", "8500"))


config = Config()
