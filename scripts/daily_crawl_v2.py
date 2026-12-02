#!/usr/bin/env python3
"""每日岗位采集 v2 — 51job mobile + 腾讯 API + 岗位失效检测。

用法:
  python3 scripts/daily_crawl_v2.py
  python3 scripts/daily_crawl_v2.py --no-crawl  # 仅统计
  python3 scripts/daily_crawl_v2.py --skip-51job --skip-tencent

流程:
  1. 51job mobile 采集（成都，10 关键词 × 40 条）
  2. 腾讯 API 采集（成都全量）
  3. 岗位失效检测（>30 天自动标记 is_active=0）
  4. 输出 JSON 摘要
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("daily_crawl_v2")

DB_PATH = ROOT / "data" / "processed" / "jobs.db"
RAW_DIR = ROOT / "data" / "raw"
VENV_PYTHON = str(ROOT / ".venv" / "bin" / "python3")

DEFAULT_KEYWORDS = [
    "前端", "Python", "Java", "数据分析", "产品经理",
    "测试", "运维", "UI设计", "人工智能", "运营",
]

# ── 51job mobile 采集 ──────────────────────────────────────

def crawl_51job_mobile(keywords: list[str], limit_per_kw: int = 40) -> dict:
    """调用 51job mobile 采集器。"""
    logger.info("📡 开始 51job mobile 采集...")
    try:
        from scripts.run_spider import run_job51_mobile
        jobs = run_job51_mobile(
            city="成都",
            keywords=keywords,
            limit=limit_per_kw * len(keywords),
            delay=3.0,
            retries=2,
        )
        return {
            "source": "job51_mobile",
            "collected": len(jobs),
            "status": "success" if len(jobs) > 0 else "zero_results",
        }
    except Exception as e:
        logger.error(f"51job mobile 采集异常: {e}")
        return {
            "source": "job51_mobile",
            "collected": 0,
            "status": "error",
            "error": str(e),
        }


# ── 腾讯 API 采集 ──────────────────────────────────────────

def crawl_tencent_api() -> dict:
    """采集腾讯招聘 API 成都岗位。"""
    logger.info("📡 开始腾讯 API 采集...")
    script = ROOT / "scripts" / "fetch_tencent_chengdu.sh"
    if not script.exists():
        return {"source": "tencent_api", "collected": 0, "status": "script_not_found"}

    try:
        result = subprocess.run(
            ["bash", str(script)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )
        # 解析输出
        output = result.stdout + result.stderr
        # 找 "Total chengdu posts: N" 行
        total = 0
        for line in output.split("\n"):
            if "Total chengdu posts:" in line:
                total = int(line.split(":")[-1].strip())
                break

        if total > 0:
            # 入库
            jsonl_path = RAW_DIR / "tencent_chengdu.jsonl"
            imported = import_tencent_to_db(jsonl_path)
            return {
                "source": "tencent_api",
                "collected": total,
                "imported": imported,
                "status": "success",
            }
        return {
            "source": "tencent_api",
            "collected": 0,
            "status": "zero_results",
        }
    except subprocess.TimeoutExpired:
        return {"source": "tencent_api", "collected": 0, "status": "timeout"}
    except Exception as e:
        logger.error(f"腾讯 API 采集异常: {e}")
        return {"source": "tencent_api", "collected": 0, "status": "error", "error": str(e)}


def import_tencent_to_db(jsonl_path: Path) -> int:
    """将腾讯 JSONL 导入数据库。"""
    if not jsonl_path.exists():
        return 0

    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    inserted = 0

    with open(jsonl_path) as f:
        for line in f:
            try:
                p = json.loads(line)
            except json.JSONDecodeError:
                continue

            # 检查是否已存在（用 source_job_id 去重）
            post_id = str(p.get("PostId", ""))
            if not post_id:
                continue

            existing = cur.execute(
                "SELECT id FROM jobs WHERE source='tencent_api' AND source_job_id=?",
                (post_id,)
            ).fetchone()
            if existing:
                continue

            # 解析薪资
            salary_text = p.get("RecruitPostName", "")  # 腾讯 API 无独立薪资字段
            salary_min = salary_max = salary_avg = 0.0

            title = p.get("RecruitPostName", "")
            company = "腾讯"
            city = "成都"
            category = p.get("CategoryName", "")
            responsibility = p.get("Responsibility", "")
            requirement = p.get("Requirement", "")
            description = f"{responsibility}\n\n任职要求：\n{requirement}"

            cur.execute("""
                INSERT INTO jobs (
                    source, source_job_id, title, company_name, city,
                    salary_text, salary_min, salary_max, salary_avg,
                    experience, education, industry, company_size, financing_stage,
                    skills, description, source_url,
                    publish_time, crawl_time, created_at, updated_at,
                    collection_batch, is_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """, (
                "tencent_api", post_id, title, company, city,
                salary_text, salary_min, salary_max, salary_avg,
                "", "", category, "10000人以上", "已上市",
                "", description, f"https://careers.tencent.com/jobdesc.html?postId={post_id}",
                p.get("LastUpdateTime", ""), now, now, now,
                f"daily_v2_{now[:10]}",
            ))
            inserted += 1

    conn.commit()
    conn.close()
    return inserted


# ── 岗位失效检测 ────────────────────────────────────────────

def detect_stale_jobs(days_threshold: int = 60) -> dict:
    """检测超过 N 天未更新的岗位（仅报告，不自动标记 is_active=0）。

    大厂官网岗位（bytedance/alibaba/meituan/tencent_api/xiaomi/wangyi）
    长期有效，不受 crawl_time 限制。
    """
    logger.info(f"📅 检测 >{days_threshold} 天未更新岗位（仅报告）...")
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()

    cutoff = (datetime.now() - timedelta(days=days_threshold)).strftime("%Y-%m-%dT%H:%M:%S")

    # 大厂来源不检测（长期有效）
    BIG_TECH_SOURCES = {"bytedance", "alibaba", "meituan", "tencent_api", "xiaomi", "wangyi"}

    cur.execute("""
        SELECT source, COUNT(*) FROM jobs
        WHERE is_active=1 AND crawl_time < ?
        GROUP BY source ORDER BY COUNT(*) DESC
    """, (cutoff,))
    by_source = {}
    for r in cur.fetchall():
        src, cnt = r[0], r[1]
        if src in BIG_TECH_SOURCES:
            continue
        by_source[src] = cnt

    total = sum(by_source.values())

    if total > 0:
        logger.info(f"  发现 {total} 条 >{days_threshold}天 未更新岗位（仅报告，不自动标记）")
        for src, cnt in sorted(by_source.items(), key=lambda x: -x[1]):
            logger.info(f"    {src}: {cnt} 条")
    else:
        logger.info("  无需标记")

    conn.close()
    return {
        "stale_count": total,
        "by_source": by_source,
        "threshold_days": days_threshold,
        "auto_deactivate": False,
    }


# ── 数据库统计 ──────────────────────────────────────────────

def get_db_stats() -> dict:
    """数据库当前状态。"""
    if not DB_PATH.exists():
        return {"error": "数据库不存在"}

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    stats = {}
    stats["total_jobs"] = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    stats["active_jobs"] = conn.execute("SELECT COUNT(*) FROM jobs WHERE is_active=1").fetchone()[0]
    stats["chengdu_active"] = conn.execute("SELECT COUNT(*) FROM jobs WHERE is_active=1 AND city='成都'").fetchone()[0]
    stats["chengdu_frontend"] = conn.execute("""
        SELECT COUNT(*) FROM jobs WHERE is_active=1 AND city='成都'
        AND (title LIKE '%前端%' OR title LIKE '%web%' OR title LIKE '%Web%' OR title LIKE '%WEB%')
    """).fetchone()[0]

    today = datetime.now().strftime("%Y-%m-%d")
    stats["today_new"] = conn.execute(
        "SELECT COUNT(*) FROM jobs WHERE crawl_time LIKE ?", (f"{today}%",)
    ).fetchone()[0]

    # 来源分布
    rows = conn.execute("""
        SELECT source, COUNT(*) as cnt, MAX(crawl_time) as latest
        FROM jobs WHERE is_active=1
        GROUP BY source ORDER BY cnt DESC
    """).fetchall()
    stats["sources"] = {r["source"]: {"count": r["cnt"], "latest": r["latest"][:10] if r["latest"] else ""} for r in rows}

    # 成都前端薪资
    row = conn.execute("""
        SELECT AVG(salary_avg) as avg, COUNT(*) as cnt,
               MIN(salary_avg) as min, MAX(salary_avg) as max
        FROM jobs WHERE is_active=1 AND city='成都' AND salary_avg > 0
        AND (title LIKE '%前端%' OR title LIKE '%web%' OR title LIKE '%Web%' OR title LIKE '%WEB%')
    """).fetchone()
    stats["chengdu_frontend_salary"] = {
        "avg": round(row["avg"], 0) if row["avg"] else 0,
        "count": row["cnt"],
        "min": row["min"],
        "max": row["max"],
    }

    conn.close()
    return stats


# ── 主函数 ──────────────────────────────────────────────────

def main():
    import argparse
    parser = argparse.ArgumentParser(description="每日采集 v2")
    parser.add_argument("--no-crawl", action="store_true", help="仅统计，不采集")
    parser.add_argument("--skip-51job", action="store_true")
    parser.add_argument("--skip-tencent", action="store_true")
    parser.add_argument("--skip-stale-check", action="store_true")
    parser.add_argument("--stale-days", type=int, default=60)
    args = parser.parse_args()

    start = datetime.now()
    logger.info("=" * 60)
    logger.info(f"📅 每日采集 v2 启动 @ {start.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    results = {
        "started_at": start.isoformat(),
        "crawl": [],
    }

    if not args.no_crawl:
        # 1. 51job mobile
        if not args.skip_51job:
            r = crawl_51job_mobile(DEFAULT_KEYWORDS)
            results["crawl"].append(r)
            logger.info(f"  51job mobile: {r['collected']} 条 ({r['status']})")

        # 2. 腾讯 API
        if not args.skip_tencent:
            r = crawl_tencent_api()
            results["crawl"].append(r)
            logger.info(f"  腾讯 API: {r.get('collected', 0)} 条 ({r['status']})")

    # 3. 岗位失效检测
    if not args.skip_stale_check:
        stale = detect_stale_jobs(args.stale_days)
        results["stale_detection"] = stale

    # 4. 数据库统计
    stats = get_db_stats()
    results["db_stats"] = stats

    end = datetime.now()
    results["duration_seconds"] = round((end - start).total_seconds(), 1)
    results["finished_at"] = end.isoformat()

    # 输出摘要
    print("\n" + "=" * 60)
    print("📊 每日采集摘要 (JSON)")
    print("=" * 60)
    print(json.dumps(results, ensure_ascii=False, indent=2, default=str))

    # 保存报告
    report_dir = ROOT / "data" / "processed" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"daily_crawl_v2_{start.strftime('%Y%m%d')}.json"
    report_path.write_text(json.dumps(results, ensure_ascii=False, indent=2, default=str))
    logger.info(f"摘要已保存: {report_path}")

    # 退出码
    has_error = any(r.get("status") in ("error", "zero_results") for r in results.get("crawl", []))
    sys.exit(2 if has_error else 0)


if __name__ == "__main__":
    main()
