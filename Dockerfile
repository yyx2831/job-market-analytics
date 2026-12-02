# ── Job Market Analytics ──
# Multi-service Docker: Streamlit + FastAPI + Ollama + Nginx

FROM python:3.11-slim

WORKDIR /app

# 系统依赖（含 Chrome for xbrowser 采集）
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ curl unzip \
    fonts-noto-cjk fonts-noto-cjk-extra \
    && rm -rf /var/lib/apt/lists/*

# Python 依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir fastapi uvicorn

# 应用代码
COPY . .

# 数据目录
RUN mkdir -p /app/data/processed /app/data/raw /app/reports /app/logs /app/src/chroma_db

EXPOSE 8501 8502

CMD ["echo", "Use docker-compose.yml to start services"]
