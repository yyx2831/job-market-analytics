#!/usr/bin/env python3
"""数据清洗：标准化 experience 字段 + salary_unit 归一 + 未来日期修复 + 去重。

一次性运行脚本，执行后备份数据库。
"""

from __future__ import annotations

import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "processed" / "jobs.db"


# ── 经验映射规则 ──────────────────────────────────────────────

def normalize_experience(raw: str | None) -> str:
    """将 59 种经验写法统一为 6 档。"""
    if not raw or not raw.strip():
        return "不限"
    
    s = raw.strip()
    
    # 直接匹配已知档位
    if s in ("不限", "经验不限", "无需经验", "未知"):
        return "不限"
    
    # 提取所有数字
    nums = [int(x) for x in re.findall(r'\d+', s)]
    
    if not nums:
        return "不限"
    
    lo = min(nums)
    hi = max(nums)
    mid = (lo + hi) / 2 if len(nums) > 1 else nums[0]
    
    # 特殊处理 "X年及以上" / "X年以上"
    if "及以上" in s or "以上" in s:
        if lo >= 10:
            return "10年+"
        elif lo >= 5:
            return "5-10年"
        elif lo >= 3:
            return "3-5年"
        elif lo >= 1:
            return "1-3年"
        else:
            return "不限"
    
    # 范围 "X-Y年"
    if len(nums) >= 2:
        if lo == 0 and hi <= 3:
            return "1-3年"
        elif lo >= 1 and hi <= 3:
            return "1-3年"
        elif lo >= 3 and hi <= 5:
            return "3-5年"
        elif lo >= 5:
            return "5-10年"
        elif hi <= 3:
            return "1-3年"
        elif hi <= 5:
            return "3-5年"
        elif hi <= 10:
            return "5-10年"
        else:
            return "10年+"
    
    # 单值 "X年"
    if lo == 0:
        return "不限"
    elif lo <= 3:
        return "1-3年"
    elif lo <= 5:
        return "3-5年"
    elif lo <= 10:
        return "5-10年"
    else:
        return "10年+"


# ── salary_unit 归一 ──────────────────────────────────────────

def normalize_salary_unit(unit: str | None, salary_avg: int | None, salary_text: str | None) -> tuple[str | None, int | None]:
    """统一 salary_unit 为 month/year/None，必要时转换 salary_avg。"""
    if not unit:
        return None, salary_avg
    
    u = unit.strip().lower()
    
    if u in ("month", "月", "元/月"):
        return "month", salary_avg
    elif u in ("year", "年", "元/年"):
        # 年薪转月薪
        if salary_avg and salary_avg > 0:
            return "month", int(salary_avg / 12)
        return "month", salary_avg
    elif u == "元":
        # "元" 大概率是月薪
        return "month", salary_avg
    elif u == "unavailable":
        return None, salary_avg
    else:
        return "month", salary_avg


# ── 主流程 ────────────────────────────────────────────────────

