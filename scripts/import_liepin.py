#!/usr/bin/env python3
"""
猎聘 JSON → SQLite 导入器。

从 xbrowser 采集的 JSON 文件导入到 jobs 表。
"""

from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DB_PATH = ROOT / "data" / "processed" / "jobs.db"


def import_liepin(json_path: str):
    """导入猎聘 JSON 到数据库。"""
    with open(json_path, encoding="utf-8") as f:
        raw = json.load(f)

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    # 获取已有 URL 做去重
    existing = set(r["source_url"] for r in conn.execute(
        "SELECT source_url FROM jobs WHERE source = 'liepin'"
    ).fetchall() if r["source_url"])

    inserted = skipped = 0
    batch_ts = time.strftime("%Y%m%d_%H%M")

    for j in raw:
        # 生成唯一 source_url
        title = j.get("title", "")
        city = j.get("city", "")
        company = j.get("company_name", "")
        source_url = f"liepin://{city}/{company}/{title}"

        if source_url in existing:
            skipped += 1
            continue

        salary_min = j.get("salary_min", 0)
        salary_max = j.get("salary_max", 0)
        salary_months = j.get("salary_months", 12)
        salary_avg = int((salary_min + salary_max) / 2) if salary_min and salary_max else 0
        salary_text = j.get("salary_text", "")

        # 城市标准化
        city_clean = city.split("-")[0] if "-" in city else city
        district = city.split("-")[1] if "-" in city else ""

        experience = j.get("experience", "")
        education = j.get("education", "")
        industry = j.get("industry", "")
        company_size = j.get("company_size", "")
        financing_stage = j.get("financing_stage", "")

        conn.execute("""
            INSERT INTO jobs (
                source, title, company_name, city, district,
                salary_text, salary_min, salary_max, salary_avg, salary_months,
                experience, education, industry, company_size, financing_stage,
                source_url, publish_time, crawl_time, created_at, updated_at,
                collection_batch, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "liepin", title, company, city_clean, district,
            salary_text, salary_min, salary_max, salary_avg, salary_months,
            experience, education, industry, company_size, financing_stage,
            source_url, time.strftime("%Y-%m-%d"), time.strftime("%Y-%m-%d %H:%M:%S"),
            time.strftime("%Y-%m-%d %H:%M:%S"), time.strftime("%Y-%m-%d %H:%M:%S"),
            batch_ts, 1,
        ))
        inserted += 1

    conn.commit()

    # 统计
    total = conn.execute("SELECT COUNT(*) FROM jobs WHERE source='liepin'").fetchone()[0]
    conn.close()

    print(f"✅ 导入完成: 新增 {inserted} 条, 跳过 {skipped} 条, 总 {total} 条")

    # 城市薪资统计
    from collections import Counter
    cities = Counter()
    for j in raw:
        c = j["city"].split("-")[0] if "-" in j["city"] else j["city"]
        cities[c] += 1
    print(f"🏙 城市分布: {dict(cities.most_common())}")


if __name__ == "__main__":
    import_liepin(sys.argv[1] if len(sys.argv) > 1 else
                  str(ROOT / "data/raw/liepin_batch_20260726_1133.json"))
