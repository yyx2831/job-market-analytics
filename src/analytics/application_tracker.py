"""投递追踪系统 — 管理求职全流程状态。

功能：
  - 添加/移除追踪岗位
  - 更新投递状态（感兴趣 → 已投递 → 面试中 → 已offer → 已拒绝）
  - 记录投递日期、面试日期、备注
  - 统计求职漏斗
  - 时间线视图

状态流转：
  interested → applied → interviewing → offered → accepted / rejected
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import pandas as pd


# ── 状态定义 ──────────────────────────────────────────────────

STATUS_FLOW = [
    ("interested", "感兴趣", "🟡"),
    ("applied", "已投递", "🔵"),
    ("interviewing", "面试中", "🟣"),
    ("offered", "已Offer", "🟢"),
    ("accepted", "已接受", "✅"),
    ("rejected", "已拒绝", "🔴"),
]

STATUS_MAP = {s[0]: {"label": s[1], "icon": s[2]} for s in STATUS_FLOW}
STATUS_ORDER = [s[0] for s in STATUS_FLOW]

VALID_STATUSES = set(STATUS_ORDER)


# ── 数据库操作 ──────────────────────────────────────────────────

def _get_db_path(db_path: str | Path) -> str:
    return str(db_path)


def init_tracking_table(db_path: str | Path) -> None:
    """初始化投递追踪表（幂等）。"""
    conn = sqlite3.connect(_get_db_path(db_path))
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS application_tracking (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'interested',
                applied_date TEXT,
                interview_dates TEXT,  -- JSON array of ISO strings
                offer_date TEXT,
                offer_salary INTEGER,
                notes TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                UNIQUE(job_id),
                FOREIGN KEY (job_id) REFERENCES jobs(id)
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_tracking_status
            ON application_tracking(status)
        """)
        conn.commit()
    finally:
        conn.close()


def add_to_tracking(
    db_path: str | Path,
    job_id: int,
    status: str = "interested",
    notes: str = "",
) -> bool:
    """添加岗位到追踪列表。如果已存在则更新状态。"""
    if status not in VALID_STATUSES:
        raise ValueError(f"无效状态: {status}, 可选: {VALID_STATUSES}")

    init_tracking_table(db_path)
    conn = sqlite3.connect(_get_db_path(db_path))
    try:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        applied_date = now if status == "applied" else None

        conn.execute("""
            INSERT INTO application_tracking (job_id, status, applied_date, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(job_id) DO UPDATE SET
                status=excluded.status,
                applied_date=COALESCE(excluded.applied_date, application_tracking.applied_date),
                notes=CASE WHEN excluded.notes != '' THEN excluded.notes ELSE application_tracking.notes END,
                updated_at=excluded.updated_at
        """, (job_id, status, applied_date, notes, now, now))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def update_status(
    db_path: str | Path,
    job_id: int,
    status: str,
    notes: Optional[str] = None,
    offer_salary: Optional[int] = None,
) -> bool:
    """更新追踪岗位状态。"""
    if status not in VALID_STATUSES:
        raise ValueError(f"无效状态: {status}")

    init_tracking_table(db_path)
    conn = sqlite3.connect(_get_db_path(db_path))
    try:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        updates = ["status=?", "updated_at=?"]
        params = [status, now]

        if status == "applied":
            updates.append("applied_date=?")
            params.append(now)
        elif status == "offered":
            updates.append("offer_date=?")
            params.append(now)
            if offer_salary is not None:
                updates.append("offer_salary=?")
                params.append(offer_salary)

        if notes is not None:
            updates.append("notes=?")
            params.append(notes)

        params.append(job_id)
        sql = f"UPDATE application_tracking SET {', '.join(updates)} WHERE job_id=?"
        cursor = conn.execute(sql, params)
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def add_interview_date(
    db_path: str | Path,
    job_id: int,
    interview_date: str,
) -> bool:
    """添加面试日期。"""
    init_tracking_table(db_path)
    conn = sqlite3.connect(_get_db_path(db_path))
    try:
        row = conn.execute(
            "SELECT interview_dates FROM application_tracking WHERE job_id=?",
            (job_id,)
        ).fetchone()

        dates = []
        if row and row[0]:
            try:
                dates = json.loads(row[0])
            except json.JSONDecodeError:
                dates = []

        dates.append(interview_date)
        dates.sort()

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "UPDATE application_tracking SET interview_dates=?, updated_at=? WHERE job_id=?",
            (json.dumps(dates), now, job_id)
        )
        conn.commit()
        return True
    finally:
        conn.close()