def main():
    if not DB_PATH.exists():
        print(f"❌ 数据库不存在: {DB_PATH}")
        sys.exit(1)
    
    # 备份
    import shutil
    backup = DB_PATH.parent / f"jobs_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    shutil.copy2(DB_PATH, backup)
    print(f"✅ 备份: {backup}")
    
    conn = sqlite3.connect(str(DB_PATH))
    
    # ── 1. 经验标准化 ──
    print("\n📋 1. 经验字段标准化...")
    rows = conn.execute("SELECT DISTINCT experience FROM jobs").fetchall()
    mapping = {}
    for (raw,) in rows:
        normalized = normalize_experience(raw)
        if raw != normalized:
            mapping[raw] = normalized
    
    updated = 0
    for raw, normalized in mapping.items():
        if raw is None:
            # NULL → '不限' 不改，保留 NULL 语义
            continue
        n = conn.execute("UPDATE jobs SET experience = ? WHERE experience = ?", (normalized, raw)).rowcount
        if n:
            updated += n
            print(f"  '{raw}' → '{normalized}': {n} 条")
    print(f"  总计更新: {updated} 条")
    
    # ── 2. salary_unit 归一 ──
    print("\n📋 2. salary_unit 归一...")
    rows = conn.execute("SELECT DISTINCT salary_unit FROM jobs").fetchall()
    for (unit,) in rows:
        if unit is None:
            continue
        rows_to_update = conn.execute(
            "SELECT id, salary_avg, salary_text FROM jobs WHERE salary_unit = ?", (unit,)
        ).fetchall()
        
        new_unit = None
        new_salary = None
        for row_id, sa, st in rows_to_update:
            new_unit, new_salary = normalize_salary_unit(unit, sa, st)
            if new_unit != unit or new_salary != sa:
                conn.execute(
                    "UPDATE jobs SET salary_unit = ?, salary_avg = ? WHERE id = ?",
                    (new_unit, new_salary, row_id)
                )
        
        count = len(rows_to_update)
        print(f"  '{unit}' → '{new_unit}': {count} 条")
    
    # ── 3. 未来日期修复 ──
    print("\n📋 3. 未来日期修复...")
    today = datetime.now().strftime("%Y-%m-%d")
    future_rows = conn.execute(
        "SELECT id, publish_time, crawl_time FROM jobs WHERE publish_time > ? ORDER BY publish_time",
        (today,)
    ).fetchall()
    
    fixed = 0
    for row_id, pub, crawl in future_rows:
        # 用 crawl_time 替换未来 publish_time
        if crawl:
            # 取 crawl_time 的日期部分
            new_pub = crawl.split(" ")[0] if " " in crawl else crawl
            conn.execute("UPDATE jobs SET publish_time = ? WHERE id = ?", (new_pub, row_id))
            fixed += 1
    print(f"  修复 {fixed} 条未来日期 → 用 crawl_time 替换")
    
    # ── 4. 去重 ──
    print("\n📋 4. 重复岗位去重...")
    dupes = conn.execute("""
        SELECT company_name, title, COUNT(*) as c, GROUP_CONCAT(id) as ids
        FROM jobs
        GROUP BY company_name, title
        HAVING c > 1
        ORDER BY c DESC
    """).fetchall()
    
    removed = 0
    for company, title, count, ids in dupes:
        id_list = ids.split(",")
        # 保留 id 最小的（最早入库的），删除其余
        # 优先保留有薪资的
        keep_id = conn.execute(
            "SELECT id FROM jobs WHERE id IN ({}) ORDER BY (salary_avg IS NULL OR salary_avg = 0), id ASC LIMIT 1".format(
                ",".join(id_list)
            )
        ).fetchone()[0]
        
        to_delete = [int(x) for x in id_list if int(x) != keep_id]
        for did in to_delete:
            conn.execute("DELETE FROM jobs WHERE id = ?", (did,))
            removed += 1
    
    print(f"  重复组: {len(dupes)} 组, 删除: {removed} 条")
    
    conn.commit()
    
    # ── 验证 ──
    print("\n✅ 验证结果:")
    total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    print(f"  总记录: {total}")
    
    print("  experience 分布:")
    for r in conn.execute("SELECT experience, COUNT(*) as c FROM jobs GROUP BY experience ORDER BY c DESC").fetchall():
        print(f"    {r[0]}: {r[1]}")
    
    print("  salary_unit 分布:")
    for r in conn.execute("SELECT salary_unit, COUNT(*) as c FROM jobs GROUP BY salary_unit ORDER BY c DESC").fetchall():
        print(f"    {r[0]}: {r[1]}")
    
    future = conn.execute("SELECT COUNT(*) FROM jobs WHERE publish_time > ?", (today,)).fetchone()[0]
    print(f"  未来日期剩余: {future}")
    
    dupe_count = conn.execute("SELECT COUNT(*) FROM (SELECT company_name, title, COUNT(*) as c FROM jobs GROUP BY company_name, title HAVING c > 1)").fetchone()[0]
    print(f"  重复组剩余: {dupe_count}")
    
    conn.close()
    print(f"\n🎉 数据清洗完成！总记录: {total}")


if __name__ == "__main__":
    main()
