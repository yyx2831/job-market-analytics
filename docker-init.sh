#!/bin/bash
# Docker 环境初始化 — 拉取 Ollama 模型
# 用法: docker exec -it job-market-analytics-ollama-1 bash /init.sh
# 或: docker compose exec ollama bash /init.sh

set -e

echo "📦 拉取 qwen2.5:7b 模型..."
ollama pull qwen2.5:7b

echo "📦 拉取 nomic-embed-text 嵌入模型..."
ollama pull nomic-embed-text

echo "✅ 模型拉取完成"
echo ""
echo "可用模型:"
ollama list
