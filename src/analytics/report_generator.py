"""智能报告生成器 — 整合全部分析模块，一键生成周报/月报。

能力:
  1. 全量数据摘要（KPI卡片 / 城市对比 / 薪资分析 / 来源分布）
  2. JD 文本洞察（软技能 / 工作内容 / 高薪技能）
  3. 公司画像（TOP 招聘公司 / 行业薪资对比）
  4. 职业路径推荐（成都热门方向）
  5. 数据质量报告
  6. 输出 Markdown + HTML（适配邮件/飞书/企微）

用法:
  from src.analytics.report_generator import ReportGenerator
  rg = ReportGenerator(db_path)
  report = rg.generate(focus_city="成都", output_format="markdown")
  rg.save_report(report, "weekly_report_2026-07-03.md")
"""

from __future__ import annotations

import sys
from pathlib import Path

# 确保 src 可导入
_src_root = Path(__file__).resolve().parents[2]
if str(_src_root) not in sys.path:
    sys.path.insert(0, str(_src_root))

import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any, Optional

import numpy as np

from src.analytics.jd_analyzer import JDAnalyzer
from src.analytics.company_profiler import CompanyProfiler


class ReportGenerator:
    """智能报告生成器。"""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self._conn: Optional[sqlite3.Connection] = None

    def _connect(self) -> sqlite3.Connection:
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        return self._conn

    def _close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    # ── 主入口 ──────────────────────────────────────────────────

    def generate(
        self,
        focus_city: str = "成都",
        output_format: str = "markdown",
        days: int = 7,
    ) -> str:
        """生成完整报告。

        Args:
            focus_city: 重点关注城市
            output_format: "markdown" 或 "html"
            days: 报告时间窗口（默认最近7天）

        Returns:
            格式化报告文本
        """
        now = datetime.now()
        since = now - timedelta(days=days)

        # 1. 全量概览
        overview = self._build_overview(since, now)

        # 2. 城市对比
        city_compare = self._build_city_compare(focus_city)

        # 3. 薪资分析
        salary = self._build_salary_analysis(focus_city)

        # 4. 技能趋势
        skills = self._build_skill_trends(focus_city)

        # 5. JD 文本洞察
        jd_insights = self._build_jd_insights(focus_city)

        # 6. 公司画像
        companies = self._build_company_highlights(focus_city)

        # 7. 数据质量
        quality = self._build_quality_report()

        # 8. 职业路径
        career = self._build_career_recommendations(focus_city)

        report_data = {
            "generated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
            "period": f"{since.strftime('%Y-%m-%d')} ~ {now.strftime('%Y-%m-%d')}",
            "days": days,
            "focus_city": focus_city,
            "overview": overview,
            "city_compare": city_compare,
            "salary": salary,
            "skills": skills,
            "jd_insights": jd_insights,
            "companies": companies,
            "quality": quality,
            "career": career,
        }

        if output_format == "html":
            return self._render_html(report_data)
        return self._render_markdown(report_data)

    # ═══════════════════════════════════════
    # 数据构建
    # ═══════════════════════════════════════

    def _build_overview(self, since: datetime, now: datetime) -> dict:
        """全量概览 KPI。"""
        conn = self._connect()

        total = conn.execute("SELECT COUNT(*) FROM jobs WHERE is_active=1").fetchone()[0]
        cities = conn.execute(
            "SELECT COUNT(DISTINCT city) FROM jobs WHERE is_active=1 AND city IS NOT NULL AND city != ''"
        ).fetchone()[0]
        companies = conn.execute(
            "SELECT COUNT(DISTINCT company_name) FROM jobs WHERE is_active=1 AND company_name IS NOT NULL AND company_name != ''"
        ).fetchone()[0]
        sources = conn.execute(
            "SELECT COUNT(DISTINCT source) FROM jobs WHERE is_active=1"
        ).fetchone()[0]

        # 最近新增
        recent = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE is_active=1 AND crawl_time >= ?",
            (since.strftime("%Y-%m-%d"),),
        ).fetchone()[0]

        # 有薪资
        with_sal = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE is_active=1 AND salary_avg > 0"
        ).fetchone()[0]

        # 有描述
        with_desc = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE is_active=1 AND description IS NOT NULL AND description != ''"
        ).fetchone()[0]

        # 全局薪资
        row = conn.execute("""
            SELECT ROUND(AVG(salary_avg),0), ROUND(MIN(CASE WHEN salary_avg>0 THEN salary_avg END),0),
                   ROUND(MAX(salary_avg),0)
            FROM jobs WHERE is_active=1 AND salary_avg > 0
        """).fetchone()

        conn.close()

        return {
            "total_jobs": total,
            "cities": cities,
            "companies": companies,
            "sources": sources,
            "recent_new": recent,
            "salary_coverage_pct": round(with_sal / total * 100, 1) if total else 0,
            "description_coverage_pct": round(with_desc / total * 100, 1) if total else 0,
            "avg_salary": row[0] if row and row[0] else 0,
            "min_salary": row[1] if row and row[1] else 0,
            "max_salary": row[2] if row and row[2] else 0,
        }

    def _build_city_compare(self, focus: str) -> dict:
        """城市对比（TOP 10 + 焦点城市）。"""
        conn = self._connect()

        rows = conn.execute("""
            SELECT city, COUNT(*) as cnt, ROUND(AVG(salary_avg),0) as avg_sal
            FROM jobs WHERE is_active=1 AND city IS NOT NULL AND city != ''
            AND salary_avg > 0
            GROUP BY city ORDER BY cnt DESC LIMIT 12
        """).fetchall()

        top_cities = [
            {"city": r["city"], "jobs": r["cnt"], "avg_salary": r["avg_sal"]}
            for r in rows if r["cnt"] >= 10
        ]

        # 焦点城市详细信息
        fc = conn.execute(
            "SELECT COUNT(*), ROUND(AVG(salary_avg),0) FROM jobs WHERE is_active=1 AND city=? AND salary_avg>0",
            (focus,),
        ).fetchone()
        fc_total = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE is_active=1 AND city=?", (focus,),
        ).fetchone()[0]

        # 焦点城市来源
        fc_sources = conn.execute(
            "SELECT source, COUNT(*) FROM jobs WHERE is_active=1 AND city=? GROUP BY source ORDER BY COUNT(*) DESC LIMIT 5",
            (focus,),
        ).fetchall()

        # 全国均值
        nat_avg = conn.execute(
            "SELECT ROUND(AVG(salary_avg),0) FROM jobs WHERE is_active=1 AND salary_avg > 0"
        ).fetchone()[0]

        conn.close()

        return {
            "top_cities": top_cities,
            "focus": {
                "city": focus,
                "total_jobs": fc_total,
                "with_salary": fc[0],
                "avg_salary": fc[1],
                "sources": {r["source"]: r[1] for r in fc_sources},
            },
            "national_avg_salary": nat_avg,
        }

    def _build_salary_analysis(self, focus: str) -> dict:
        """薪资分析。"""
        conn = self._connect()

        # 薪资区间分布
        ranges = conn.execute("""
            SELECT CASE
                WHEN salary_avg < 8000 THEN '<8K'
                WHEN salary_avg < 15000 THEN '8-15K'
                WHEN salary_avg < 25000 THEN '15-25K'
                WHEN salary_avg < 35000 THEN '25-35K'
                ELSE '>35K'
            END as rng, COUNT(*) as cnt
            FROM jobs WHERE is_active=1 AND salary_avg > 0
            GROUP BY rng
            ORDER BY MIN(salary_avg)
        """).fetchall()

        # 经验-薪资
        exp_sal = conn.execute("""
            SELECT experience, ROUND(AVG(salary_avg),0) as avg_sal, COUNT(*) as cnt
            FROM jobs WHERE is_active=1 AND salary_avg > 0 AND experience IS NOT NULL AND experience != ''
            GROUP BY experience
            ORDER BY MIN(CAST(SUBSTR(experience,1,INSTR(experience,'年')-1) AS INTEGER))
        """).fetchall()

        # 学历-薪资
        edu_sal = conn.execute("""
            SELECT education, ROUND(AVG(salary_avg),0) as avg_sal, COUNT(*) as cnt
            FROM jobs WHERE is_active=1 AND salary_avg > 0 AND education IS NOT NULL AND education != ''
            GROUP BY education ORDER BY COUNT(*) DESC
        """).fetchall()

        # 焦点城市薪资区间
        fc_ranges = conn.execute(f"""
            SELECT CASE
                WHEN salary_avg < 8000 THEN '<8K'
                WHEN salary_avg < 15000 THEN '8-15K'
                WHEN salary_avg < 25000 THEN '15-25K'
                WHEN salary_avg < 35000 THEN '25-35K'
                ELSE '>35K'
            END as rng, COUNT(*) as cnt
            FROM jobs WHERE is_active=1 AND salary_avg > 0 AND city=?
            GROUP BY rng ORDER BY MIN(salary_avg)
        """, (focus,)).fetchall()

        conn.close()

        return {
            "salary_ranges": {r["rng"]: r["cnt"] for r in ranges},
            "experience_salary": [
                {"exp": r["experience"], "avg": r["avg_sal"], "count": r["cnt"]}
                for r in exp_sal
            ],
            "education_salary": [
                {"edu": r["education"], "avg": r["avg_sal"], "count": r["cnt"]}
                for r in edu_sal
            ],
            "focus_salary_ranges": {r["rng"]: r["cnt"] for r in fc_ranges},
        }

    def _build_skill_trends(self, focus: str) -> dict:
        """技能趋势（全量 + 焦点城市）。"""
        conn = self._connect()

        def _get_skills(sql: str, params: tuple = ()):
            rows = conn.execute(sql, params).fetchall()
            counter: Counter = Counter()
            for r in rows:
                skills = r["skills"] or ""
                if not skills or skills == "[]":
                    continue
                try:
                    items = json.loads(skills)
                except (json.JSONDecodeError, TypeError):
                    items = [s.strip() for s in skills.split(",") if s.strip()]
                for s in items:
                    if s.strip():
                        counter[s.strip()] += 1
            return counter.most_common(20)

        all_skills = _get_skills(
            "SELECT skills FROM jobs WHERE is_active=1 AND skills IS NOT NULL AND skills != '' AND skills != '[]'"
        )
        fc_skills = _get_skills(
            "SELECT skills FROM jobs WHERE is_active=1 AND city=? AND skills IS NOT NULL AND skills != '' AND skills != '[]'",
            (focus,),
        )

        # 与薪资关联的 TOP 技能
        skill_sal_rows = conn.execute("""
            SELECT skills, salary_avg FROM jobs WHERE is_active=1
            AND salary_avg > 0 AND skills IS NOT NULL AND skills != '' AND skills != '[]'
        """).fetchall()

        skill_sal: dict[str, list[float]] = defaultdict(list)
        for r in skill_sal_rows:
            try:
                items = json.loads(r["skills"])
            except (json.JSONDecodeError, TypeError):
                items = [s.strip() for s in r["skills"].split(",") if s.strip()]
            for s in items:
                if s.strip():
                    skill_sal[s.strip()].append(r["salary_avg"])

        top_salary_skills = sorted(
            [(s, round(np.mean(sals), 0)) for s, sals in skill_sal.items() if len(sals) >= 5],
            key=lambda x: x[1], reverse=True,
        )[:15]

        conn.close()

        return {
            "all_top": all_skills,
            "focus_top": fc_skills,
            "top_salary_skills": top_salary_skills,
        }

    def _build_jd_insights(self, focus: str) -> dict:
        """JD 文本洞察（复用 JD 分析引擎）。"""
        try:
            analyzer = JDAnalyzer(str(self.db_path))
            result = analyzer.batch_analyze(city=focus, limit=500)
            return {
                "analyzed": result["total_analyzed"],
                "top_skills": result["skill_frequency"][:15],
                "top_activities": result["top_activities"][:10],
                "top_soft_skills": result["top_soft_skills"][:6],
                "top_salary_skills": result["top_salary_skills"][:10],
            }
        except Exception as e:
            return {"error": str(e), "analyzed": 0}

    def _build_company_highlights(self, focus: str) -> dict:
        """公司亮点（复用公司画像引擎）。"""
        try:
            cp = CompanyProfiler(str(self.db_path))

            # TOP 公司
            top = cp.rank_companies(city=focus, limit=10)

            # 行业洞察
            industry = cp.industry_insight(focus)

            return {
                "top_companies": top[:8],
                "industries": industry.get("industries", [])[:8],
            }
        except Exception as e:
            return {"error": str(e)}

    def _build_quality_report(self) -> dict:
        """数据质量报告。"""
        conn = self._connect()

        total = conn.execute("SELECT COUNT(*) FROM jobs WHERE is_active=1").fetchone()[0]

        # 空值统计
        nulls = {}
        for col in ["salary_text", "experience", "education", "industry", "company_size", "skills"]:
            cnt = conn.execute(f"SELECT COUNT(*) FROM jobs WHERE is_active=1 AND ({col} IS NULL OR {col} = '')").fetchone()[0]
            nulls[col] = {"count": cnt, "pct": round(cnt / total * 100, 1)}

        # 重复数据
        dupes = conn.execute("""
            SELECT COUNT(*) FROM (
                SELECT dedupe_key, COUNT(*) as cnt
                FROM jobs WHERE is_active=1 GROUP BY dedupe_key HAVING cnt > 1
            )
        """).fetchone()[0]

        # 城市数据质量
        dirty_cities = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE is_active=1 AND (city IS NULL OR city = '')"
        ).fetchone()[0]

        # 薪资异常
        anomalies = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE is_active=1 AND salary_avg > 0 AND salary_avg < 1000"
        ).fetchone()[0]

        # 数据新鲜度
        freshness = conn.execute(
            "SELECT MIN(crawl_time), MAX(crawl_time) FROM jobs WHERE is_active=1"
        ).fetchone()

        # 来源分布
        sources = conn.execute(
            "SELECT source, COUNT(*) as cnt FROM jobs WHERE is_active=1 GROUP BY source ORDER BY cnt DESC"
        ).fetchall()

        conn.close()

        # 综合评分
        score = 100.0
        score -= len([n for n in nulls.values() if n["pct"] > 20]) * 5
        score -= dupes * 2
        score -= min(dirty_cities / total * 100, 20)

        return {
            "score": round(max(score, 0), 1),
            "total": total,
            "nulls": nulls,
            "duplicates": dupes,
            "dirty_cities": dirty_cities,
            "salary_anomalies": anomalies,
            "freshness": {
                "oldest": freshness[0] if freshness else "N/A",
                "latest": freshness[1] if freshness else "N/A",
            },
            "sources": {r["source"]: r["cnt"] for r in sources},
        }

    def _build_career_recommendations(self, focus: str) -> dict:
        """职业路径推荐（热门方向）。"""
        try:
            analyzer = JDAnalyzer(str(self.db_path))
            analyzer.batch_analyze(city=focus, limit=500)

            paths = {}
            for direction in ["Python", "数据", "前端"]:
                path = analyzer.career_path(direction, current_skills=[direction])
                paths[direction] = {
                    "total_market": path["total_market_skills"],
                    "coverage_pct": path["coverage_pct"],
                    "recommend": path["skills_to_learn"][:5],
                }

            return paths
        except Exception as e:
            return {"error": str(e)}

    # ═══════════════════════════════════════
    # 渲染
    # ═══════════════════════════════════════

    def _render_markdown(self, d: dict) -> str:
        """渲染 Markdown 报告。"""
        lines = [
            f"# 📊 岗位市场分析周报",
            f"",
            f"> 生成时间: {d['generated_at']} | 时间窗口: {d['period']} | 重点关注: {d['focus_city']}",
            f"",
            "---",
            "",
            "## 📈 一、市场概览",
            "",
        ]

        ov = d["overview"]
        lines += [
            f"| 指标 | 数值 |",
            f"|------|------|",
            f"| 总岗位数 | **{ov['total_jobs']:,}** |",
            f"| 覆盖城市 | {ov['cities']} |",
            f"| 公司数量 | {ov['companies']:,} |",
            f"| 数据来源 | {ov['sources']} 个 |",
            f"| 薪资覆盖 | {ov['salary_coverage_pct']}% |",
            f"| 描述覆盖 | {ov['description_coverage_pct']}% |",
            f"| 最近 {d.get('days', 7)} 日新增 | +{ov['recent_new']} 条 |",
            f"| 全国均薪 | **¥{ov['avg_salary']:,.0f}/月** |",
            f"| 薪资范围 | ¥{ov['min_salary']:,.0f} ~ ¥{ov['max_salary']:,.0f} |",
            f"",
        ]

        # 城市对比
        lines += [
            "## 🌍 二、城市对比",
            "",
            f"全国均薪: **¥{d['city_compare']['national_avg_salary']:,.0f}/月**",
            "",
            "| 城市 | 岗位数 | 均薪 |",
            "|------|--------|------|",
        ]
        for c in d["city_compare"]["top_cities"][:10]:
            marker = " 🔴" if c["city"] == d["focus_city"] else ""
            lines.append(f"| **{c['city']}**{marker} | {c['jobs']:,} | ¥{c['avg_salary']:,} |")
        lines.append("")

        fc = d["city_compare"]["focus"]
        diff = fc["avg_salary"] - d["city_compare"]["national_avg_salary"]
        sign = "+" if diff > 0 else ""
        lines += [
            f"### {fc['city']} 焦点",
            f"- 总岗位: **{fc['total_jobs']:,}** 条 | 有薪资: {fc['with_salary']} 条",
            f"- 均薪: **¥{fc['avg_salary']:,.0f}/月**（全国{diff:+,.0f}）",
            f"- 来源: {', '.join(f'{k}({v})' for k,v in fc['sources'].items())}",
            f"",
        ]

        # 薪资分析
        lines += [
            "## 💰 三、薪资分析",
            "",
            "### 全国薪资分布",
        ]
        for rng, cnt in d["salary"]["salary_ranges"].items():
            bar = "█" * min(int(cnt / 50), 30)
            lines.append(f"- {rng}: {bar} {cnt} 条")
        lines.append("")

        lines += ["### 经验-薪资对照"]
        for e in d["salary"]["experience_salary"][:8]:
            lines.append(f"- {e['exp']}: **¥{e['avg']:,.0f}** ({e['count']} 条)")
        lines.append("")

        # 技能趋势
        lines += [
            "## 🔥 四、技能需求 TOP 15",
            "",
            "| 全国 | 频次 | | " + d["focus_city"] + " | 频次 |",
            "|------|------|------|------|------|",
        ]
        for i in range(15):
            na = d["skills"]["all_top"][i] if i < len(d["skills"]["all_top"]) else ("-", 0)
            fc_s = d["skills"]["focus_top"][i] if i < len(d["skills"]["focus_top"]) else ("-", 0)
            lines.append(f"| `{na[0]}` | {na[1]} | | `{fc_s[0]}` | {fc_s[1]} |")
        lines.append("")

        lines += ["### 💵 高薪技能 TOP 10"]
        for s, sal in d["skills"]["top_salary_skills"][:10]:
            lines.append(f"- `{s}`: **¥{sal:,.0f}/月**")
        lines.append("")

        # JD 洞察
        jd = d["jd_insights"]
        if "error" not in jd and jd.get("analyzed", 0) > 0:
            lines += [
                "## 🔍 五、JD 文本洞察",
                f"",
                f"*基于 {jd['analyzed']} 条岗位描述分析*",
                f"",
                "### JD 隐藏技能 TOP 10",
            ]
            for s, cnt in jd["top_skills"][:10]:
                lines.append(f"- `{s}`: {cnt} 次")
            lines.append("")

            lines += ["### 软技能要求"]
            for s, cnt in jd["top_soft_skills"][:6]:
                lines.append(f"- {s}: {cnt} 次")
            lines.append("")

            lines += ["### 工作内容 TOP 5"]
            for a, cnt in jd["top_activities"][:5]:
                lines.append(f"- {a}: {cnt} 次")
            lines.append("")

        # 公司亮点
        comps = d["companies"]
        if "error" not in comps:
            lines += [
                "## 🏢 六、公司亮点",
                "",
                "### TOP 招聘公司",
                "| 公司 | 岗位数 | 均薪 | 行业 |",
                "|------|--------|------|------|",
            ]
            for c in comps.get("top_companies", [])[:8]:
                sal = f"¥{c['avg_salary']:,.0f}" if c.get('avg_salary') else "N/A"
                lines.append(f"| {c['company']} | {c['total_jobs']} | {sal} | {c.get('main_industry', '')} |")
            lines.append("")

        # 数据质量
        q = d["quality"]
        lines += [
            "## 📋 七、数据质量",
            f"",
            f"**综合评分: {q['score']}/100**",
            f"",
        ]
        for col, info in q["nulls"].items():
            icon = "🟢" if info["pct"] < 10 else ("🟡" if info["pct"] < 30 else "🔴")
            lines.append(f"- {icon} {col}: 缺失 {info['count']} 条 ({info['pct']}%)")

        lines += [
            f"",
            f"- 重复数据: {q['duplicates']} 组",
            f"- 城市脏数据: {q['dirty_cities']} 条",
            f"- 薪资异常: {q['salary_anomalies']} 条",
            f"- 数据范围: {q['freshness']['oldest']} ~ {q['freshness']['latest']}",
            f"",
        ]

        # 职业路径
        if "error" not in d["career"]:
            lines += [
                "## 🛤️ 八、职业路径推荐",
                f"",
            ]
            for direction, info in d["career"].items():
                lines += [f"### {direction} 方向"]
                recs = info.get("recommend", [])[:3]
                if recs:
                    lines.append("推荐学习:")
                    for r in recs:
                        lines.append(f"- `{r['skill']}` (优先级: {r['priority']})")
                else:
                    lines.append("暂无数据")
                lines.append("")

        # 页脚
        lines += [
            "---",
            "",
            f"*报告由 Job Market Analytics 自动生成 · {d['generated_at']}*",
        ]

        return "\n".join(lines)

    def _render_html(self, d: dict) -> str:
        """渲染 HTML 报告（基础版本）。"""
        md = self._render_markdown(d)

        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>岗位市场分析报告 · {d['generated_at'][:10]}</title>
