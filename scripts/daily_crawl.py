#!/usr/bin/env python3
"""每日定时采集脚本 — mobile_51job + 数据库统计 + 告警摘要。

用法:
  python scripts/daily_crawl.py
  python scripts/daily_crawl.py --keywords Python Java --limit-per-kw 30

流程:
  1. 调用 mobile_51job 采集（默认 10 关键词 × 40 条）
  2. 统计采集结果（新增/失败/0条）
  3. 查询数据库最新状态
  4. 输出 JSON 摘要（供 cron 告警使用）

退出码:
  0 = 成功
  1 = 部分失败（成功率 < 80%）
  2 = 严重失败（全部失败或异常）
"""

from __future__ import annotations

import json
import logging
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("daily_crawl")

from scripts.run_spider import run_job51_mobile, DEFAULT_KEYWORDS, DB_PATH


def get_db_stats(db_path: Path) -> dict:
    """查询数据库当前状态。"""
    if not db_path.exists():
        return {"error": "数据库不存在"}

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row

    stats = {}

    # 总记录数
    stats["total_jobs"] = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]

    # 成都记录数
    stats["chengdu_jobs"] = conn.execute(
        "SELECT COUNT(*) FROM jobs WHERE city = '成都'"
    ).fetchone()[0]

    # 今日新增
    today = datetime.now().strftime("%Y-%m-%d")
    stats["today_new"] = conn.execute(
        "SELECT COUNT(*) FROM jobs WHERE crawl_time LIKE ?", (f"{today}%",)
    ).fetchone()[0]

    # 有薪资的记录
    stats["with_salary"] = conn.execute(
        "SELECT COUNT(*) FROM jobs WHERE salary_avg > 0"
    ).fetchone()[0]

    # 来源分布
    rows = conn.execute(
        "SELECT source, COUNT(*) as cnt FROM jobs GROUP BY source ORDER BY cnt DESC LIMIT 10"
    ).fetchall()
    stats["sources"] = {r["source"]: r["cnt"] for r in rows}

    # 最近 7 天每日采集量
    rows = conn.execute("""
        SELECT DATE(crawl_time) as date, COUNT(*) as cnt
        FROM jobs
        WHERE crawl_time >= DATE('now', '-7 days')
        GROUP BY DATE(crawl_time)
        ORDER BY date DESC
    """).fetchall()
    stats["last_7_days"] = {r["date"]: r["cnt"] for r in rows}

    # 成都均薪
    row = conn.execute(
        "SELECT AVG(salary_avg) as avg, COUNT(*) as cnt FROM jobs WHERE city='成都' AND salary_avg > 0"
    ).fetchone()
    stats["chengdu_avg_salary"] = round(row["avg"], 0) if row["avg"] else 0
    stats["chengdu_salary_count"] = row["cnt"]

    conn.close()
    return stats


def main():
    import argparse

    parser = argparse.ArgumentParser(description="每日定时采集")
    parser.add_argument("--keywords", nargs="+", default=DEFAULT_KEYWORDS)
    parser.add_argument("--limit-per-kw", type=int, default=40)
    parser.add_argument("--delay", type=float, default=3.0)
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument("--no-crawl", action="store_true", help="跳过采集，仅输出数据库统计")
    args = parser.parse_args()

    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info(f"📅 每日采集任务启动 @ {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"关键词: {args.keywords}")
    logger.info(f"每词上限: {args.limit_per_kw}")
    logger.info("=" * 60)

    crawl_result = {"started_at": start_time.isoformat()}

    if not args.no_crawl:
        try:
            jobs = run_job51_mobile(
                city="成都",
                keywords=args.keywords,
                limit=args.limit_per_kw * len(args.keywords),
                delay=args.delay,
                retries=args.retries,
            )

            crawl_result["collected"] = len(jobs)
            crawl_result["status"] = "success"

            # 判断成功率
            if len(jobs) == 0:
                crawl_result["status"] = "zero_results"
                crawl_result["alert"] = "⚠️ 采集返回 0 条结果，可能被反爬或页面结构变更"
            elif len(jobs) < args.limit_per_kw * len(args.keywords) * 0.5:
                crawl_result["status"] = "low_yield"
                crawl_result["alert"] = f"⚠️ 采集量偏低: {len(jobs)}/{args.limit_per_kw * len(args.keywords)}"

        except Exception as e:
            logger.error(f"❌ 采集异常: {e}", exc_info=True)
            crawl_result["status"] = "error"
            crawl_result["error"] = str(e)
            crawl_result["alert"] = f"❌ 采集异常: {type(e).__name__}: {e}"
    else:
        crawl_result["status"] = "skipped"

    end_time = datetime.now()
    duration = (end_time - start_time).total_seconds()

    # 数据库统计
    db_stats = get_db_stats(DB_PATH)

    summary = {
        "crawl": crawl_result,
        "db_stats": db_stats,
        "duration_seconds": round(duration, 1),
        "finished_at": end_time.isoformat(),
    }

    # 输出 JSON 摘要到 stdout（供 cron 读取）
    print("\n" + "=" * 60)
    print("📊 采集摘要 (JSON)")
    print("=" * 60)
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    # 写入文件
    report_path = ROOT / "data" / "processed" / "reports" / f"daily_crawl_{start_time.strftime('%Y%m%d')}.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    logger.info(f"摘要已保存: {report_path}")

    # 退出码
    status = crawl_result.get("status")
    if status in ("error", "zero_results"):
        sys.exit(2)
    elif status == "low_yield":
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
