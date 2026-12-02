"""批量补全 company_size — 基于公司名称规则推断 + 来源回填。

策略：
  1. 知名大厂 → 按公司实际规模映射
  2. 同公司已有 company_size → 回填（同公司规模一致）
  3. financing_stage 推断（上市公司通常 1000+）
  4. industry + source 推断（互联网/软件 + 51job → 中小企业概率高）

用法:
  python3 scripts/fill_company_size.py
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path
from collections import defaultdict

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "jobs.db"

# ── 知名大厂规模映射 ──
BIG_COMPANY_SIZES: dict[str, str] = {
    "字节跳动": "10000人以上",
    "bytedance": "10000人以上",
    "阿里巴巴": "10000人以上",
    "alibaba": "10000人以上",
    "蚂蚁集团": "10000人以上",
    "蚂蚁金服": "10000人以上",
    "腾讯": "10000人以上",
    "tencent": "10000人以上",
    "百度": "10000人以上",
    "baidu": "10000人以上",
    "美团": "10000人以上",
    "meituan": "10000人以上",
    "小米": "10000人以上",
    "xiaomi": "10000人以上",
    "网易": "10000人以上",
    "netease": "10000人以上",
    "京东": "10000人以上",
    "jd.com": "10000人以上",
    "华为": "10000人以上",
    "huawei": "10000人以上",
    "滴滴": "10000人以上",
    "didiglobal": "10000人以上",
    "拼多多": "10000人以上",
    "pinduoduo": "10000人以上",
    "快手": "10000人以上",
    "kuaishou": "10000人以上",
    "携程": "10000人以上",
    "ctrip": "10000人以上",
    "哔哩哔哩": "5000-10000人",
    "bilibili": "5000-10000人",
    "商汤": "5000-10000人",
    "旷视": "1000-5000人",
    "科大讯飞": "10000人以上",
    "大疆": "10000人以上",
    "中兴": "10000人以上",
    "联想": "10000人以上",
    "新浪": "5000-10000人",
    "搜狐": "5000-10000人",
    "360": "5000-10000人",
    "58同城": "5000-10000人",
    "链家": "10000人以上",
    "贝壳找房": "10000人以上",
    "理想汽车": "10000人以上",
    "蔚来": "10000人以上",
    "小鹏汽车": "10000人以上",
    "比亚迪": "10000人以上",
    "长安汽车": "10000人以上",
    "京东方": "10000人以上",
    "长虹": "10000人以上",
    "中国移动": "10000人以上",
    "中国电信": "10000人以上",
    "中国联通": "10000人以上",
    "中国银行": "10000人以上",
    "工商银行": "10000人以上",
    "建设银行": "10000人以上",
    "招商银行": "10000人以上",
    "平安": "10000人以上",
    "泰康": "10000人以上",
    "新希望": "10000人以上",
    "蓝光": "5000-10000人",
    "沃尔玛": "10000人以上",
    "IBM": "10000人以上",
    "微软": "10000人以上",
    "oracle": "10000人以上",
    "甲骨文": "10000人以上",
    "sap": "10000人以上",
    "思科": "10000人以上",
    "cisco": "10000人以上",
    "英特尔": "10000人以上",
    "intel": "10000人以上",
    "亚马逊": "10000人以上",
    "amazon": "10000人以上",
    "谷歌": "10000人以上",
    "google": "10000人以上",
    "apple": "10000人以上",
    "苹果": "10000人以上",
    "戴尔": "10000人以上",
    "dell": "10000人以上",
    "埃森哲": "10000人以上",
    "accenture": "10000人以上",
    "普华永道": "10000人以上",
    "德勤": "10000人以上",
    "毕马威": "10000人以上",
    "安永": "10000人以上",
}


def fill_by_known_companies(conn: sqlite3.Connection) -> int:
    """策略1: 知名大厂直接映射。"""
    count = 0
    for keyword, size in BIG_COMPANY_SIZES.items():
        cur = conn.execute(
            """UPDATE jobs SET company_size = ?
               WHERE is_active=1
               AND (company_size IS NULL OR company_size = '')
               AND (company_name LIKE ? OR company_name LIKE ?)""",
            (size, f"%{keyword}%", f"%{keyword.lower()}%"),
        )
        count += cur.rowcount
    return count


def fill_by_same_company(conn: sqlite3.Connection) -> int:
    """策略2: 同公司已有 company_size → 回填。"""
    # 查出每个公司已有的 company_size（取最常见的）
    rows = conn.execute(
        """SELECT company_name, company_size, count(*) as n
           FROM jobs
           WHERE is_active=1 AND company_size IS NOT NULL AND company_size != ''
           GROUP BY company_name, company_size
           ORDER BY company_name, n DESC"""
    ).fetchall()

    # company_name → best company_size
    company_size_map: dict[str, str] = {}
    for row in rows:
        name = row[0]
        if name and name not in company_size_map:
            company_size_map[name] = row[1]

    count = 0
    for name, size in company_size_map.items():
        cur = conn.execute(
            """UPDATE jobs SET company_size = ?
               WHERE is_active=1
               AND (company_size IS NULL OR company_size = '')
               AND company_name = ?""",
            (size, name),
        )
        count += cur.rowcount
    return count


def fill_by_financing_stage(conn: sqlite3.Connection) -> int:
    """策略3: financing_stage 推断 — 上市公司通常万人级。"""
    mappings = {
        "已上市": "10000人以上",
        "IPO": "10000人以上",
        "D轮及以上": "5000-10000人",
        "C轮": "1000-5000人",
        "B轮": "500-1000人",
        "A轮": "150-500人",
        "天使轮": "少于15人",
        "种子轮": "少于15人",
        "不需要融资": "50-150人",
        "未融资": "少于15人",
    }
    count = 0
    for stage, size in mappings.items():
        cur = conn.execute(
            """UPDATE jobs SET company_size = ?
               WHERE is_active=1
               AND (company_size IS NULL OR company_size = '')
               AND financing_stage LIKE ?""",
            (size, f"%{stage}%"),
        )
        count += cur.rowcount
    return count


def fill_by_source_heuristic(conn: sqlite3.Connection) -> int:
    """策略4: 按来源推断 — 大厂来源(wangyi/xiaomi/meituan/bytedance)默认10000+。"""
    big_sources = {
        "wangyi": "10000人以上",
        "xiaomi": "10000人以上",
        "meituan": "10000人以上",
        "bytedance": "10000人以上",
        "tencent_api": "10000人以上",
        "alibaba": "10000人以上",
        "baidu": "10000人以上",
    }
    count = 0
    for source, size in big_sources.items():
        cur = conn.execute(
            """UPDATE jobs SET company_size = ?
               WHERE is_active=1
               AND (company_size IS NULL OR company_size = '')
               AND source = ?""",
            (size, source),
        )
        count += cur.rowcount
    return count


def main():
    print("=" * 60)
    print("  company_size 批量补全")
    print("=" * 60)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # 补全前统计
    before = conn.execute(
        "SELECT count(*) FROM jobs WHERE is_active=1 AND (company_size IS NULL OR company_size = '')"
    ).fetchone()[0]
    total = conn.execute("SELECT count(*) FROM jobs WHERE is_active=1").fetchone()[0]
    print(f"\n补全前: {before}/{total} 缺失 ({before*100/total:.1f}%)")

    # 执行4层策略
    print("\n── 策略1: 知名大厂映射 ──")
    n1 = fill_by_known_companies(conn)
    print(f"  补全: {n1} 条")

    print("\n── 策略2: 同公司回填 ──")
    n2 = fill_by_same_company(conn)
    print(f"  补全: {n2} 条")

    print("\n── 策略3: 融资阶段推断 ──")
    n3 = fill_by_financing_stage(conn)
    print(f"  补全: {n3} 条")

    print("\n── 策略4: 大厂来源推断 ──")
    n4 = fill_by_source_heuristic(conn)
    print(f"  补全: {n4} 条")

    conn.commit()

    # 补全后统计
    after = conn.execute(
        "SELECT count(*) FROM jobs WHERE is_active=1 AND (company_size IS NULL OR company_size = '')"
    ).fetchone()[0]
    filled = before - after
    print(f"\n{'=' * 60}")
    print(f"  总补全: {filled} 条")
    print(f"  补全后: {after}/{total} 缺失 ({after*100/total:.1f}%)")
    print(f"  覆盖率: {(total-after)*100/total:.1f}%")
    print(f"{'=' * 60}")

    # 分布
    print("\n补全后分布:")
    rows = conn.execute(
        "SELECT company_size, count(*) as n FROM jobs WHERE is_active=1 GROUP BY company_size ORDER BY n DESC"
    ).fetchall()
    for r in rows:
        label = r[0] if r[0] else "(NULL/空)"
        print(f"  {label}: {r[1]}")

    conn.close()


if __name__ == "__main__":
    main()
