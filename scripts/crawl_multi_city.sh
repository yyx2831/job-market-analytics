#!/usr/bin/env bash
# 多城市 51job xbrowser 顺序采集脚本
# 避免多个 xbrowser 进程冲突，一个城市一个城市顺序跑

set -e

ROOT="/Users/yangyuxiao/codes/job-market-analytics"
LOG_DIR="/tmp"
source "$ROOT/.venv/bin/activate"

KEYWORDS=("Python" "Java" "数据分析" "算法" "前端")
LIMIT=1000

CITIES=("成都" "上海" "北京" "深圳" "杭州" "广州" "南京" "武汉" "西安" "重庆")

for CITY in "${CITIES[@]}"; do
  LOG="$LOG_DIR/crawl_${CITY}_2026-07-19.log"
  echo "$(date '+%Y-%m-%d %H:%M:%S') 开始采集 $CITY" | tee -a "$LOG"
  python3 "$ROOT/scripts/run_spider.py" \
    --source job51_xbrowser \
    --city "$CITY" \
    --keywords "${KEYWORDS[@]}" \
    --limit "$LIMIT" \
    >> "$LOG" 2>&1
  echo "$(date '+%Y-%m-%d %H:%M:%S') $CITY 采集完成" | tee -a "$LOG"
  echo "--- 等待 30s 切换城市 ---" | tee -a "$LOG"
  sleep 30
done

echo "$(date '+%Y-%m-%d %H:%M:%S') 所有城市采集完成"
