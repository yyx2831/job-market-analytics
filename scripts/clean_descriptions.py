"""description 字段清洗脚本。

背景：
  - 51job 2,839 条 source_url 是假 URL，无法抓取详情页
  - job51_mobile 1,328 条 description 被填充为 'mobile_51job | 民营' 等垃圾值
  - 只有 job51 的 ~1,500 条有真实详情页，但 51job 详情页触发滑块验证，难以批量抓取

策略：
  - 清洗 job51_mobile 的垃圾描述为 NULL
  - 保留所有真实有效描述
  - 输出清洗前后覆盖率变化
"""

from __future__ import annotations

import sqlite3
from pathlib import Path


def clean_descriptions(db_path: Path | str) -> dict:
    """清洗 DB 中垃圾 description 字段。"""
    conn = sqlite3.connect(db_path)

    # 统计清洗前
    total = conn.execute("SELECT COUNT(*) FROM jobs WHERE is_active=1").fetchone()[0]
    before = conn.execute(
        "SELECT COUNT(*) FROM jobs WHERE is_active=1 AND description IS NOT NULL AND LENGTH(description) > 50"
    ).fetchone()[0]

    # 清洗 job51_mobile 的 'mobile_51job | xxx' 垃圾描述
    cursor = conn.execute(
        "UPDATE jobs SET description = NULL WHERE source = 'job51_mobile' AND description LIKE 'mobile_51job |%'"
    )
    cleaned_mobile = cursor.rowcount

    # 清洗过短的 51job 描述（这些是列表页摘要，非详情页）
    cursor = conn.execute(
        "UPDATE jobs SET description = NULL WHERE source IN ('51job', '51job_mobile') AND description IS NOT NULL AND LENGTH(description) < 20"
    )
    cleaned_short = cursor.rowcount

    # 统计清洗后
    after = conn.execute(
        "SELECT COUNT(*) FROM jobs WHERE is_active=1 AND description IS NOT NULL AND LENGTH(description) > 50"
    ).fetchone()[0]

    conn.commit()
    conn.close()

    return {
        "total_active": total,
        "before": before,
        "after": after,
        "cleaned_mobile": cleaned_mobile,
        "cleaned_short": cleaned_short,
        "coverage_before": round(before / total * 100, 2) if total else 0,
        "coverage_after": round(after / total * 100, 2) if total else 0,
    }


if __name__ == "__main__":
    db = Path(__file__).resolve().parents[1] / "data" / "processed" / "jobs.db"
    result = clean_descriptions(db)
    print("Description 清洗结果:")
    for k, v in result.items():
        print(f"  {k}: {v}")
