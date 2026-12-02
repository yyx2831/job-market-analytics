"""百度招聘采集器 — 从 talent.baidu.com 抓取社招岗位。

采集方式：
  1. 请求 talent.baidu.com/jobs/social-list?search=<keyword>&city=<city>
  2. 从 HTML 中提取 window.__INITIAL_DATA__ JSON
  3. 解析 listData.listDetailData 获取职位列表
  4. 翻页：page 参数递增

字段映射：
  name → title
  workPlace → city
  serviceCondition → description (任职要求)
  workContent → description (工作内容)
  postType → category
  education → education
  workYears → experience
  recruitNum → recruit_num
  publishDate → publish_time
  bgShortName → department
  orgName → company_name (百度)
  jobId → source_job_id
  postId → external_id

用法:
  python3 scripts/collect_baidu.py --keyword Python --city 成都 --pages 5
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

# ── 常量 ──────────────────────────────────────────────────────

BASE_URL = "https://talent.baidu.com/jobs/social-list"
DETAIL_URL = "https://talent.baidu.com/jobs/detail/SOCIAL/{post_id}"
COMPANY_NAME = "百度"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Referer": "https://talent.baidu.com/jobs/social-list",
}

# ── 数据库 ────────────────────────────────────────────────────

DB_PATH = Path(__file__).parent.parent / "data" / "processed" / "jobs.db"


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def ensure_columns(conn: sqlite3.Connection):
    """确保 jobs 表有需要的列。"""
    cursor = conn.execute("PRAGMA table_info(jobs)")
    cols = {row[1] for row in cursor.fetchall()}
    additions = {
        "recruit_num": "TEXT",
        "department": "TEXT",
    }
    for col, typ in additions.items():
        if col not in cols:
            conn.execute(f"ALTER TABLE jobs ADD COLUMN {col} {typ}")
            print(f"  + 添加列: {col}")
    conn.commit()


# ── 采集 ──────────────────────────────────────────────────────

def fetch_page(keyword: str, city: str, page: int = 1) -> list[dict[str, Any]]:
    """抓取一页百度招聘数据。"""
    params = {"search": keyword, "city": city}
    if page > 1:
        params["page"] = str(page)

    r = requests.get(BASE_URL, params=params, headers=HEADERS, timeout=15)
    if r.status_code != 200:
        print(f"  ⚠️ HTTP {r.status_code}")
        return []

    # 提取 __INITIAL_DATA__
    start = r.text.find("window.__INITIAL_DATA__")
    if start == -1:
        print("  ⚠️ 未找到 __INITIAL_DATA__")
        return []

    json_start = r.text.find("{", start)
    if json_start == -1:
        return []

    # 括号匹配找 JSON 结尾
    depth = 0
    end = json_start
    for i in range(json_start, len(r.text)):
        if r.text[i] == "{":
            depth += 1
        elif r.text[i] == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break

    raw = r.text[json_start:end]
    # 修复 JS → JSON：undefined → null
    raw = re.sub(r"\bundefined\b", "null", raw)
    raw = raw.replace("\\u002F", "/")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"  ⚠️ JSON 解析失败: {e}")
        return []

    jobs = data.get("listData", {}).get("listDetailData", [])
    return jobs


def parse_job(raw: dict[str, Any]) -> dict[str, Any]:
    """将百度招聘原始数据转为统一格式。"""
    # 合并工作内容 + 任职要求为 description
    parts = []
    wc = raw.get("workContent", "")
    sc = raw.get("serviceCondition", "")
    if wc:
        parts.append(f"【工作内容】\n{wc}")
    if sc:
        parts.append(f"【任职要求】\n{sc}")
    description = "\n\n".join(parts)

    # 薪资：百度招聘通常无薪资字段
    salary_text = ""
    salary_min = None
    salary_max = None
    salary_avg = None

    # 城市
    work_place = raw.get("workPlace", "")
    # 可能是 "北京市,上海市" 格式，取第一个
    city = work_place.split(",")[0].strip() if work_place else ""

    # 职位编号
    job_code = ""
    name = raw.get("name", "")
    match = re.search(r"[（(]([JQ]\d{4,8})[）)]", name)
    if match:
        job_code = match.group(1)

    post_id = raw.get("postId", "")
    job_id = raw.get("jobId", "")

    return {
        "title": name,
        "company_name": COMPANY_NAME,
        "city": city,
        "district": None,
        "source": "baidu",
        "source_url": DETAIL_URL.format(post_id=post_id) if post_id else BASE_URL,
        "source_job_id": job_code or job_id[:20] if job_id else "",
        "salary_text": salary_text,
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_avg": salary_avg,
        "salary_months": None,
        "salary_unit": "month",
        "experience": raw.get("workYears", ""),
        "education": raw.get("education", ""),
        "industry": "互联网",
        "company_size": "10000人以上",
        "financing_stage": "已上市",
        "description": description,
        "skills": None,  # 从 description 中后续提取
        "publish_time": raw.get("publishDate", ""),
        "crawl_time": datetime.now().isoformat(),
        "collection_batch": f"baidu_{datetime.now().strftime('%Y%m%d')}",
        "is_active": 1,
        "recruit_num": raw.get("recruitNum", ""),
        "department": raw.get("bgShortName", ""),
    }


def save_jobs(conn: sqlite3.Connection, jobs: list[dict[str, Any]]) -> int:
    """保存岗位到数据库，返回新增数量。"""
    if not jobs:
        return 0

    # 获取已有列
    cursor = conn.execute("PRAGMA table_info(jobs)")
    db_cols = [row[1] for row in cursor.fetchall()]

    # 只保留 DB 中存在的列
    valid_jobs = []
    for job in jobs:
        valid_job = {k: v for k, v in job.items() if k in db_cols}
        valid_jobs.append(valid_job)

    if not valid_jobs:
        return 0

    # 补充 NOT NULL 默认值
    now = datetime.now().isoformat()
    for job in valid_jobs:
        if "created_at" in db_cols and "created_at" not in job:
            job["created_at"] = now
        if "updated_at" in db_cols and "updated_at" not in job:
            job["updated_at"] = now

    cols = list(valid_jobs[0].keys())
    placeholders = ",".join(["?"] * len(cols))
    col_names = ",".join(cols)

    # 去重：按 source + source_job_id
    inserted = 0
    for job in valid_jobs:
        # 检查是否已存在
        if "source" in job and "source_job_id" in job and job["source_job_id"]:
            existing = conn.execute(
                "SELECT id FROM jobs WHERE source=? AND source_job_id=?",
                (job["source"], job["source_job_id"]),
            ).fetchone()
            if existing:
                continue

        values = [job.get(c) for c in cols]
        try:
            conn.execute(
                f"INSERT INTO jobs ({col_names}) VALUES ({placeholders})",
                values,
            )
            inserted += 1
        except sqlite3.IntegrityError:
            pass

    conn.commit()
    return inserted


# ── 主流程 ────────────────────────────────────────────────────

def collect(
    keyword: str = "Python",
    city: str = "成都",
    pages: int = 10,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """采集百度招聘岗位。"""
    db = db_path or DB_PATH
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    ensure_columns(conn)

    total_found = 0
    total_saved = 0
    all_raw_jobs = []

    for page in range(1, pages + 1):
        print(f"  📄 第 {page}/{pages} 页: search={keyword}, city={city}")
        raw_jobs = fetch_page(keyword, city, page)

        if not raw_jobs:
            print(f"     无更多数据，停止")
            break

        all_raw_jobs.extend(raw_jobs)
        total_found += len(raw_jobs)

        # 解析并保存
        parsed = [parse_job(rj) for rj in raw_jobs]
        saved = save_jobs(conn, parsed)
        total_saved += saved
        print(f"     找到 {len(raw_jobs)} 条，新增 {saved} 条")

        if len(raw_jobs) < 10:
            print(f"     最后一页，停止")
            break

        time.sleep(1)  # 礼貌等待

    conn.close()

    stats = {
        "keyword": keyword,
        "city": city,
        "pages_fetched": min(page, pages),
        "total_found": total_found,
        "total_saved": total_saved,
        "timestamp": datetime.now().isoformat(),
    }
    print(f"\n✅ 采集完成: 找到 {total_found} 条，新增 {total_saved} 条")
    return stats


def main():
    parser = argparse.ArgumentParser(description="百度招聘采集器")
    parser.add_argument("--keyword", default="Python", help="搜索关键词")
    parser.add_argument("--city", default="成都", help="城市")
    parser.add_argument("--pages", type=int, default=10, help="最大页数")
    args = parser.parse_args()

    print(f"🔍 百度招聘采集: keyword={args.keyword}, city={args.city}, pages={args.pages}")
    collect(keyword=args.keyword, city=args.city, pages=args.pages)


if __name__ == "__main__":
    main()
