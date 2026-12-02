"""
城市字段清洗脚本 — 一次性修复所有 city/district 脏数据

修复内容：
  1. "城市·区域" → city = "城市", district = "区域"
  2. "兰州市" → "兰州"（去"市"后缀，保留特殊城市名如 "胡志明市"、"布拉格直辖市"）
  3. "Loading..." → NULL（由后续脚本推断或留空）
  4. 为已有 district 为空但 city 不含"·"的记录，不改动

用法:
  python3 scripts/clean_city_data.py --dry-run   # 预览
  python3 scripts/clean_city_data.py --apply      # 执行
"""

import sqlite3
import argparse
import sys
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "jobs.db"

# 特殊城市名：保留"市"字（国内外城市名本身含"市"）
CITY_KEEP_SUFFIX = {
    "胡志明市",      # 越南
    "布拉格直辖市",   # 捷克
    # 中国直辖市/地级市本身不带"市"在简称中，但特殊例外：
    # "神龙市"等虚构/特殊地名如果出现也保留
}


def clean_city_value(city: str) -> tuple[str, str]:
    """
    清洗单个 city 值，返回 (city, district)。
    district 为空字符串表示无区县信息。
    """
    if not city or not city.strip():
        return "", ""

    city = city.strip()

    # Loading... → 空
    if city == "Loading..." or city == "Loading":
        return "", ""

    # 特殊保留
    if city in CITY_KEEP_SUFFIX:
        return city, ""

    # "城市·区域" 拆分
    if "·" in city:
        parts = city.split("·", 1)
        new_city = parts[0].strip()
        new_district = parts[1].strip()
        # 递归处理城市部分（可能还有"市"后缀）
        new_city, _ = clean_city_value(new_city)
        return new_city, new_district

    # 去"市"后缀（但保留"市"在中间的，如"石家市"不存在，主要处理"兰州市"→"兰州"）
    if city.endswith("市") and city not in CITY_KEEP_SUFFIX:
        # 不拆"长沙市"→"长沙" 这种，但保留"胡志明市"
        stripped = city[:-1]
        if stripped:  # 确保不为空
            return stripped, ""

    return city, ""


def run(dry_run: bool = True):
    if not DB_PATH.exists():
        print(f"❌ 数据库不存在: {DB_PATH}")
        sys.exit(1)

    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()

    # ── 统计清洗前 ──
    cur.execute("SELECT COUNT(*) FROM jobs WHERE city LIKE '%·%' OR city LIKE '%市' OR city = 'Loading...' OR city = 'Loading'")
    dirty_count = cur.fetchone()[0]
    print(f"📋 待清洗记录: {dirty_count} 条")

    # ── 预览所有需要清洗的城市值 ──
    cur.execute("""
        SELECT DISTINCT city FROM jobs
        WHERE city LIKE '%·%' OR city LIKE '%市' OR city = 'Loading...' OR city = 'Loading'
        ORDER BY city
    """)
    dirty_cities = [row[0] for row in cur.fetchall()]

    print(f"\n{'='*70}")
    print(f"  清洗映射预览 ({len(dirty_cities)} 个不同值)")
    print(f"{'='*70}")
    print(f"  {'原值':<30s} → {'city':<16s} {'district':<20s}")
    print(f"  {'-'*30}   {'-'*16} {'-'*20}")

    transformations = {}
    for old_city in dirty_cities:
        new_city, new_district = clean_city_value(old_city)
        transformations[old_city] = (new_city, new_district)
        print(f"  {old_city:<30s} → {new_city:<16s} {new_district:<20s}")

    # ── 执行 ──
    if dry_run:
        print(f"\n🔄 DRY RUN 模式 — 不修改数据库")
        print(f"   加 --apply 参数执行实际写入")
        conn.close()
        return

    print(f"\n✍️ 写入数据库...")
    total_updated = 0
    for old_city, (new_city, new_district) in transformations.items():
        if new_district:
            # 有 district：同时更新 city 和 district
            # 仅当原 district 为空或 NULL 时才写入，避免覆盖已有 district
            cur.execute(
                "UPDATE jobs SET city = ?, district = ? WHERE city = ? AND (district IS NULL OR district = '')",
                (new_city, new_district, old_city)
            )
            # 原来已有 district 的只更新 city
            cur.execute(
                "UPDATE jobs SET city = ? WHERE city = ? AND district IS NOT NULL AND district != ''",
                (new_city, old_city)
            )
        else:
            # 无 district：只更新 city
            cur.execute(
                "UPDATE jobs SET city = ? WHERE city = ?",
                (new_city, old_city)
            )
        total_updated += cur.rowcount

    conn.commit()

    # ── 验证 ──
    cur.execute("SELECT COUNT(*) FROM jobs WHERE city LIKE '%·%' OR city = 'Loading...'")
    remaining = cur.fetchone()[0]
    cur.execute("SELECT COUNT(DISTINCT city) FROM jobs WHERE city IS NOT NULL AND city != ''")
    city_count = cur.fetchone()[0]

    print(f"\n{'='*70}")
    print(f"  ✅ 清洗完成")
    print(f"{'='*70}")
    print(f"  更新行数: {total_updated}")
    print(f"  剩余脏数据: {remaining}")
    print(f"  城市去重后: {city_count} 个不同城市")
    conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="城市字段清洗")
    parser.add_argument("--apply", action="store_true", help="实际写入（默认 dry-run）")
    parser.add_argument("--dry-run", action="store_true", help="仅预览")
    args = parser.parse_args()

    run(dry_run=not args.apply)
