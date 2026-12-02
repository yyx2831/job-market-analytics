"""从 description 批量提取 skills 补全缺失。

用法:
  python3 scripts/fill_skills_from_desc.py
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "jobs.db"

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.skill_dict import SKILL_KEYWORDS


def extract_skills(text: str) -> list[str]:
    """从文本中提取技能。"""
    if not text:
        return []
    text_lower = text.lower()
    found = []
    for kw in SKILL_KEYWORDS:
        if kw.lower() in text_lower:
            found.append(kw)
    return found


def main():
    print("=" * 60)
    print("  skills 从 description 批量提取补全")
    print("=" * 60)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # 查出缺 skills 但有 description 的
    rows = conn.execute(
        """SELECT id, title, description FROM jobs
           WHERE is_active=1
           AND (skills IS NULL OR skills = '' OR skills = '[]')
           AND description IS NOT NULL AND length(description) > 50"""
    ).fetchall()

    print(f"\n待补全: {len(rows)} 条")

    count = 0
    for row in rows:
        # 从 title + description 提取
        text = f"{row['title']} {row['description']}"
        skills = extract_skills(text)
        if skills:
            conn.execute(
                "UPDATE jobs SET skills = ? WHERE id = ?",
                (json.dumps(skills, ensure_ascii=False), row["id"]),
            )
            count += 1

    conn.commit()

    after = conn.execute(
        """SELECT count(*) FROM jobs
           WHERE is_active=1
           AND (skills IS NULL OR skills = '' OR skills = '[]')"""
    ).fetchone()[0]
    total = conn.execute("SELECT count(*) FROM jobs WHERE is_active=1").fetchone()[0]

    print(f"\n补全: {count} 条")
    print(f"补全后: {after}/{total} 缺失 ({after*100/total:.1f}%)")
    print(f"覆盖率: {(total-after)*100/total:.1f}%")

    conn.close()


if __name__ == "__main__":
    main()
