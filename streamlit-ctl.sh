#!/bin/bash
# Streamlit 服务管理脚本
# 用法: bash streamlit-ctl.sh {start|stop|restart|status|logs}

SERVICE="com.jobmarket.streamlit"
PLIST="$HOME/Library/LaunchAgents/${SERVICE}.plist"

case "${1:-status}" in
  start)
    launchctl load "$PLIST"
    sleep 3
    echo "✅ 已启动: http://localhost:8501"
    ;;
  stop)
    launchctl unload "$PLIST"
    lsof -ti:8501 | xargs kill -9 2>/dev/null
    echo "🛑 已停止"
    ;;
  restart)
    launchctl unload "$PLIST" 2>/dev/null
    lsof -ti:8501 | xargs kill -9 2>/dev/null
    sleep 2
    launchctl load "$PLIST"
    sleep 3
    echo "✅ 已重启: http://localhost:8501"
    ;;
  status)
    if lsof -ti:8501 > /dev/null 2>&1; then
      echo "✅ 运行中 — http://localhost:8501"
      echo "进程: $(lsof -ti:8501 | head -1)"
    else
      echo "❌ 未运行"
    fi
    ;;
  logs)
    tail -f "/Users/yangyuxiao/codes/job-market-analytics/logs/streamlit.log"
    ;;
  *)
    echo "用法: bash streamlit-ctl.sh {start|stop|restart|status|logs}"
    ;;
esac
