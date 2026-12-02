"""
core/config.py — 配置管理
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# Paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
JOBS_DB_PATH = os.getenv(
    "JOBS_DB_PATH",
    str(PROJECT_ROOT / "data" / "processed" / "jobs.db")
)
CHROMA_PERSIST_DIR = os.getenv(
    "CHROMA_PERSIST_DIR",
    str(PROJECT_ROOT / "data" / "chroma_db")
)

# Ollama — 优先 OLLAMA_BASE_URL, 兼容 OLLAMA_HOST (docker-compose 设)
_ollama_default = os.getenv("OLLAMA_HOST", "http://localhost:11434")
if _ollama_default and not _ollama_default.startswith("http"):
    _ollama_default = f"http://{_ollama_default}"
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", _ollama_default)
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")

# RAG
TOP_K = int(os.getenv("TOP_K", "5"))
MAX_CONTEXT_JOBS = int(os.getenv("MAX_CONTEXT_JOBS", "10"))

# API
API_PORT = int(os.getenv("API_PORT", "8502"))
STREAMLIT_PORT = int(os.getenv("STREAMLIT_PORT", "8501"))
