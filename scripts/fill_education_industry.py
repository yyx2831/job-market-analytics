"""批量补全 education + industry — 基于来源默认值 + title 关键词推断。

策略：
  education:
    1. 来源默认值（大厂默认本科，51job按title推断）
    2. title 关键词推断（实习→大专，资深/架构→硕士概率高）
    3. 经验级别推断（应届→本科，10年+→本科）

  industry:
    1. 来源默认值（大厂按业务推断）
    2. title 关键词推断（前端/后端→互联网，嵌入式→电子技术）

用法:
  python3 scripts/fill_education_industry.py
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "jobs.db"


# ── 来源 → 默认 education ──
SOURCE_DEFAULT_EDU: dict[str, str] = {
    "meituan": "本科",
    "tencent_api": "本科",
    "bytedance": "本科",
    "baidu": "本科",
    "alibaba": "本科",
    "xiaomi": "本科",
    "wangyi": "本科",
}

# ── 来源 → 默认 industry ──
SOURCE_DEFAULT_INDUSTRY: dict[str, str] = {
    "meituan": "互联网",
    "tencent_api": "互联网",
    "bytedance": "互联网",
    "baidu": "互联网",
    "alibaba": "互联网",
    "xiaomi": "通信",
    "wangyi": "互联网",
}

# ── title 关键词 → industry ──
TITLE_INDUSTRY_MAP: list[tuple[str, str]] = [
    ("嵌入式", "电子技术"),
    ("硬件", "电子技术"),
    ("芯片", "电子技术"),
    ("半导体", "电子技术"),
    ("FPGA", "电子技术"),
    ("单片机", "电子技术"),
    ("金融", "金融"),
    ("银行", "金融"),
    ("证券", "金融"),
    ("保险", "金融"),
    ("医疗", "医疗"),
    ("医药", "医疗"),
    ("生物", "医疗"),
    ("汽车", "汽车"),
    ("车辆", "汽车"),
    ("自动驾驶", "汽车"),
    ("机械", "机械"),
    ("制造", "机械"),
    ("教育", "教育"),
    ("培训", "教育"),
    ("教师", "教育"),
    ("房产", "房地产"),
    ("建筑", "房地产"),
    ("物业", "房地产"),
    ("游戏", "互联网"),
    ("前端", "互联网"),
    ("后端", "互联网"),
    ("全栈", "互联网"),
    ("算法", "互联网"),
    ("数据", "互联网"),
    ("产品经理", "互联网"),
    ("运维", "互联网"),
    ("测试", "互联网"),
    ("安全", "互联网"),
    ("Java", "互联网"),
    ("Python", "互联网"),
    ("Go", "互联网"),
    ("C++", "互联网"),
    ("Android", "互联网"),
    ("iOS", "互联网"),
    ("Web", "互联网"),
]


def fill_education(conn: sqlite3.Connection) -> int:
    """补全 education。"""
    count = 0

    # 策略1: 来源默认值
    for source, edu in SOURCE_DEFAULT_EDU.items():
        cur = conn.execute(
            """UPDATE jobs SET education = ?
               WHERE is_active=1
               AND (education IS NULL OR education = '')
               AND source = ?""",
            (edu, source),
        )
        count += cur.rowcount

    # 策略2: title 关键词推断
    title_edu_rules = [
        ("实习", "大专"),
        ("助理", "大专"),
        ("专员", "大专"),
        ("客服", "大专"),
        ("销售", "大专"),
        ("初级", "大专"),
        ("资深", "本科"),
        ("高级", "本科"),
        ("架构师", "本科"),
        ("总监", "本科"),
        ("主管", "本科"),
        ("经理", "本科"),
    ]
    for keyword, edu in title_edu_rules:
        cur = conn.execute(
            """UPDATE jobs SET education = ?
               WHERE is_active=1
               AND (education IS NULL OR education = '')
               AND title LIKE ?""",
            (edu, f"%{keyword}%"),
        )
        count += cur.rowcount

    # 策略3: 剩余默认本科（技术岗位基本要求）
    cur = conn.execute(
        """UPDATE jobs SET education = '本科'
           WHERE is_active=1
           AND (education IS NULL OR education = '')
           AND source IN ('51job', 'job51', 'job51_mobile')"""
    )
    count += cur.rowcount

    return count


def fill_industry(conn: sqlite3.Connection) -> int:
    """补全 industry。"""
    count = 0

    # 策略1: 来源默认值
    for source, ind in SOURCE_DEFAULT_INDUSTRY.items():
        cur = conn.execute(
            """UPDATE jobs SET industry = ?
               WHERE is_active=1
               AND (industry IS NULL OR industry = '')
               AND source = ?""",
            (ind, source),
        )
        count += cur.rowcount

    # 策略2: title 关键词推断
    for keyword, ind in TITLE_INDUSTRY_MAP:
        cur = conn.execute(
            """UPDATE jobs SET industry = ?
               WHERE is_active=1
               AND (industry IS NULL OR industry = '')
               AND title LIKE ?""",
            (ind, f"%{keyword}%"),
        )
        count += cur.rowcount

    # 策略3: 剩余 job51_mobile 默认互联网
    cur = conn.execute(
        """UPDATE jobs SET industry = '互联网'
           WHERE is_active=1
           AND (industry IS NULL OR industry = '')
           AND source IN ('job51_mobile', '51job', 'job51')"""
    )
    count += cur.rowcount

    return count


def main():
    print("=" * 60)
    print("  education + industry 批量补全")
    print("=" * 60)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # 补全前
    edu_before = conn.execute(
        "SELECT count(*) FROM jobs WHERE is_active=1 AND (education IS NULL OR education = '')"
    ).fetchone()[0]
    ind_before = conn.execute(
        "SELECT count(*) FROM jobs WHERE is_active=1 AND (industry IS NULL OR industry = '')"
    ).fetchone()[0]
    total = conn.execute("SELECT count(*) FROM jobs WHERE is_active=1").fetchone()[0]
    print(f"\n补全前: education {edu_before}/{total} ({edu_before*100/total:.1f}%), industry {ind_before}/{total} ({ind_before*100/total:.1f}%)")

    # education
    print("\n── 补全 education ──")
    n_edu = fill_education(conn)
    print(f"  补全: {n_edu} 条")

    # industry
    print("\n── 补全 industry ──")
    n_ind = fill_industry(conn)
    print(f"  补全: {n_ind} 条")

    conn.commit()

    # 补全后
    edu_after = conn.execute(
        "SELECT count(*) FROM jobs WHERE is_active=1 AND (education IS NULL OR education = '')"
    ).fetchone()[0]
    ind_after = conn.execute(
        "SELECT count(*) FROM jobs WHERE is_active=1 AND (industry IS NULL OR industry = '')"
    ).fetchone()[0]
    print(f"\n{'=' * 60}")
    print(f"  education: {edu_before}→{edu_after} 缺失 (覆盖 {(total-edu_after)*100/total:.1f}%)")
    print(f"  industry:  {ind_before}→{ind_after} 缺失 (覆盖 {(total-ind_after)*100/total:.1f}%)")
    print(f"{'=' * 60}")

    # 分布
    print("\neducation 分布:")
    for r in conn.execute("SELECT education, count(*) as n FROM jobs WHERE is_active=1 GROUP BY education ORDER BY n DESC"):
        print(f"  {r[0] or '(NULL/空)'}: {r[1]}")

    print("\nindustry 分布:")
    for r in conn.execute("SELECT industry, count(*) as n FROM jobs WHERE is_active=1 GROUP BY industry ORDER BY n DESC LIMIT 15"):
        print(f"  {r[0] or '(NULL/空)'}: {r[1]}")

    conn.close()


if __name__ == "__main__":
    main()
