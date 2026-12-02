#!/usr/bin/env python3
"""跨来源去重 — 标准化标题后按公司+城市分组，保留信息最全的记录。

用法:
  python3 scripts/dedup_cross_source.py           # 执行去重
  python3 scripts/dedup_cross_source.py --dry-run  # 只看不删
"""

import argparse
import json
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "jobs.db"


def normalize_title(title: str) -> str:
    """标准化标题：去空格、标点、转小写"""
    title = re.sub(r'[\s\-_/\(\)（）\[\]【】··—–-]', '', title)
    return title.lower()


def main():
    parser = argparse.ArgumentParser(description="跨来源去重")
    parser.add_argument("--dry-run", action="store_true", help="只预览不执行")
    args = parser.parse_args()

    print("=" * 60)
    print("🔍 跨来源去重")
    print("=" * 60)

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    rows = conn.execute("""
        SELECT id, title, company_name, city, source,
               salary_avg, description, skills, salary_predicted
        FROM jobs
        WHERE title IS NOT NULL AND company_name IS NOT NULL AND city IS NOT NULL
        ORDER BY company_name, city
    """).fetchall()

    # 标准化分组
    groups = defaultdict(list)
    for r in rows:
        norm = normalize_title(r["title"])
        key = (norm, r["company_name"][:20], r["city"])
        groups[key].append(dict(r))

    # 找重复
    dups = {k: v for k, v in groups.items() if len(v) > 1}

    print(f"总岗位: {len(rows)}")
    print(f"重复组: {len(dups)}")
    print(f"涉及岗位: {sum(len(v) for v in dups.values())}")

    if not dups:
        print("✅ 无重复数据")
        conn.close()
        return

    # 每组保留信息最全的，其余标记删除
    to_remove = []
    print(f"\n重复详情:")
    for (norm_title, company, city), items in sorted(dups.items(), key=lambda x: -len(x[1])):
        print(f"\n  {city} {company[:20]} ({len(items)}条)")
        # 排序：有原始薪资 > 有描述 > 有技能 > id小（更早采集）
        def score(item):
            s = 0
            if item["salary_avg"] and item["salary_avg"] > 0 and not item["salary_predicted"]:
                s += 100
            if item["description"] and len(item["description"]) > 50:
                s += 50
            if item["skills"] and item["skills"] not in ("[]", "", "null"):
                s += 20
            return s
        items_sorted = sorted(items, key=score, reverse=True)
        keeper = items_sorted[0]
        print(f"    ✅ 保留 #{keeper['id']} [{keeper['source']}] {keeper['title'][:35]} (score={score(keeper)})")
        for item in items_sorted[1:]:
            print(f"    ❌ 删除 #{item['id']} [{item['source']}] {item['title'][:35]} (score={score(item)})")
            to_remove.append(item["id"])

    print(f"\n总计删除: {len(to_remove)} 条")

    if args.dry_run:
        print("\n🔍 [DRY RUN] 未执行删除。去掉 --dry-run 执行。")
    else:
        # 标记为非活跃而非物理删除
        for id_ in to_remove:
            conn.execute("UPDATE jobs SET is_active = 0 WHERE id = ?", (id_,))
        conn.commit()
        print(f"\n✅ 已将 {len(to_remove)} 条标记为 is_active=0（非物理删除）")

        # 验证
        active = conn.execute("SELECT COUNT(*) FROM jobs WHERE is_active = 1").fetchone()[0]
        total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        print(f"   活跃岗位: {active}/{total}")

    conn.close()


if __name__ == "__main__":
    main()