<style>
  body {{ font-family: -apple-system, 'Segoe UI', Roboto, sans-serif; max-width: 900px; margin: 2rem auto; padding: 0 1rem; line-height: 1.6; color: #1a1a1a; }}
  h1 {{ color: #2563eb; border-bottom: 3px solid #2563eb; padding-bottom: .5rem; }}
  h2 {{ color: #374151; border-bottom: 2px solid #e5e7eb; padding-bottom: .3rem; margin-top: 2rem; }}
  h3 {{ color: #6b7280; }}
  table {{ border-collapse: collapse; width: 100%; margin: 1rem 0; }}
  th, td {{ border: 1px solid #d1d5db; padding: .5rem .75rem; text-align: left; }}
  th {{ background: #f3f4f6; }}
  tr:nth-child(even) {{ background: #f9fafb; }}
  blockquote {{ border-left: 4px solid #2563eb; margin: 1rem 0; padding: .5rem 1rem; background: #eff6ff; }}
  code {{ background: #f3f4f6; padding: .15rem .3rem; border-radius: 3px; font-size: .9em; }}
  .footer {{ color: #9ca3af; font-size: .85em; margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #e5e7eb; }}
</style>
</head>
<body>
<pre style="white-space: pre-wrap; font-family: inherit;">
{md}
</pre>
<div class="footer">
  <p>报告由 Job Market Analytics 自动生成 · {d['generated_at']}</p>
</div>
</body>
</html>"""
        return html

    # ── 保存 ────────────────────────────────────────────────────

    def save_report(self, content: str, filename: str) -> Path:
        """保存报告到文件。"""
        reports_dir = self.db_path.parent.parent / "reports"
        reports_dir.mkdir(exist_ok=True)

        path = reports_dir / filename
        path.write_text(content, encoding="utf-8")
        return path


if __name__ == "__main__":
    import sys
    ROOT = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(ROOT))
    db = ROOT / "data" / "processed" / "jobs.db"

    rg = ReportGenerator(db)
    print("生成 Markdown 报告...")
    md = rg.generate(focus_city="成都", output_format="markdown", days=30)
    path = rg.save_report(md, f"weekly_report_{datetime.now().strftime('%Y%m%d')}.md")
    print(f"✅ 已保存: {path}")
    print(f"   大小: {len(md):,} 字符")
