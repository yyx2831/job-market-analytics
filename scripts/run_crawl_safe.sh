#!/bin/bash
# 安全启动爬虫 —— 确保 Chrome CDP 就绪后再跑每日采集
# 由 launchd com.jobmarket.crawl 调用（每天 09:00 + 开机触发）
#
# 2026-11-16 改动：CDP 不可用时，用独立 profile 启动专用 Chrome
# （--user-data-dir=.chrome-cdp-profile，不动用户日常浏览器），采集结束后关闭。
set -euo pipefail

PROJECT_ROOT="/Users/yangyuxiao/codes/job-market-analytics"
LOG="$PROJECT_ROOT/logs/crawl_safe.log"
MAX_WAIT=120  # 最多等 Chrome 就绪 2 分钟
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PROFILE="$PROJECT_ROOT/.chrome-cdp-profile"
STARTED_CHROME=""

echo "$(date '+%Y-%m-%d %H:%M:%S') crawl triggered" >> "$LOG"

cleanup() {
    if [ -n "$STARTED_CHROME" ]; then
        echo "$(date '+%H:%M:%S') closing dedicated chrome (pid $STARTED_CHROME)" >> "$LOG"
        kill "$STARTED_CHROME" 2>/dev/null || true
        sleep 2
        kill -9 "$STARTED_CHROME" 2>/dev/null || true
    fi
}
trap cleanup EXIT

# ── 1. 确认 GUI 会话可用 ────────────────────────────────────────
if ! pgrep -x "loginwindow" > /dev/null 2>&1; then
    echo "$(date '+%H:%M:%S') no GUI session (loginwindow not found), abort" >> "$LOG"
    exit 0
fi
echo "$(date '+%H:%M:%S') GUI session detected" >> "$LOG"

# ── 2. 确保 CDP 端口就绪（没有就用专用 profile 起一个）──────────
ELAPSED=0
while [ "$ELAPSED" -lt "$MAX_WAIT" ]; do
    # 注意：lsof 的 COMMAND 列会被截断成 "Google"，所以直接判断端口是否在监听
    if lsof -iTCP:9222 -sTCP:LISTEN -n -P >/dev/null 2>&1; then
        echo "$(date '+%H:%M:%S') Chrome CDP ready (waited ${ELAPSED}s)" >> "$LOG"
        break
    fi
    if [ "$ELAPSED" -eq 0 ]; then
        if [ -x "$CHROME" ]; then
            echo "$(date '+%H:%M:%S') starting dedicated chrome with CDP profile" >> "$LOG"
            "$CHROME" --user-data-dir="$PROFILE" --remote-debugging-port=9222 \
                --no-first-run --no-default-browser-check --headless=new \
                about:blank >"$PROJECT_ROOT/logs/chrome-cdp.out.log" 2>&1 &
            STARTED_CHROME=$!
        else
            echo "$(date '+%H:%M:%S') Chrome not found, waiting for CDP..." >> "$LOG"
        fi
    fi
    sleep 5
    ELAPSED=$((ELAPSED + 5))
done

if [ "$ELAPSED" -ge "$MAX_WAIT" ]; then
    echo "$(date '+%H:%M:%S') Chrome CDP not available after ${MAX_WAIT}s, aborting crawl" >> "$LOG"
    exit 0
fi

# ── 3. 执行实际爬虫脚本 ───────────────────────────────────────
echo "$(date '+%H:%M:%S') starting daily_crawl_v2.py..." >> "$LOG"
cd "$PROJECT_ROOT"
.venv/bin/python scripts/daily_crawl_v2.py >> "$PROJECT_ROOT/logs/crawl.log" 2>&1
EXIT_CODE=$?
echo "$(date '+%H:%M:%S') crawl finished with exit=$EXIT_CODE" >> "$LOG"
exit 0  # launchd 始终用 exit 0，避免 plist 反复重试
