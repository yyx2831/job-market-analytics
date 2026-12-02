"""时序快照引擎 — 定期记录市场指标，支持历史趋势分析。

功能:
  1. 创建快照 — 采集当前 DB 的聚合指标存入 snapshots 表
  2. 快照对比 — 两个快照之间的变化分析
  3. 趋势查询 — 按城市/技能/来源查看历史趋势
  4. 自动快照 — 配合 cron 定期执行

快照内容:
  - 总体指标：岗位量/薪资/来源分布/城市分布
  - 成都专题：成都岗位数/均薪/技能TOP10
  - 技能趋势：TOP 30 技能的需求量和均薪
  - 数据质量：薪资覆盖率/描述覆盖率/活跃率

用法:
  from src.analytics.snapshot_engine import SnapshotEngine
  engine = SnapshotEngine()
  engine.create_snapshot()  # 创建快照
  engine.compare_snapshots(snap1_id, snap2_id)  # 对比
  engine.get_trend(city="成都", metric="salary_avg")  # 趋势
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional


class SnapshotEngine:
    """时序快照引擎。"""

    def __init__(self, db_path: str | Path = "data/processed/jobs.db"):
        self.db_path = Path(db_path)
        self._conn: Optional[sqlite3.Connection] = None
        self._ensure_snapshot_table()

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def _ensure_snapshot_table(self) -> None:
        """创建快照表（如果不存在）。"""
        conn = self._get_conn()
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS market_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                snapshot_time TEXT NOT NULL,
                trigger_type TEXT DEFAULT 'manual',
                -- 总体指标
                total_jobs INTEGER,
                active_jobs INTEGER,
                total_cities INTEGER,
                total_companies INTEGER,
                avg_salary REAL,
                median_salary REAL,
                salary_coverage_pct REAL,
                description_coverage_pct REAL,
                -- 成都专题
                chengdu_jobs INTEGER,
                chengdu_avg_salary REAL,
                chengdu_median_salary REAL,
                -- 来源分布 (JSON)
                source_distribution TEXT,
                -- 城市分布 TOP 15 (JSON)
                city_distribution TEXT,
                -- 成都技能 TOP 20 (JSON)
                chengdu_top_skills TEXT,
                -- 全国技能 TOP 20 (JSON)
                national_top_skills TEXT,
                -- 薪资分位数 (JSON)
                salary_quantiles TEXT,
                -- 经验分布 (JSON)
                experience_distribution TEXT,
                -- 学历分布 (JSON)
                education_distribution TEXT,
                -- 行业分布 TOP 10 (JSON)
                industry_distribution TEXT,
                -- 元数据
                notes TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_snapshots_time ON market_snapshots(snapshot_time);
            CREATE INDEX IF NOT EXISTS idx_snapshots_type ON market_snapshots(trigger_type);
        """)
        conn.commit()

    # ═══════════════════════════════════════
    # 创建快照
    # ═══════════════════════════════════════

    def create_snapshot(
        self, trigger_type: str = "manual", notes: str = ""
    ) -> dict[str, Any]:
        """采集当前 DB 的聚合指标，存入 snapshots 表。"""
        conn = self._get_conn()
        now = datetime.now().isoformat()

        # 总体指标
        total = conn.execute("SELECT count(*) FROM jobs WHERE is_active=1").fetchone()[0]
        active = total  # 现在 total 就是活跃数
        cities = conn.execute("SELECT count(DISTINCT city) FROM jobs WHERE is_active=1 AND city IS NOT NULL").fetchone()[0]
        companies = conn.execute("SELECT count(DISTINCT company_name) FROM jobs WHERE is_active=1 AND company_name IS NOT NULL").fetchone()[0]

        # 薪资
        sal_row = conn.execute(
            "SELECT AVG(salary_avg), COUNT(*) FROM jobs WHERE is_active=1 AND salary_avg > 0"
        ).fetchone()
        avg_salary = sal_row[0] or 0
        salary_count = sal_row[1] or 0
        salary_coverage = round(salary_count / active * 100, 1) if active > 0 else 0

        # 中位数
        median_row = conn.execute(
            "SELECT salary_avg FROM jobs WHERE is_active=1 AND salary_avg > 0 ORDER BY salary_avg"
        ).fetchall()
        median_salary = median_row[len(median_row) // 2][0] if median_row else 0

        # 描述覆盖
        desc_count = conn.execute(
            "SELECT count(*) FROM jobs WHERE is_active=1 AND description IS NOT NULL AND length(description) > 50"
        ).fetchone()[0]
        desc_coverage = round(desc_count / active * 100, 1) if active > 0 else 0

        # 成都
        cd_row = conn.execute(
            "SELECT count(*), AVG(salary_avg) FROM jobs WHERE is_active=1 AND city='成都'"
        ).fetchone()
        chengdu_jobs = cd_row[0] or 0
        chengdu_avg = cd_row[1] or 0

        cd_median_row = conn.execute(
            "SELECT salary_avg FROM jobs WHERE is_active=1 AND city='成都' AND salary_avg > 0 ORDER BY salary_avg"
        ).fetchall()
        chengdu_median = cd_median_row[len(cd_median_row) // 2][0] if cd_median_row else 0

        # 来源分布
        source_dist = {
            r["source"]: r["cnt"]
            for r in conn.execute(
                "SELECT source, count(*) as cnt FROM jobs WHERE is_active=1 GROUP BY source ORDER BY cnt DESC"
            ).fetchall()
        }

        # 城市分布 TOP 15
        city_dist = {
            r["city"]: r["cnt"]
            for r in conn.execute(
                "SELECT city, count(*) as cnt FROM jobs WHERE is_active=1 AND city IS NOT NULL "
                "GROUP BY city ORDER BY cnt DESC LIMIT 15"
            ).fetchall()
        }

        # 成都技能 TOP 20
        chengdu_skills = self._extract_top_skills(conn, city="成都", limit=20)

        # 全国技能 TOP 20
        national_skills = self._extract_top_skills(conn, city=None, limit=20)

        # 薪资分位数
        sal_values = [r[0] for r in conn.execute(
            "SELECT salary_avg FROM jobs WHERE is_active=1 AND salary_avg > 0 ORDER BY salary_avg"
        ).fetchall()]
        quantiles = self._calc_quantiles(sal_values) if sal_values else {}

        # 经验分布
        exp_dist = {
            r["experience"]: r["cnt"]
            for r in conn.execute(
                "SELECT experience, count(*) as cnt FROM jobs WHERE is_active=1 AND experience IS NOT NULL "
                "GROUP BY experience ORDER BY cnt DESC"
            ).fetchall()
        }

        # 学历分布
        edu_dist = {
            r["education"]: r["cnt"]
            for r in conn.execute(
                "SELECT education, count(*) as cnt FROM jobs WHERE is_active=1 AND education IS NOT NULL "
                "GROUP BY education ORDER BY cnt DESC"
            ).fetchall()
        }

        # 行业分布 TOP 10
        ind_dist = {
            r["industry"]: r["cnt"]
            for r in conn.execute(
                "SELECT industry, count(*) as cnt FROM jobs WHERE is_active=1 AND industry IS NOT NULL "
                "GROUP BY industry ORDER BY cnt DESC LIMIT 10"
            ).fetchall()
        }

        # 写入
        conn.execute("""
            INSERT INTO market_snapshots (
                snapshot_time, trigger_type,
                total_jobs, active_jobs, total_cities, total_companies,
                avg_salary, median_salary, salary_coverage_pct, description_coverage_pct,
                chengdu_jobs, chengdu_avg_salary, chengdu_median_salary,
                source_distribution, city_distribution,
                chengdu_top_skills, national_top_skills,
                salary_quantiles,
                experience_distribution, education_distribution, industry_distribution,
                notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            now, trigger_type,
            total, active, cities, companies,
            round(avg_salary, 2), round(median_salary, 2), salary_coverage, desc_coverage,
            chengdu_jobs, round(chengdu_avg, 2), round(chengdu_median, 2),
            json.dumps(source_dist, ensure_ascii=False),
            json.dumps(city_dist, ensure_ascii=False),
            json.dumps(chengdu_skills, ensure_ascii=False),
            json.dumps(national_skills, ensure_ascii=False),
            json.dumps(quantiles),
            json.dumps(exp_dist, ensure_ascii=False),
            json.dumps(edu_dist, ensure_ascii=False),
            json.dumps(ind_dist, ensure_ascii=False),
            notes,
        ))
        conn.commit()

        snap_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        return {
            "snapshot_id": snap_id,
            "snapshot_time": now,
            "trigger_type": trigger_type,
            "active_jobs": active,
            "avg_salary": round(avg_salary, 2),
            "chengdu_jobs": chengdu_jobs,
            "chengdu_avg_salary": round(chengdu_avg, 2),
            "salary_coverage": salary_coverage,
            "desc_coverage": desc_coverage,
            "notes": notes,
        }

    # ═══════════════════════════════════════
    # 快照列表
    # ═══════════════════════════════════════

    def list_snapshots(self, limit: int = 50) -> list[dict[str, Any]]:
        """列出最近的快照。"""
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT id, snapshot_time, trigger_type, active_jobs, avg_salary, "
            "chengdu_jobs, chengdu_avg_salary, salary_coverage_pct, description_coverage_pct, notes "
            "FROM market_snapshots ORDER BY snapshot_time DESC LIMIT ?",
            (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_snapshot(self, snap_id: int) -> dict[str, Any]:
        """获取单个快照详情。"""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT * FROM market_snapshots WHERE id = ?", (snap_id,)
        ).fetchone()
        if not row:
            return {"error": f"快照 {snap_id} 不存在"}
        result = dict(row)
        # 解析 JSON 字段
        for key in ["source_distribution", "city_distribution", "chengdu_top_skills",
                     "national_top_skills", "salary_quantiles",
                     "experience_distribution", "education_distribution",
                     "industry_distribution"]:
            if result.get(key):
                try:
                    result[key] = json.loads(result[key])
                except (json.JSONDecodeError, TypeError):
                    pass
        return result

    # ═══════════════════════════════════════
    # 快照对比
    # ═══════════════════════════════════════

    def compare_snapshots(self, snap1_id: int, snap2_id: int) -> dict[str, Any]:
        """对比两个快照的变化。"""
        s1 = self.get_snapshot(snap1_id)
        s2 = self.get_snapshot(snap2_id)

        if "error" in s1 or "error" in s2:
            return {"error": f"快照不存在: {s1.get('error', '')} {s2.get('error', '')}"}

        # 确保 s1 是较早的
        if s1["snapshot_time"] > s2["snapshot_time"]:
            s1, s2 = s2, s1

        changes = {
            "snap1": {"id": s1["id"], "time": s1["snapshot_time"]},
            "snap2": {"id": s2["id"], "time": s2["snapshot_time"]},
            "time_delta_days": (
                datetime.fromisoformat(s2["snapshot_time"]) -
                datetime.fromisoformat(s1["snapshot_time"])
            ).days,
            "metrics": {},
            "source_changes": {},
            "city_changes": {},
            "skill_changes": {},
        }

        # 数值指标变化
        numeric_fields = [
            "active_jobs", "avg_salary", "median_salary",
            "salary_coverage_pct", "description_coverage_pct",
            "chengdu_jobs", "chengdu_avg_salary", "chengdu_median_salary",
            "total_cities", "total_companies",
        ]
        for field in numeric_fields:
            v1 = s1.get(field, 0) or 0
            v2 = s2.get(field, 0) or 0
            diff = v2 - v1
            pct = round(diff / v1 * 100, 1) if v1 != 0 else 0
            changes["metrics"][field] = {
                "before": v1, "after": v2, "diff": diff, "pct_change": pct,
            }

        # 来源分布变化
        src1 = s1.get("source_distribution", {})
        src2 = s2.get("source_distribution", {})
        all_sources = set(src1.keys()) | set(src2.keys())
        for src in all_sources:
            v1 = src1.get(src, 0)
            v2 = src2.get(src, 0)
            if v1 != v2:
                changes["source_changes"][src] = {"before": v1, "after": v2, "diff": v2 - v1}

        # 城市分布变化
        city1 = s1.get("city_distribution", {})
        city2 = s2.get("city_distribution", {})
        all_cities = set(city1.keys()) | set(city2.keys())
        for city in sorted(all_cities):
            v1 = city1.get(city, 0)
            v2 = city2.get(city, 0)
            if v1 != v2:
                changes["city_changes"][city] = {"before": v1, "after": v2, "diff": v2 - v1}

        # 成都技能变化
        sk1 = {s["skill"]: s for s in s1.get("chengdu_top_skills", [])}
        sk2 = {s["skill"]: s for s in s2.get("chengdu_top_skills", [])}
        all_skills = set(sk1.keys()) | set(sk2.keys())
        for skill in all_skills:
            v1 = sk1.get(skill, {}).get("count", 0)
            v2 = sk2.get(skill, {}).get("count", 0)
            sal1 = sk1.get(skill, {}).get("avg_salary", 0)
            sal2 = sk2.get(skill, {}).get("avg_salary", 0)
            if v1 != v2 or sal1 != sal2:
                changes["skill_changes"][skill] = {
                    "count_before": v1, "count_after": v2, "count_diff": v2 - v1,
                    "salary_before": sal1, "salary_after": sal2,
                    "salary_diff": round(sal2 - sal1, 0) if sal1 and sal2 else 0,
                }

        return changes

    # ═══════════════════════════════════════
    # 趋势查询
    # ═══════════════════════════════════════

    def get_trend(
        self, metric: str = "active_jobs", city: str | None = None,
        days: int = 90,
    ) -> list[dict[str, Any]]:
        """查询某指标的历史趋势。

        Args:
            metric: active_jobs / avg_salary / chengdu_jobs / chengdu_avg_salary /
                    salary_coverage_pct / description_coverage_pct
            city: 未使用（快照已按城市区分成都指标）
            days: 查询最近 N 天
        """
        conn = self._get_conn()
        since = (datetime.now() - timedelta(days=days)).isoformat()

        valid_metrics = [
            "active_jobs", "avg_salary", "median_salary",
            "chengdu_jobs", "chengdu_avg_salary", "chengdu_median_salary",
            "salary_coverage_pct", "description_coverage_pct",
            "total_cities", "total_companies",
        ]
        if metric not in valid_metrics:
            return [{"error": f"无效指标: {metric}, 可选: {valid_metrics}"}]

        rows = conn.execute(
            f"SELECT id, snapshot_time, {metric} as value, trigger_type "
            f"FROM market_snapshots WHERE snapshot_time >= ? "
            f"ORDER BY snapshot_time ASC",
            (since,)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_skill_trend(self, skill: str, days: int = 90) -> list[dict[str, Any]]:
        """查询某技能的需求量趋势（从快照的 chengdu_top_skills 中提取）。"""
        conn = self._get_conn()
        since = (datetime.now() - timedelta(days=days)).isoformat()

        rows = conn.execute(
            "SELECT id, snapshot_time, chengdu_top_skills, national_top_skills "
            "FROM market_snapshots WHERE snapshot_time >= ? ORDER BY snapshot_time ASC",
            (since,)
        ).fetchall()

        trend = []
        for row in rows:
            cd_skills = json.loads(row["chengdu_top_skills"]) if row["chengdu_top_skills"] else []
            nat_skills = json.loads(row["national_top_skills"]) if row["national_top_skills"] else []

            cd_match = next((s for s in cd_skills if s.get("skill") == skill), None)
            nat_match = next((s for s in nat_skills if s.get("skill") == skill), None)

            trend.append({
                "snapshot_id": row["id"],
                "snapshot_time": row["snapshot_time"],
                "chengdu_count": cd_match["count"] if cd_match else 0,
                "chengdu_avg_salary": cd_match["avg_salary"] if cd_match else 0,
                "national_count": nat_match["count"] if nat_match else 0,
                "national_avg_salary": nat_match["avg_salary"] if nat_match else 0,
            })

        return trend

    # ═══════════════════════════════════════
    # 辅助方法
    # ═══════════════════════════════════════

    def _extract_top_skills(
        self, conn: sqlite3.Connection, city: str | None = None, limit: int = 20
    ) -> list[dict[str, Any]]:
        """从数据库提取 TOP 技能。"""
        where = "is_active=1 AND skills IS NOT NULL AND skills != ''"
        params: tuple = ()
        if city:
            where += " AND city = ?"
            params = (city,)

        rows = conn.execute(
            f"SELECT skills, salary_avg FROM jobs WHERE {where}", params
        ).fetchall()

        skill_data: dict[str, dict] = {}
        for row in rows:
            skills_str = row["skills"]
            try:
                items = json.loads(skills_str)
            except (json.JSONDecodeError, TypeError):
                items = [s.strip() for s in str(skills_str).split(",") if s.strip()]

            sal = row["salary_avg"] or 0
            for s in items:
                s = str(s).strip()
                if s:
                    if s not in skill_data:
                        skill_data[s] = {"count": 0, "salary_sum": 0, "salary_count": 0}
                    skill_data[s]["count"] += 1
                    if sal > 0:
                        skill_data[s]["salary_sum"] += sal
                        skill_data[s]["salary_count"] += 1

        result = []
        for skill, data in sorted(skill_data.items(), key=lambda x: x[1]["count"], reverse=True)[:limit]:
            avg_sal = round(data["salary_sum"] / data["salary_count"]) if data["salary_count"] > 0 else 0
            result.append({
                "skill": skill,
                "count": data["count"],
                "avg_salary": avg_sal,
            })
        return result

    def _calc_quantiles(self, values: list[int | float]) -> dict[str, float]:
        """计算分位数。"""
        if not values:
            return {}
        n = len(values)
        return {
            "P10": round(values[int(n * 0.10)]),
            "P25": round(values[int(n * 0.25)]),
            "P50": round(values[int(n * 0.50)]),
            "P75": round(values[int(n * 0.75)]),
            "P90": round(values[int(n * 0.90)]),
        }

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None
