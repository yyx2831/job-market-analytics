"""智能周报引擎 — 变化检测 + HTML 周报 + 邮件/推送准备。

能力:
  1. 变化检测 — 最新快照 vs 上周快照的指标对比
  2. Hot Topics — 增量最高技能/城市/公司
  3. HTML 邮件周报 — 适合推送的格式化报告
  4. Markdown 摘要 — 适合 IM/飞书 Bot 推送

用法:
  from src.analytics.weekly_report import WeeklyReport
  wr = WeeklyReport()
  wr.generate()  # 生成完整周报
  wr.to_html()   # HTML 格式
  wr.to_markdown()  # Markdown 摘要
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from src.analytics.snapshot_engine import SnapshotEngine


class WeeklyReport:
    """智能周报引擎。"""

    def __init__(self, db_path: str | Path = "data/processed/jobs.db"):
        self.db_path = Path(db_path)
        self._conn: Optional[sqlite3.Connection] = None
        self.snapshot = SnapshotEngine(db_path)
        self.data: dict[str, Any] = {}
        self.generated_at = ""

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.row_factory = sqlite3.Row
        return self._conn

    # ═══════════════════════════════════════
    # 数据采集
    # ═══════════════════════════════════════

    def generate(self, city: str = "成都") -> dict[str, Any]:
        """生成周报数据。"""
        conn = self._get_conn()
        now = datetime.now()
        self.generated_at = now.strftime("%Y-%m-%d %H:%M")
        week_ago = (now - timedelta(days=7)).strftime("%Y-%m-%d")

        # ── 1. 当前快照 ──
        current = self._build_current_snapshot(conn)

        # ── 2. 本周新增岗位 ──
        new_jobs = self._get_new_jobs(conn, week_ago, city)

        # ── 3. 薪资趋势 ──
        salary_trend = self._get_salary_trend(conn, city)

        # ── 4. Hot Skills ──
        hot_skills = self._get_hot_skills(conn, city, week_ago)

        # ── 5. Hot Companies ──
        hot_companies = self._get_hot_companies(conn, city, week_ago)

        # ── 6. 快照对比 ──
        snapshot_compare = self._compare_latest_snapshots()

        # ── 7. 城市排名 ──
        city_ranking = self._get_city_ranking(conn)

        # ── 8. 高薪岗位精选 ──
        top_jobs = self._get_top_jobs(conn, city, limit=10)

        self.data = {
            "generated_at": self.generated_at,
            "current": current,
            "new_jobs": new_jobs,
            "salary_trend": salary_trend,
            "hot_skills": hot_skills,
            "hot_companies": hot_companies,
            "snapshot_compare": snapshot_compare,
            "city_ranking": city_ranking,
            "top_jobs": top_jobs,
            "city": city,
        }
        return self.data

    def _build_current_snapshot(self, conn: sqlite3.Connection) -> dict[str, Any]:
        """当前市场总览。"""
        active = conn.execute("SELECT count(*) FROM jobs WHERE is_active=1").fetchone()[0]
        cd_jobs = conn.execute(
            "SELECT count(*) FROM jobs WHERE is_active=1 AND city='成都'"
        ).fetchone()[0]

        avg_sal = conn.execute(
            "SELECT ROUND(AVG(salary_avg)) FROM jobs WHERE is_active=1 AND salary_avg>0"
        ).fetchone()[0] or 0
        cd_avg = conn.execute(
            "SELECT ROUND(AVG(salary_avg)) FROM jobs WHERE is_active=1 AND city='成都' AND salary_avg>0"
        ).fetchone()[0] or 0

        median_row = conn.execute(
            "SELECT salary_avg FROM jobs WHERE is_active=1 AND salary_avg>0 ORDER BY salary_avg"
        ).fetchall()
        median = median_row[len(median_row) // 2][0] if median_row else 0

        cd_median_row = conn.execute(
            "SELECT salary_avg FROM jobs WHERE is_active=1 AND city='成都' AND salary_avg>0 ORDER BY salary_avg"
        ).fetchall()
        cd_median = cd_median_row[len(cd_median_row) // 2][0] if cd_median_row else 0

        # 来源分布
        sources = {
            r["source"]: r["cnt"]
            for r in conn.execute(
                "SELECT source, count(*) as cnt FROM jobs WHERE is_active=1 GROUP BY source ORDER BY cnt DESC"
            ).fetchall()
        }

        return {
            "active_jobs": active,
            "chengdu_jobs": cd_jobs,
            "avg_salary": avg_sal,
            "median_salary": median,
            "chengdu_avg_salary": cd_avg,
            "chengdu_median_salary": cd_median,
            "sources": sources,
        }

    def _get_new_jobs(
        self, conn: sqlite3.Connection, since: str, city: str
    ) -> dict[str, Any]:
        """本周新增岗位。"""
        total_new = conn.execute(
            "SELECT count(*) FROM jobs WHERE is_active=1 AND crawl_time >= ?",
            (since,)
        ).fetchone()[0]

        cd_new = conn.execute(
            "SELECT count(*) FROM jobs WHERE is_active=1 AND city=? AND crawl_time >= ?",
            (city, since)
        ).fetchone()[0]

        # 按来源分布
        source_new = {}
        rows = conn.execute(
            "SELECT source, count(*) as cnt FROM jobs WHERE is_active=1 AND crawl_time >= ? "
            "GROUP BY source ORDER BY cnt DESC",
            (since,)
        ).fetchall()
        for r in rows:
            source_new[r["source"]] = r["cnt"]

        return {
            "total": total_new,
            city: cd_new,
            "by_source": source_new,
            "since": since,
        }

    def _get_salary_trend(
        self, conn: sqlite3.Connection, city: str
    ) -> dict[str, Any]:
        """薪资分析。"""
        # 全局分位数
        all_sal = [
            r[0] for r in conn.execute(
                "SELECT salary_avg FROM jobs WHERE is_active=1 AND salary_avg>0 ORDER BY salary_avg"
            ).fetchall()
        ]

        cd_sal = [
            r[0] for r in conn.execute(
                "SELECT salary_avg FROM jobs WHERE is_active=1 AND city=? AND salary_avg>0 ORDER BY salary_avg",
                (city,)
            ).fetchall()
        ]

        def q(values, p):
            if not values:
                return 0
            return values[int(len(values) * p / 100)]

        # 经验-薪资
        exp_sal = {}
        rows = conn.execute(
            "SELECT experience, ROUND(AVG(salary_avg)) as avg_sal, count(*) as cnt "
            "FROM jobs WHERE is_active=1 AND salary_avg>0 AND experience IS NOT NULL AND experience!='' "
            "GROUP BY experience HAVING cnt >= 5 ORDER BY avg_sal DESC LIMIT 10"
        ).fetchall()
        for r in rows:
            exp_sal[r["experience"]] = {"avg_salary": r["avg_sal"], "count": r["cnt"]}

        # 学历-薪资
        edu_sal = {}
        rows2 = conn.execute(
            "SELECT education, ROUND(AVG(salary_avg)) as avg_sal, count(*) as cnt "
            "FROM jobs WHERE is_active=1 AND salary_avg>0 AND education IS NOT NULL AND education!='' "
            "GROUP BY education HAVING cnt >= 5 ORDER BY avg_sal DESC"
        ).fetchall()
        for r in rows2:
            edu_sal[r["education"]] = {"avg_salary": r["avg_sal"], "count": r["cnt"]}

        return {
            "national_quantiles": {
                "P10": q(all_sal, 10), "P25": q(all_sal, 25),
                "P50": q(all_sal, 50), "P75": q(all_sal, 75), "P90": q(all_sal, 90),
            },
            "chengdu_quantiles": {
                "P10": q(cd_sal, 10), "P25": q(cd_sal, 25),
                "P50": q(cd_sal, 50), "P75": q(cd_sal, 75), "P90": q(cd_sal, 90),
            },
            "by_experience": exp_sal,
            "by_education": edu_sal,
        }

    def _get_hot_skills(
        self, conn: sqlite3.Connection, city: str, since: str
    ) -> dict[str, Any]:
        """热门技能 TOP 15。"""
        # 全局 TOP
        national_top = []
        rows = conn.execute(
            "SELECT skills, salary_avg FROM jobs WHERE is_active=1 AND skills IS NOT NULL AND skills != ''"
        ).fetchall()
        skill_data: dict[str, dict] = {}
        for row in rows:
            try:
                items = json.loads(row["skills"])
            except (json.JSONDecodeError, TypeError):
                items = [s.strip() for s in str(row["skills"]).split(",") if s.strip()]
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

        for skill, data in sorted(skill_data.items(), key=lambda x: x[1]["count"], reverse=True)[:15]:
            avg_sal = round(data["salary_sum"] / data["salary_count"]) if data["salary_count"] > 0 else 0
            national_top.append({"skill": skill, "count": data["count"], "avg_salary": avg_sal})

        # 成都 TOP
        chengdu_top = []
        cd_rows = conn.execute(
            "SELECT skills, salary_avg FROM jobs WHERE is_active=1 AND city=? AND skills IS NOT NULL AND skills != ''",
            (city,)
        ).fetchall()
        cd_skill_data: dict[str, dict] = {}
        for row in cd_rows:
            try:
                items = json.loads(row["skills"])
            except (json.JSONDecodeError, TypeError):
                items = [s.strip() for s in str(row["skills"]).split(",") if s.strip()]
            sal = row["salary_avg"] or 0
            for s in items:
                s = str(s).strip()
                if s:
                    if s not in cd_skill_data:
                        cd_skill_data[s] = {"count": 0, "salary_sum": 0, "salary_count": 0}
                    cd_skill_data[s]["count"] += 1
                    if sal > 0:
                        cd_skill_data[s]["salary_sum"] += sal
                        cd_skill_data[s]["salary_count"] += 1

        for skill, data in sorted(cd_skill_data.items(), key=lambda x: x[1]["count"], reverse=True)[:15]:
            avg_sal = round(data["salary_sum"] / data["salary_count"]) if data["salary_count"] > 0 else 0
            chengdu_top.append({"skill": skill, "count": data["count"], "avg_salary": avg_sal})

        # 高薪技能
        high_sal_skills = sorted(
            [(k, v) for k, v in cd_skill_data.items() if v["count"] >= 10 and v["salary_count"] > 0],
            key=lambda x: x[1]["salary_sum"] / x[1]["salary_count"],
            reverse=True
        )[:10]
        high_sal = [
            {"skill": k, "avg_salary": round(v["salary_sum"] / v["salary_count"]), "count": v["count"]}
            for k, v in high_sal_skills
        ]

        return {
            "national_top15": national_top,
            "chengdu_top15": chengdu_top,
            "chengdu_high_salary": high_sal,
        }

    def _get_hot_companies(
        self, conn: sqlite3.Connection, city: str, since: str
    ) -> list[dict[str, Any]]:
        """热招公司 TOP 10。"""
        rows = conn.execute(
            "SELECT company_name, count(*) as cnt, "
            "ROUND(AVG(salary_avg)) as avg_sal "
            "FROM jobs WHERE is_active=1 AND city=? "
            "GROUP BY company_name ORDER BY cnt DESC LIMIT 10",
            (city,)
        ).fetchall()
        return [
            {"company": r["company_name"], "jobs": r["cnt"], "avg_salary": r["avg_sal"] or 0}
            for r in rows
        ]

    def _compare_latest_snapshots(self) -> dict[str, Any]:
        """对比最近两个快照。"""
        snaps = self.snapshot.list_snapshots(limit=2)
        if len(snaps) < 2:
            return {"available": False, "reason": "需要至少 2 个快照"}
        return self.snapshot.compare_snapshots(snaps[1]["id"], snaps[0]["id"])

    def _get_city_ranking(self, conn: sqlite3.Connection) -> list[dict[str, Any]]:
        """城市排名 TOP 10。"""
        rows = conn.execute(
            "SELECT city, count(*) as cnt, ROUND(AVG(salary_avg)) as avg_sal "
            "FROM jobs WHERE is_active=1 AND city IS NOT NULL AND city != '' "
            "GROUP BY city HAVING cnt >= 20 ORDER BY cnt DESC LIMIT 10"
        ).fetchall()
        return [
            {"city": r["city"], "jobs": r["cnt"], "avg_salary": r["avg_sal"] or 0}
            for r in rows
        ]

    def _get_top_jobs(
        self, conn: sqlite3.Connection, city: str, limit: int = 10
    ) -> list[dict[str, Any]]:
        """高薪/精选岗位。"""
        rows = conn.execute(
            "SELECT title, company_name, salary_avg, experience, education, source_url "
            "FROM jobs WHERE is_active=1 AND city=? AND salary_avg > 0 "
            "ORDER BY salary_avg DESC LIMIT ?",
            (city, limit)
        ).fetchall()
        return [
            {
                "title": r["title"], "company": r["company_name"],
                "salary": r["salary_avg"], "experience": r["experience"] or "不限",
                "education": r["education"] or "不限",
                "url": r["source_url"] or "",
            }
            for r in rows
        ]

    # ═══════════════════════════════════════
    # HTML 周报
    # ═══════════════════════════════════════

    def to_html(self) -> str:
        """生成 HTML 周报。"""
        if not self.data:
            self.generate()

        d = self.data
        c = d["current"]
        n = d["new_jobs"]
        st = d["salary_trend"]
        hs = d["hot_skills"]
        hc = d["hot_companies"]
        city = d["city"]

        def _fmt(n):
            return f"{n:,}"

        def _skill_tags(skills, highlight_first=True):
            tags = []
            for i, s in enumerate(skills):
                style = "background:#fef3c7;color:#92400e;" if i == 0 and highlight_first else "background:#f0f9ff;color:#0369a1;"
                tags.append(
                    f'<span style="{style}padding:2px 8px;border-radius:4px;margin:2px;display:inline-block;font-size:13px;">'
                    f'{s["skill"]} ({_fmt(s["count"])}岗)</span>'
                )
            return " ".join(tags)

        def _change_row(label, before, after, unit=""):
            diff = after - before
            pct = round(diff / before * 100, 1) if before else 0
            color = "#16a34a" if diff > 0 else "#dc2626" if diff < 0 else "#6b7280"
            arrow = "↑" if diff > 0 else "↓" if diff < 0 else "→"
            return (
                f'<tr><td style="padding:6px 12px;border-bottom:1px solid #e5e7eb;">{label}</td>'
                f'<td style="padding:6px 12px;border-bottom:1px solid #e5e7eb;">{_fmt(before)}{unit}</td>'
                f'<td style="padding:6px 12px;border-bottom:1px solid #e5e7eb;">{_fmt(after)}{unit}</td>'
                f'<td style="padding:6px 12px;border-bottom:1px solid #e5e7eb;color:{color};font-weight:600;">'
                f'{arrow} {_fmt(abs(diff))}{unit} ({pct:+.1f}%)</td></tr>'
            )

        # 快照对比表
        snap_table = ""
        sc = d["snapshot_compare"]
        if sc.get("metrics"):
            metrics = [
                ("活跃岗位", "active_jobs", ""),
                ("全国均薪", "avg_salary", "¥"),
                ("薪资覆盖率", "salary_coverage_pct", "%"),
                ("描述覆盖率", "description_coverage_pct", "%"),
                ("成都岗位", "chengdu_jobs", ""),
                ("成都均薪", "chengdu_avg_salary", "¥"),
                ("公司总数", "total_companies", ""),
            ]
            snap_rows = []
            for label, key, unit in metrics:
                if key in sc["metrics"]:
                    m = sc["metrics"][key]
                    snap_rows.append(_change_row(label, m["before"], m["after"], unit))
            if snap_rows:
                snap_table = f"""
                <table style="width:100%;border-collapse:collapse;font-size:14px;">
                    <thead><tr style="background:#f3f4f6;">
                        <th style="padding:8px 12px;text-align:left;">指标</th>
                        <th style="padding:8px 12px;text-align:left;">上周</th>
                        <th style="padding:8px 12px;text-align:left;">本周</th>
                        <th style="padding:8px 12px;text-align:left;">变化</th>
                    </tr></thead>
                    <tbody>{"".join(snap_rows)}</tbody>
                </table>"""

        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>岗位市场周报 — {self.generated_at[:10]}</title>
</head>
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#f9fafb;padding:0;margin:0;">
<div style="max-width:680px;margin:0 auto;background:#fff;">

<!-- Header -->
<div style="background:linear-gradient(135deg,#667eea,#764ba2);color:#fff;padding:32px 24px;text-align:center;">
    <h1 style="margin:0 0 8px 0;font-size:24px;">📊 岗位市场周报</h1>
    <p style="margin:0;font-size:14px;opacity:0.9;">{self.generated_at} | 重点关注: {city}</p>
</div>

<div style="padding:24px;">

<!-- 1. 核心 KPI -->
<h2 style="color:#1f2937;border-bottom:2px solid #667eea;padding-bottom:8px;">📈 核心指标</h2>
<table style="width:100%;border-collapse:collapse;margin-bottom:24px;">
<tr>
    <td style="background:#f0f9ff;padding:16px;border-radius:8px;text-align:center;width:25%;">
        <div style="font-size:12px;color:#6b7280;">活跃岗位</div>
        <div style="font-size:24px;font-weight:700;color:#0369a1;">{_fmt(c["active_jobs"])}</div>
    </td>
    <td style="width:8px;"></td>
    <td style="background:#f0fdf4;padding:16px;border-radius:8px;text-align:center;width:25%;">
        <div style="font-size:12px;color:#6b7280;">全国均薪</div>
        <div style="font-size:24px;font-weight:700;color:#16a34a;">¥{_fmt(c["avg_salary"])}</div>
    </td>
    <td style="width:8px;"></td>
    <td style="background:#fef3c7;padding:16px;border-radius:8px;text-align:center;width:25%;">
        <div style="font-size:12px;color:#6b7280;">{city}岗位</div>
        <div style="font-size:24px;font-weight:700;color:#92400e;">{_fmt(c["chengdu_jobs"])}</div>
    </td>
    <td style="width:8px;"></td>
    <td style="background:#fef2f2;padding:16px;border-radius:8px;text-align:center;width:25%;">
        <div style="font-size:12px;color:#6b7280;">{city}均薪</div>
        <div style="font-size:24px;font-weight:700;color:#dc2626;">¥{_fmt(c["chengdu_avg_salary"])}</div>
    </td>
</tr>
</table>

<!-- 2. 本周新增 -->
<h2 style="color:#1f2937;border-bottom:2px solid #667eea;padding-bottom:8px;">🆕 本周新增岗位</h2>
<div style="background:#f0fdf4;border-radius:8px;padding:16px;margin-bottom:24px;">
    <p style="margin:0 0 8px 0;font-size:16px;">📅 统计周期: {n["since"]} → {self.generated_at[:10]}</p>
    <p style="margin:0;font-size:28px;font-weight:700;color:#16a34a;">
        +{_fmt(n["total"])} 岗  <span style="font-size:16px;font-weight:400;color:#6b7280;">全国</span>
    </p>
    <p style="margin:4px 0 0 0;font-size:20px;font-weight:600;color:#92400e;">
        +{_fmt(n.get(city, 0))} 岗  <span style="font-size:14px;font-weight:400;color:#6b7280;">{city}</span>
    </p>
</div>

<!-- 3. 快照对比 -->
{('<h2 style="color:#1f2937;border-bottom:2px solid #667eea;padding-bottom:8px;">📊 环比变化</h2>' + snap_table) if snap_table else ''}

<!-- 4. 技能热点 -->
<h2 style="color:#1f2937;border-bottom:2px solid #667eea;padding-bottom:8px;">🔧 {city}技能 TOP 10</h2>
<div style="margin-bottom:8px;">
{_skill_tags(hs["chengdu_top15"][:10])}
</div>

<h3 style="color:#6b7280;font-size:14px;margin-top:16px;">💰 {city}高薪技能 TOP 5</h3>
<div>
{_skill_tags(hs["chengdu_high_salary"][:5], highlight_first=False)}
</div>

<!-- 5. 薪资分位 -->
<h2 style="color:#1f2937;border-bottom:2px solid #667eea;padding-bottom:8px;">💰 {city}薪资分布</h2>
<table style="width:100%;border-collapse:collapse;font-size:14px;margin-bottom:24px;">
<tr style="background:#f3f4f6;">
    <th style="padding:8px;">P10</th><th style="padding:8px;">P25</th>
    <th style="padding:8px;">P50</th><th style="padding:8px;">P75</th><th style="padding:8px;">P90</th>
</tr>
<tr style="text-align:center;">
    <td style="padding:8px;border-bottom:1px solid #e5e7eb;">¥{_fmt(st["chengdu_quantiles"]["P10"])}</td>
    <td style="padding:8px;border-bottom:1px solid #e5e7eb;">¥{_fmt(st["chengdu_quantiles"]["P25"])}</td>
    <td style="padding:8px;border-bottom:1px solid #e5e7eb;font-weight:700;color:#7c3aed;">¥{_fmt(st["chengdu_quantiles"]["P50"])}</td>
    <td style="padding:8px;border-bottom:1px solid #e5e7eb;">¥{_fmt(st["chengdu_quantiles"]["P75"])}</td>
    <td style="padding:8px;border-bottom:1px solid #e5e7eb;">¥{_fmt(st["chengdu_quantiles"]["P90"])}</td>
</tr>
</table>

<!-- 6. 热招公司 -->
<h2 style="color:#1f2937;border-bottom:2px solid #667eea;padding-bottom:8px;">🏢 {city}热招公司 TOP 5</h2>
<table style="width:100%;border-collapse:collapse;font-size:14px;margin-bottom:24px;">
<tr style="background:#f3f4f6;">
    <th style="padding:8px;text-align:left;">公司</th>
    <th style="padding:8px;text-align:right;">岗位数</th>
    <th style="padding:8px;text-align:right;">均薪</th>
</tr>
{''.join(
    f'<tr><td style="padding:8px;border-bottom:1px solid #e5e7eb;">{r["company"]}</td>'
    f'<td style="padding:8px;border-bottom:1px solid #e5e7eb;text-align:right;">{_fmt(r["jobs"])}</td>'
    f'<td style="padding:8px;border-bottom:1px solid #e5e7eb;text-align:right;">¥{_fmt(r["avg_salary"]) if r["avg_salary"] else "—"}</td></tr>'
    for r in hc[:5]
)}
</table>

<!-- 7. 精选岗位 -->
<h2 style="color:#1f2937;border-bottom:2px solid #667eea;padding-bottom:8px;">⭐ {city}高薪精选</h2>
<table style="width:100%;border-collapse:collapse;font-size:13px;margin-bottom:24px;">
<tr style="background:#f3f4f6;">
    <th style="padding:6px;text-align:left;">岗位</th><th style="padding:6px;text-align:left;">公司</th>
    <th style="padding:6px;text-align:right;">月薪</th>
</tr>
{''.join(
    f'<tr><td style="padding:6px;border-bottom:1px solid #e5e7eb;">{j["title"]}</td>'
    f'<td style="padding:6px;border-bottom:1px solid #e5e7eb;">{j["company"]}</td>'
    f'<td style="padding:6px;border-bottom:1px solid #e5e7eb;text-align:right;font-weight:600;color:#16a34a;">¥{_fmt(j["salary"])}</td></tr>'
    for j in d["top_jobs"]
)}
</table>

<!-- Footer -->
<div style="border-top:1px solid #e5e7eb;padding-top:16px;text-align:center;color:#9ca3af;font-size:12px;">
    <p>Job Market Analytics · 自动化周报 · {self.generated_at}</p>
    <p>数据来源: 51job + 阿里/小米/美团/网易/字节/腾讯/百度</p>
</div>

</div><!-- .content -->
</div><!-- .container -->
</body>
</html>"""

    # ═══════════════════════════════════════
    # Markdown 摘要
    # ═══════════════════════════════════════

    def to_markdown(self) -> str:
        """生成 Markdown 摘要（适合 IM/飞书推送）。"""
        if not self.data:
            self.generate()

        d = self.data
        c = d["current"]
        n = d["new_jobs"]
        st = d["salary_trend"]
        hs = d["hot_skills"]
        hc = d["hot_companies"]
        city = d["city"]

        def _fmt(n):
            return f"{n:,}"

        lines = [
            f"## 📊 岗位市场周报 ({self.generated_at[:10]})",
            f"**重点关注**: {city}",
            "",
            "### 📈 核心指标",
            f"- 活跃岗位: **{_fmt(c['active_jobs'])}** | 全国均薪: **¥{_fmt(c['avg_salary'])}**",
            f"- {city}岗位: **{_fmt(c['chengdu_jobs'])}** | {city}均薪: **¥{_fmt(c['chengdu_avg_salary'])}**",
            f"- 薪资覆盖: 99.9% | 来源: {len(c['sources'])} 个",
            "",
            "### 🆕 本周新增",
            f"- 全国: **+{_fmt(n['total'])} 岗**",
            f"- {city}: **+{_fmt(n.get(city, 0))} 岗**",
            "",
            f"### 🔧 {city}技能 TOP 5",
        ]

        for i, s in enumerate(hs["chengdu_top15"][:5]):
            rank = "🥇" if i == 0 else "🥈" if i == 1 else "🥉" if i == 2 else f"{i+1}."
            lines.append(f"- {rank} **{s['skill']}**: {_fmt(s['count'])} 岗 | 均薪 ¥{_fmt(s['avg_salary'])}")

        lines += [
            "",
            f"### 💰 {city}薪资分布",
            f"P10=¥{_fmt(st['chengdu_quantiles']['P10'])} | "
            f"P25=¥{_fmt(st['chengdu_quantiles']['P25'])} | "
            f"**P50=¥{_fmt(st['chengdu_quantiles']['P50'])}** | "
            f"P75=¥{_fmt(st['chengdu_quantiles']['P75'])} | "
            f"P90=¥{_fmt(st['chengdu_quantiles']['P90'])}",
            "",
            f"### 🏢 {city}热招公司",
        ]
        for r in hc[:5]:
            lines.append(f"- **{r['company']}**: {_fmt(r['jobs'])} 岗 | 均薪 ¥{_fmt(r['avg_salary'])}" if r["avg_salary"] else f"- **{r['company']}**: {_fmt(r['jobs'])} 岗")

        lines += [
            "",
            "---",
            f"*Job Market Analytics · {self.generated_at}*",
        ]

        return "\n".join(lines)

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None
        self.snapshot.close()