def remove_from_tracking(db_path: str | Path, job_id: int) -> bool:
    """从追踪列表移除。"""
    init_tracking_table(db_path)
    conn = sqlite3.connect(_get_db_path(db_path))
    try:
        cursor = conn.execute(
            "DELETE FROM application_tracking WHERE job_id=?", (job_id,)
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def get_tracking_list(
    db_path: str | Path,
    status: Optional[str] = None,
) -> pd.DataFrame:
    """获取追踪列表，关联岗位详情。"""
    init_tracking_table(db_path)
    conn = sqlite3.connect(_get_db_path(db_path))
    try:
        where_clause = ""
        params = []
        if status and status in VALID_STATUSES:
            where_clause = "WHERE at.status = ?"
            params.append(status)

        sql = f"""
            SELECT at.*, j.title, j.company_name, j.city, j.salary_avg,
                   j.salary_text, j.experience, j.education, j.skills,
                   j.source
            FROM application_tracking at
            LEFT JOIN jobs j ON at.job_id = j.id
            {where_clause}
            ORDER BY at.updated_at DESC
        """
        df = pd.read_sql(sql, conn, params=params)
        return df
    finally:
        conn.close()


def get_tracking_stats(db_path: str | Path) -> dict[str, Any]:
    """获取求职漏斗统计。"""
    init_tracking_table(db_path)
    conn = sqlite3.connect(_get_db_path(db_path))
    try:
        rows = conn.execute("""
            SELECT status, COUNT(*) as cnt
            FROM application_tracking
            GROUP BY status
        """).fetchall()

        counts = {r[0]: r[1] for r in rows}
        total = sum(counts.values())

        # 按流程顺序构建漏斗
        funnel = []
        for status_key, label, icon in STATUS_FLOW:
            cnt = counts.get(status_key, 0)
            funnel.append({
                "status": status_key,
                "label": label,
                "icon": icon,
                "count": cnt,
                "pct": (cnt / total * 100) if total > 0 else 0,
            })

        return {
            "total": total,
            "funnel": funnel,
            "by_status": counts,
        }
    finally:
        conn.close()


def get_job_status(db_path: str | Path, job_id: int) -> Optional[dict]:
    """查询单个岗位的追踪状态。"""
    init_tracking_table(db_path)
    conn = sqlite3.connect(_get_db_path(db_path))
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT * FROM application_tracking WHERE job_id=?",
            (job_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


# ── 面试复盘 ──────────────────────────────────────────────────

def init_interview_review_table(db_path: str | Path) -> None:
    """初始化面试复盘表（幂等）。"""
    conn = sqlite3.connect(_get_db_path(db_path))
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS interview_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL,
                review_date TEXT NOT NULL,
                round INTEGER DEFAULT 1,
                interview_type TEXT DEFAULT '技术',
                difficulty TEXT DEFAULT '中等',
                questions TEXT,
                self_rating INTEGER DEFAULT 3,
                went_well TEXT,
                needs_improvement TEXT,
                lessons_learned TEXT,
                next_action TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (job_id) REFERENCES jobs(id)
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_review_job_id
            ON interview_reviews(job_id)
        """)
        conn.commit()
    finally:
        conn.close()


def add_review(
    db_path: str | Path,
    job_id: int,
    review_date: str,
    round: int = 1,
    interview_type: str = "技术",
    difficulty: str = "中等",
    questions: str = "",
    self_rating: int = 3,
    went_well: str = "",
    needs_improvement: str = "",
    lessons_learned: str = "",
    next_action: str = "",
) -> bool:
    """添加面试复盘记录。"""
    init_interview_review_table(db_path)
    conn = sqlite3.connect(_get_db_path(db_path))
    try:
        conn.execute("""
            INSERT INTO interview_reviews
            (job_id, review_date, round, interview_type, difficulty,
             questions, self_rating, went_well, needs_improvement,
             lessons_learned, next_action)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (job_id, review_date, round, interview_type, difficulty,
              questions, self_rating, went_well, needs_improvement,
              lessons_learned, next_action))
        conn.commit()
        return True
    finally:
        conn.close()


def get_reviews(db_path: str | Path, job_id: int = None) -> pd.DataFrame:
    """获取面试复盘列表。"""
    init_interview_review_table(db_path)
    conn = sqlite3.connect(_get_db_path(db_path))
    try:
        if job_id:
            sql = """
                SELECT r.*, j.title, j.company_name, j.salary_avg
                FROM interview_reviews r
                LEFT JOIN jobs j ON r.job_id = j.id
                WHERE r.job_id = ?
                ORDER BY r.review_date DESC
            """
            return pd.read_sql(sql, conn, params=[job_id])
        else:
            sql = """
                SELECT r.*, j.title, j.company_name, j.salary_avg
                FROM interview_reviews r
                LEFT JOIN jobs j ON r.job_id = j.id
                ORDER BY r.review_date DESC
            """
            return pd.read_sql(sql, conn)
    finally:
        conn.close()


def get_review_stats(db_path: str | Path) -> dict:
    """获取面试复盘统计。"""
    init_interview_review_table(db_path)
    conn = sqlite3.connect(_get_db_path(db_path))
    try:
        total = conn.execute("SELECT COUNT(*) FROM interview_reviews").fetchone()[0]
        avg_rating = conn.execute("SELECT AVG(self_rating) FROM interview_reviews").fetchone()[0]
        by_type = conn.execute("""
            SELECT interview_type, COUNT(*) as cnt
            FROM interview_reviews GROUP BY interview_type
        """).fetchall()
        by_difficulty = conn.execute("""
            SELECT difficulty, COUNT(*) as cnt
            FROM interview_reviews GROUP BY difficulty
        """).fetchall()
        return {
            "total": total,
            "avg_rating": round(avg_rating, 1) if avg_rating else 0,
            "by_type": {r[0]: r[1] for r in by_type},
            "by_difficulty": {r[0]: r[1] for r in by_difficulty},
        }
    finally:
        conn.close()


def delete_review(db_path: str | Path, review_id: int) -> bool:
    """删除复盘记录。"""
    init_interview_review_table(db_path)
    conn = sqlite3.connect(_get_db_path(db_path))
    try:
        cursor = conn.execute("DELETE FROM interview_reviews WHERE id=?", (review_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()
