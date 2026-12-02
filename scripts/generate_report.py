#!/usr/bin/env python3
"""定时报告生成脚本 — 可配合 cron 定时执行。

用法:
  python3 scripts/generate_report.py [--city 成都] [--days 7] [--format markdown]
  python3 scripts/generate_report.py --city 成都 --days 7 --format html

Cron 示例:
  # 每周一 9:00 生成周报
  0 9 * * 1 cd /path/to/job-market-analytics && .venv/bin/python3 scripts/generate_report.py --city 成都 --days 7
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.analytics.report_generator import ReportGenerator


def main():
    parser = argparse.ArgumentParser(description="生成岗位市场分析报告")
    parser.add_argument("--city", default="成都", help="重点关注城市")
    parser.add_argument("--days", type=int, default=7, help="时间窗口（天）")
    parser.add_argument("--format", choices=["markdown", "html"], default="markdown")
    parser.add_argument("--output", default=None, help="输出文件名（默认自动生成）")
    args = parser.parse_args()

    db_path = ROOT / "data" / "processed" / "jobs.db"
    if not db_path.exists():
        print(f"❌ 数据库不存在: {db_path}")
        sys.exit(1)

    rg = ReportGenerator(db_path)

    print(f"📊 正在生成报告（城市={args.city}, 天数={args.days}, 格式={args.format}）...")
    content = rg.generate(
        focus_city=args.city,
        output_format=args.format,
        days=args.days,
    )

    ext = "md" if args.format == "markdown" else "html"
    if args.output:
        filename = args.output
    else:
        prefix = "weekly" if args.days <= 14 else "monthly"
        filename = f"{prefix}_report_{datetime.now().strftime('%Y%m%d')}.{ext}"

    path = rg.save_report(content, filename)
    print(f"✅ 报告已保存: {path}")
    print(f"   大小: {len(content):,} 字符")


if __name__ == "__main__":
    main()
