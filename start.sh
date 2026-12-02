#!/bin/bash
# Streamlit 稳定启动脚本 — 解决 WebSocket 断连问题

cd "/Users/yangyuxiao/codes/job-market-analytics"

# 确保 Ollama 在运行
if ! pgrep -x ollama > /dev/null; then
    echo "🚀 启动 Ollama..."
    ollama serve > /dev/null 2>&1 &
    sleep 2
fi

echo "🚀 启动 Streamlit..."
.venv/bin/streamlit run app.py \
    --server.port 8501 \
    --server.headless true \
    --server.runOnSave false \
    --server.fileWatcherType none \
    --browser.gatherUsageStats false \
    --server.enableXsrfProtection false \
    --server.enableCORS false \
    --server.maxUploadSize 200 \
    --server.enableWebsocketCompression true

# 这些参数的作用：
#   headless          — 不弹浏览器
#   runOnSave false   — 不改文件就重载（避免断连）
#   fileWatcherType   — 关闭文件监听（省资源）
#   enableCORS false  — 减少跨域开销
#   ws压缩             — WebSocket 数据压缩
