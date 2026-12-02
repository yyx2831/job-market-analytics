"""
core/embeddings.py — 向量编码（sentence-transformers 优先 / Ollama fallback）
"""
import os
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["SENTENCE_TRANSFORMERS_HOME"] = os.path.expanduser("~/.cache/huggingface")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
for _k in ("NO_PROXY", "no_proxy"):
    os.environ[_k] = os.environ.get(_k, "") + ",localhost,127.0.0.1"

from langchain_community.embeddings import HuggingFaceBgeEmbeddings
from .config import OLLAMA_BASE_URL, OLLAMA_EMBED_MODEL


def get_sentence_embeddings():
    """
    使用 HuggingFace sentence-transformers
    模型: BAAI/bge-small-zh-v1.5 (中文优化，512维)
    M4 CPU 运行，无需网络
    """
    from sentence_transformers import SentenceTransformer
    # 直接用原生 ST 加载本地缓存，不走 LangChain 的在线检查
    model = SentenceTransformer(
        "BAAI/bge-small-zh-v1.5",
        device="cpu",
    )
    
    # 包装成 LangChain 兼容的 embedding
    from langchain_core.embeddings import Embeddings
    
    class STWrapper(Embeddings):
        def __init__(self, model):
            self.model = model
        def embed_documents(self, texts):
            return self.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True).tolist()
        def embed_query(self, text):
            return self.model.encode([text], normalize_embeddings=True, convert_to_numpy=True)[0].tolist()
    
    return STWrapper(model)


def get_ollama_embeddings(model: str = OLLAMA_EMBED_MODEL):
    """Ollama fallback（需 ollama serve 运行）
    使用原生 ollama SDK 包装，分批处理避免连接超时
    """
    from langchain_core.embeddings import Embeddings
    import ollama
    import time
    
    client = ollama.Client(host=OLLAMA_BASE_URL)
    
    class OllamaEmbeddingsWrapper(Embeddings):
        def _embed_batch(self, texts, batch_size=50):
            all_embeds = []
            for i in range(0, len(texts), batch_size):
                batch = texts[i:i+batch_size]
                for attempt in range(3):
                    try:
                        res = client.embed(model=model, input=batch)
                        all_embeds.extend(res["embeddings"])
                        break
                    except Exception as e:
                        if attempt < 2:
                            time.sleep(2 * (attempt + 1))
                        else:
                            raise
                # 小间隔避免压垮 Ollama
                if i + batch_size < len(texts):
                    time.sleep(0.2)
            return all_embeds
        
        def embed_documents(self, texts):
            return self._embed_batch(texts)
        def embed_query(self, text):
            res = client.embed(model=model, input=[text])
            return res["embeddings"][0]
    
    return OllamaEmbeddingsWrapper()


# 默认使用 Ollama embedding（本地运行，无需网络，稳定可靠）
get_default_embeddings = get_ollama_embeddings
