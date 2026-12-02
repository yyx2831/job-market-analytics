#!/usr/bin/env python3
"""每日岗位推送 — 采集后自动扫描新岗位，输出推送内容供 cron 投递。

用法:
  python scripts/daily_push.py
  python scripts/daily_push.py --hours 48

退出码:
  0 = 有新岗位或正常无新岗位
  1 = 异常
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.analytics.job_pusher import run_push_scan, PRESET_SUBSCRIPTIONS, Subscription

DB_PATH = ROOT / "data" / "processed" / "jobs.db"
REPORT_DIR = ROOT / "data" / "processed" / "reports"


def main():
    import argparse

    parser = argparse.ArgumentParser(description="每日岗位推送")
    parser.add_argument("--hours", type=int, default=24, help="回溯小时数")
    args = parser.parse_args()

    print(f"📡 每日岗位推送 @ {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"   回溯窗口: {args.hours}h")
    print(f"   数据库: {DB_PATH}")
    print("=" * 60)

    if not DB_PATH.exists():
        print("❌ 数据库不存在")
        sys.exit(1)

    result = run_push_scan(DB_PATH, hours=args.hours)

    print(f"\n总新增匹配: {result['total_new']} 条")
    print(f"推送投递数: {len(result['pushed_ids'])} 条")

    for sub_result in result["subscriptions"]:
        print(f"\n{'='*50}")
        print(f"📋 {sub_result['name']}: {sub_result['new_count']} 条")
        print(sub_result["content"])

    # 保存报告
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORT_DIR / f"daily_push_{datetime.now().strftime('%Y%m%d_%H%M')}.json"

    # 序列化（content 太长截断）
    report = {
        "timestamp": result["timestamp"],
        "total_new": result["total_new"],
        "pushed_count": len(result["pushed_ids"]),
        "subscriptions": [
            {
                "name": s["name"],
                "new_count": s["new_count"],
                "job_ids": s["job_ids"],
            }
            for s in result["subscriptions"]
        ],
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\n📄 报告: {report_path}")

    # 输出合并推送内容（供 cron agentTurn 使用）
    print("\n" + "=" * 60)
    print("📝 推送内容（供投递）")
    print("=" * 60)

    push_contents = []
    for sub_result in result["subscriptions"]:
        if sub_result["new_count"] > 0:
            push_contents.append(sub_result["content"])

    if push_contents:
        merged = "\n\n---\n\n".join(push_contents)
        print(merged)
    else:
        print("今日暂无匹配新岗位 ✅")

    sys.exit(0)


if __name__ == "__main__":
    main()
