#!/usr/bin/env python3
"""轻量级自动化 EDA 报告生成器（无需 ydata-profiling）。

生成 HTML 报告到 exports/eda_report.html，包含：
- 数据概览
- 数值字段分布
- 分类字段分布
- 相关性矩阵
- 缺失率
- TOP 城市/公司/岗位
- 薪资描述统计

用法:
  source .venv/bin/activate
  python3 scripts/generate_eda_report.py
"""
from __future__ import annotations

import json
import sqlite3
from collections import Counter
from pathlib import Path

import pandas as pd


def load_jobs() -> pd.DataFrame:
    """从 SQLite 加载活跃岗位。"""
    db = Path(__file__).resolve().parent.parent / "data" / "processed" / "jobs.db"
    conn = sqlite3.connect(str(db))
    df = pd.read_sql("SELECT * FROM jobs WHERE is_active=1", conn)
    conn.close()
    return df


def format_number(n: int) -> str:
    return f"{n:,}"


def escape_html(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def generate_eda_report(output_path: Path | str = "exports/eda_report.html") -> None:
    df = load_jobs()
    rows: list[str] = []

    rows.append("""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Job Market EDA Report</title>
<style>
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; padding: 0; background: #f5f7fa; color: #333; }
.container { max-width: 1200px; margin: 0 auto; padding: 2rem; }
h1, h2, h3 { color: #1a202c; }
.card { background: white; border-radius: 12px; padding: 1.5rem; margin-bottom: 1.5rem; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; }
.metric { background: #edf2f7; border-radius: 8px; padding: 1rem; text-align: center; }
.metric-value { font-size: 1.8rem; font-weight: bold; color: #3182ce; }
.metric-label { font-size: 0.9rem; color: #718096; margin-top: 0.3rem; }
table { width: 100%; border-collapse: collapse; margin-top: 1rem; font-size: 0.95rem; }
th, td { text-align: left; padding: 0.5rem; border-bottom: 1px solid #e2e8f0; }
th { background: #f7fafc; font-weight: 600; }
.bar { background: #3182ce; height: 8px; border-radius: 4px; min-width: 2px; }
.bar-container { background: #e2e8f0; border-radius: 4px; width: 100px; }
</style>
</head>
<body>
<div class="container">
""")

    # Header
    rows.append("<h1>📊 岗位市场数据 EDA 报告</h1>")
    rows.append(f"<p>生成时间: {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</p>")

    # KPI
    active = len(df)
    cities = df["city"].nunique()
    sources = df["source"].nunique()
    companies = df["company_name"].nunique()
    avg_salary = df[df["salary_avg"] > 0]["salary_avg"].mean()

    rows.append("<div class='card'><h2>核心指标</h2><div class='grid'>")
    for label, value in [
        ("活跃岗位", format_number(active)),
        ("城市数", cities),
        ("来源数", sources),
        ("公司数", format_number(companies)),
        ("平均薪资", f"¥{avg_salary/1000:.1f}K"),
    ]:
        rows.append(f"<div class='metric'><div class='metric-value'>{value}</div><div class='metric-label'>{label}</div></div>")
    rows.append("</div></div>")

    # 数值字段描述
    numeric_cols = ["salary_min", "salary_max", "salary_avg", "salary_months", "jd_length"]
    numeric_cols = [c for c in numeric_cols if c in df.columns]
    if numeric_cols:
        desc = df[numeric_cols].describe().round(2).to_html(classes="table")
        rows.append(f"<div class='card'><h2>数值字段描述</h2>{desc}</div>")

    # 分类字段分布
    categorical_cols = ["source", "city", "experience", "education", "industry", "company_size"]
    for col in categorical_cols:
        if col not in df.columns:
            continue
        vc = df[col].fillna("(缺失)").value_counts().head(15)
        if vc.empty:
            continue
        max_v = vc.max()
        table_rows = []
        for idx, (val, cnt) in enumerate(vc.items(), 1):
            pct = cnt / len(df) * 100
            bar_w = int(cnt / max_v * 100)
            table_rows.append(f"<tr><td>{idx}</td><td>{escape_html(str(val))}</td><td>{format_number(cnt)}</td><td>{pct:.1f}%</td><td><div class='bar-container'><div class='bar' style='width:{bar_w}%'></div></div></td></tr>")
        rows.append(f"""
        <div class='card'>
        <h2>{col} TOP 15</h2>
        <table><thead><tr><th>#</th><th>值</th><th>数量</th><th>占比</th><th>分布</th></tr></thead>
        <tbody>{''.join(table_rows)}</tbody></table>
        </div>
        """)

    # 缺失率
    missing = df.isnull().sum() + (df == "").sum()
    missing_pct = (missing / len(df) * 100).round(2)
    miss_df = pd.DataFrame({"缺失数": missing, "缺失率(%)": missing_pct})
    miss_df = miss_df[miss_df["缺失数"] > 0].sort_values("缺失率(%)", ascending=False).head(20)
    if not miss_df.empty:
        rows.append(f"<div class='card'><h2>字段缺失率 TOP 20</h2>{miss_df.to_html(classes='table')}</div>")

    # 薪资按城市 TOP 15
    salary_city = df[df["salary_avg"] > 0].groupby("city")["salary_avg"].agg(["mean", "median", "count"]).sort_values("mean", ascending=False).head(15).round(0)
    salary_city.columns = ["平均薪资", "中位数", "岗位数"]
    rows.append(f"<div class='card'><h2>城市平均薪资 TOP 15</h2>{salary_city.to_html(classes='table')}</div>")

    # TOP 公司
    top_companies = df["company_name"].value_counts().head(20)
    if not top_companies.empty:
        comp_table = ""
        for i, (comp, cnt) in enumerate(top_companies.items(), 1):
            comp_table += f"<tr><td>{i}</td><td>{escape_html(comp)}</td><td>{format_number(cnt)}</td></tr>"
        rows.append(f"""
        <div class='card'><h2>公司招聘数 TOP 20</h2>
        <table><thead><tr><th>#</th><th>公司</th><th>岗位数</th></tr></thead><tbody>{comp_table}</tbody></table>
        </div>
        """)

    # TOP 技能
    try:
        skills = Counter()
        for s in df["skills"].dropna():
            if s and s != "[]":
                try:
                    skills.update(json.loads(s))
                except (json.JSONDecodeError, TypeError):
                    pass
        top_skills = skills.most_common(25)
        if top_skills:
            sk_table = ""
            for i, (sk, cnt) in enumerate(top_skills, 1):
                sk_table += f"<tr><td>{i}</td><td>{escape_html(sk)}</td><td>{format_number(cnt)}</td></tr>"
            rows.append(f"""
            <div class='card'><h2>技能 TOP 25</h2>
            <table><thead><tr><th>#</th><th>技能</th><th>出现次数</th></tr></thead><tbody>{sk_table}</tbody></table>
            </div>
            """)
    except Exception:
        pass

    rows.append("</div></body></html>")

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(rows), encoding="utf-8")
    print(f"✅ EDA 报告已生成: {output.absolute()} ({output.stat().st_size // 1024}KB)")


if __name__ == "__main__":
    generate_eda_report()
