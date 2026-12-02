#!/usr/bin/env python3
"""每日岗位推送 v2 — 三圈交集 + AI 摘要。

用法:
  python3 scripts/daily_push_v2.py
  python3 scripts/daily_push_v2.py --hours 48

输出推送内容到 stdout（供 cron 读取投递）。
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DB_PATH = ROOT / "data" / "processed" / "jobs.db"
REPORT_DIR = ROOT / "data" / "processed" / "reports"

# 用户画像
USER_SKILLS = ["JavaScript", "TypeScript", "React", "Vue", "HTML/CSS"]
USER_BONUS = ["Java", "Python", "深度学习"]
CURRENT_SALARY = 13000
CITY = "成都"
KEYWORD = "前端"


def get_new_jobs(hours: int = 24) -> list:
    """获取最近 N 小时新增的成都前端岗位。"""
    if not DB_PATH.exists():
        return []

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    cutoff = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")

    rows = conn.execute("""
        SELECT * FROM jobs WHERE is_active=1 AND city=?
        AND (title LIKE ? OR title LIKE ? OR title LIKE ?)
        AND crawl_time >= ?
        ORDER BY salary_avg DESC
    """, (CITY, f"%{KEYWORD}%", "%web%", "%Web%", cutoff)).fetchall()

    conn.close()
    return [dict(r) for r in rows]


def filter_intersect(jobs: list, strict: bool = False) -> list:
    """三圈交集筛选：匹配≥50% + 薪资满意 + 数据可信。

    strict=True: 三圈硬筛（金标+银标）
    strict=False: 两圈筛选（薪资+匹配），可信度作为排序因子
    """
    from src.analytics.job_discovery import (
        assess_trust_level, _parse_skills, _infer_skills_from_text
    )

    result = []
    for job in jobs:
        # 薪资满意
        salary_avg = job.get("salary_avg", 0) or 0
        if salary_avg < CURRENT_SALARY:
            continue

        # 匹配≥50%
        skills_str = job.get("skills", "") or ""
        skills = _parse_skills(skills_str)
        if not skills:
            skills = _infer_skills_from_text(job.get("title", ""))
        all_user = USER_SKILLS + USER_BONUS
        matched = sum(1 for s in skills if s in all_user)
        match_pct = matched / max(len(skills), 1)
        if match_pct < 0.5:
            continue

        # 数据可信
        trust = assess_trust_level(job)
        trust_level = trust[0] if isinstance(trust, tuple) else trust
        trust_name = trust_level.name if hasattr(trust_level, "name") else str(trust_level)

        if strict and trust_name not in ("GOLD", "SILVER"):
            continue

        # 添加可信度用于排序
        trust_weight = {"GOLD": 3, "SILVER": 2, "BRONZE": 1, "NONE": 0}.get(trust_name, 0)
        job_copy = dict(job)
        job_copy["_trust_weight"] = trust_weight
        job_copy["_match_pct"] = match_pct
        result.append(job_copy)

    # 排序：可信度 > 薪资 > 匹配度
    result.sort(key=lambda x: (x.get("_trust_weight", 0), x.get("salary_avg", 0), x.get("_match_pct", 0)), reverse=True)
    return result


def format_push(jobs: list, hours: int) -> str:
    """格式化推送内容。"""
    if not jobs:
        return f"📡 今日无新匹配岗位（扫描 {hours}h），明天见~"

    from src.analytics.job_discovery import generate_ai_summary

    lines = [f"📡 发现 {len(jobs)} 个新匹配岗位（三圈交集筛选）\n"]

    for i, job in enumerate(jobs[:5], 1):  # 最多推 5 个
        summary = generate_ai_summary(job, USER_SKILLS, USER_BONUS, CURRENT_SALARY)
        lines.append(f"{'─' * 40}")
        lines.append(summary)
        lines.append("")

    lines.append("─" * 40)
    lines.append(f"👉 完整分析请打开面试准备工坊")

    return "\n".join(lines)


def main():
    import argparse
    parser = argparse.ArgumentParser(description="每日岗位推送 v2")
    parser.add_argument("--hours", type=int, default=24)
    args = parser.parse_args()

    print(f"📡 每日推送 v2 @ {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"   回溯: {args.hours}h | 城市: {CITY} | 关键词: {KEYWORD}")
    print("=" * 60)

    # 获取新岗位
    new_jobs = get_new_jobs(args.hours)
    print(f"新增岗位: {len(new_jobs)} 条")

    # 两圈筛选（薪资+匹配），可信度排序
    intersect = filter_intersect(new_jobs, strict=False)
    print(f"三圈交集: {len(intersect)} 条")

    # 格式化推送
    push_text = format_push(intersect, args.hours)

    print("\n" + "=" * 60)
    print("📬 推送内容")
    print("=" * 60)
    print(push_text)

    # 保存报告
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "generated_at": datetime.now().isoformat(),
        "hours": args.hours,
        "new_jobs_total": len(new_jobs),
        "intersect_count": len(intersect),
        "push_text": push_text,
    }
    report_path = REPORT_DIR / f"daily_push_v2_{datetime.now().strftime('%Y%m%d')}.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\n报告已保存: {report_path}")

    sys.exit(0)


if __name__ == "__main__":
    main()
