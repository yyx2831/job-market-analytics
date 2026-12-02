"""
core/llm_client.py — Ollama LLM 客户端
"""
import os
# 绕过系统代理（某些机器有 Privoxy/Charles 等拦截 localhost）
for _k in ("NO_PROXY", "no_proxy"):
    os.environ[_k] = os.environ.get(_k, "") + ",localhost,127.0.0.1"

from langchain_ollama import ChatOllama
from .config import OLLAMA_BASE_URL, OLLAMA_MODEL


def get_llm(
    model: str = OLLAMA_MODEL,
    temperature: float = 0.3,
    streaming: bool = True,
) -> ChatOllama:
    """
    获取 Ollama Chat 模型
    
    Args:
        model: 模型名称，默认 qwen2.5:7b
        temperature: 创造性（0=确定，1=随机）
        streaming: 是否流式输出
    """
    return ChatOllama(
        model=model,
        base_url=OLLAMA_BASE_URL,
        temperature=temperature,
        streaming=streaming,
        # M4 Mac Mini 资源配置
        options={
            "num_ctx": 8192,       # 上下文窗口
            "num_gpu": 10,         # 使用全部 GPU 核心
            "num_thread": 6,       # CPU 线程
        },
    )


def check_ollama_health() -> dict:
    """
    检查 Ollama 服务健康状态
    """
    import requests

    try:
        r = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5)
        if r.status_code == 200:
            models = r.json().get("models", [])
            return {
                "status": "healthy",
                "models": [m["name"] for m in models],
                "count": len(models),
            }
    except Exception as e:
        return {"status": "error", "error": str(e)}

    return {"status": "unknown"}


# 默认模型
DEFAULT_LLM = get_llm()
