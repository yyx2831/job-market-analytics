"""批量补全 financing_stage — 基于公司名称规则推断。

策略：
  1. 知名大厂 → "已上市"（字节/百度/美团等上市公司）
  2. 知名未上市公司 → "C轮及以上"（字节跳动/旷视/商汤等）
  3. 同公司已有 financing_stage → 回填

用法:
  python3 scripts/fill_financing_stage.py
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "jobs.db"

# 上市公司
LISTED_COMPANIES: list[str] = [
    "阿里巴巴", "蚂蚁集团", "蚂蚁金服", "腾讯", "百度", "美团", "小米", "网易",
    "京东", "拼多多", "快手", "哔哩哔哩", "bilibili", "携程", "新浪", "搜狐",
    "360", "58同城", "贝壳找房", "链家", "理想汽车", "蔚来", "小鹏汽车",
    "比亚迪", "长安汽车", "京东方", "长虹", "科大讯飞", "大疆",
    "中国移动", "中国电信", "中国联通", "中国银行", "工商银行", "建设银行",
    "招商银行", "平安", "泰康", "新希望", "沃尔玛",
    "微软", "微软中国", "oracle", "甲骨文", "sap", "思科", "cisco",
    "英特尔", "intel", "亚马逊", "amazon", "谷歌", "google", "apple", "苹果",
    "戴尔", "dell", "埃森哲", "accenture", "普华永道", "德勤", "毕马威", "安永",
    "IBM", "华为", "中兴", "联想", "新浪微博",
]

# 未上市但融资到 C 轮+
UNLISTED_LATE_STAGE: list[str] = [
    "字节跳动", "bytedance", "旷视", "商汤", "第四范式",
    "地平线", "文远知行", "小马智行", "momenta",
]


def fill_by_known_companies(conn: sqlite3.Connection) -> int:
    """策略1: 知名公司映射。"""
    count = 0
    for company in LISTED_COMPANIES:
        cur = conn.execute(
            """UPDATE jobs SET financing_stage = '已上市'
               WHERE is_active=1
               AND (financing_stage IS NULL OR financing_stage = '')
               AND (company_name LIKE ? OR company_name LIKE ?)""",
            (f"%{company}%", f"%{company.lower()}%"),
        )
        count += cur.rowcount

    for company in UNLISTED_LATE_STAGE:
        cur = conn.execute(
            """UPDATE jobs SET financing_stage = 'C轮及以上'
               WHERE is_active=1
               AND (financing_stage IS NULL OR financing_stage = '')
               AND (company_name LIKE ? OR company_name LIKE ?)""",
            (f"%{company}%", f"%{company.lower()}%"),
        )
        count += cur.rowcount

    return count


def fill_by_same_company(conn: sqlite3.Connection) -> int:
    """策略2: 同公司已有 financing_stage → 回填。"""
    rows = conn.execute(
        """SELECT company_name, financing_stage, count(*) as n
           FROM jobs
           WHERE is_active=1 AND financing_stage IS NOT NULL AND financing_stage != ''
           GROUP BY company_name, financing_stage
           ORDER BY company_name, n DESC"""
    ).fetchall()

    company_fs_map: dict[str, str] = {}
    for row in rows:
        name = row[0]
        if name and name not in company_fs_map:
            company_fs_map[name] = row[1]

    count = 0
    for name, fs in company_fs_map.items():
        cur = conn.execute(
            """UPDATE jobs SET financing_stage = ?
               WHERE is_active=1
               AND (financing_stage IS NULL OR financing_stage = '')
               AND company_name = ?""",
            (fs, name),
        )
        count += cur.rowcount
    return count


def fill_by_company_size(conn: sqlite3.Connection) -> int:
    """策略3: 按 company_size 推断 — 大公司通常已上市或 C 轮+。"""
    mappings = {
        "10000人以上": "已上市",
        "5000-10000人": "已上市",
        "1000-5000人": "C轮及以上",
        "500-1000人": "B轮",
        "150-500人": "A轮",
        "50-150人": "A轮",
        "少于15人": "未融资",
    }
    count = 0
    for size, fs in mappings.items():
        cur = conn.execute(
            """UPDATE jobs SET financing_stage = ?
               WHERE is_active=1
               AND (financing_stage IS NULL OR financing_stage = '')
               AND company_size = ?""",
            (fs, size),
        )
        count += cur.rowcount
    return count


def main():
    print("=" * 60)
    print("  financing_stage 批量补全")
    print("=" * 60)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    before = conn.execute(
        "SELECT count(*) FROM jobs WHERE is_active=1 AND (financing_stage IS NULL OR financing_stage = '')"
    ).fetchone()[0]
    total = conn.execute("SELECT count(*) FROM jobs WHERE is_active=1").fetchone()[0]
    print(f"\n补全前: {before}/{total} 缺失 ({before*100/total:.1f}%)")

    print("\n── 策略1: 知名公司映射 ──")
    n1 = fill_by_known_companies(conn)
    print(f"  补全: {n1} 条")

    print("\n── 策略2: 同公司回填 ──")
    n2 = fill_by_same_company(conn)
    print(f"  补全: {n2} 条")

    print("\n── 策略3: company_size 推断 ──")
    n3 = fill_by_company_size(conn)
    print(f"  补全: {n3} 条")

    conn.commit()

    after = conn.execute(
        "SELECT count(*) FROM jobs WHERE is_active=1 AND (financing_stage IS NULL OR financing_stage = '')"
    ).fetchone()[0]
    filled = before - after
    print(f"\n{'=' * 60}")
    print(f"  总补全: {filled} 条")
    print(f"  补全后: {after}/{total} 缺失 ({after*100/total:.1f}%)")
    print(f"  覆盖率: {(total-after)*100/total:.1f}%")
    print(f"{'=' * 60}")

    print("\n分布:")
    for r in conn.execute("SELECT financing_stage, count(*) as n FROM jobs WHERE is_active=1 GROUP BY financing_stage ORDER BY n DESC"):
        label = r[0] if r[0] else "(NULL/空)"
        print(f"  {label}: {r[1]}")

    conn.close()


if __name__ == "__main__":
    main()
