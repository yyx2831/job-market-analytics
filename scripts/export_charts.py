#!/usr/bin/env python3
"""批量导出核心图表为 PNG（用于报告、README、展示）。

用法:
  source .venv/bin/activate
  python3 scripts/export_charts.py
"""
from __future__ import annotations

import json
import sqlite3
from collections import Counter
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

DB_PATH = Path("data/processed/jobs.db")
OUTPUT_DIR = Path("exports")


def load_jobs() -> pd.DataFrame:
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql("SELECT * FROM jobs WHERE is_active=1", conn)
    conn.close()
    return df


def save(fig, name: str) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / name
    fig.write_image(str(path), width=1200, height=600, scale=2)
    print(f"  ✅ {path}")


def chart_source_distribution(df: pd.DataFrame) -> go.Figure:
    vc = df["source"].value_counts().head(10)
    fig = px.pie(
        values=vc.values, names=vc.index,
        title="岗位来源分布 TOP10",
        color_discrete_sequence=px.colors.qualitative.Set3,
    )
    fig.update_layout(legend=dict(orientation="h", y=-0.1))
    return fig


def chart_city_top15(df: pd.DataFrame) -> go.Figure:
    vc = df["city"].value_counts().head(15)
    fig = px.bar(
        x=vc.index, y=vc.values,
        title="城市岗位数 TOP15",
        labels={"x": "城市", "y": "岗位数"},
        color=vc.values, color_continuous_scale="blues",
    )
    fig.update_layout(showlegend=False)
    return fig


def chart_city_salary_top15(df: pd.DataFrame) -> go.Figure:
    d = df[df["salary_avg"] > 0].groupby("city").agg(
        mean_salary=("salary_avg", "mean"),
        count=("salary_avg", "size"),
    ).query("count >= 20").sort_values("mean_salary", ascending=False).head(15)
    fig = px.bar(
        x=d.index, y=(d["mean_salary"] / 1000).round(1),
        title="城市平均薪资 TOP15（≥20岗位）",
        labels={"x": "城市", "y": "月薪(K)"},
        color=d["mean_salary"], color_continuous_scale="greens",
    )
    fig.update_layout(showlegend=False)
    return fig


def chart_chengdu_skills(df: pd.DataFrame) -> go.Figure:
    cd = df[df["city"] == "成都"]
    skills = Counter()
    for s in cd["skills"].dropna():
        if s and s != "[]":
            try:
                skills.update(json.loads(s))
            except Exception:
                pass
    top = skills.most_common(25)
    fig = px.bar(
        x=[s[0] for s in top], y=[s[1] for s in top],
        title="成都技能 TOP25",
        labels={"x": "技能", "y": "岗位数"},
        color=[s[1] for s in top], color_continuous_scale="purp",
    )
    fig.update_layout(showlegend=False, xaxis_tickangle=-30)
    return fig


def chart_chengdu_high_salary_skills(df: pd.DataFrame) -> go.Figure:
    cd = df[(df["city"] == "成都") & (df["salary_avg"] > 0)]
    skill_sal: dict[str, list[float]] = {}
    for _, row in cd.iterrows():
        try:
            sks = json.loads(row["skills"]) if row["skills"] and row["skills"] != "[]" else []
        except Exception:
            continue
        for sk in sks:
            skill_sal.setdefault(sk, []).append(row["salary_avg"])
    # 至少10个岗位
    high = [(sk, sum(vals) / len(vals) / 1000) for sk, vals in skill_sal.items() if len(vals) >= 10]
    high = sorted(high, key=lambda x: x[1], reverse=True)[:15]
    fig = px.bar(
        x=[s[0] for s in high], y=[round(s[1], 1) for s in high],
        title="成都高薪技能 TOP15（≥10岗位）",
        labels={"x": "技能", "y": "平均月薪(K)"},
        color=[s[1] for s in high], color_continuous_scale="reds",
    )
    fig.update_layout(showlegend=False, xaxis_tickangle=-30)
    return fig


def chart_experience_salary(df: pd.DataFrame) -> go.Figure:
    d = df[(df["salary_avg"] > 0) & (df["experience"] != "")].groupby("experience").agg(
        mean_salary=("salary_avg", "mean"),
        count=("salary_avg", "size"),
    ).query("count >= 30").sort_values("mean_salary", ascending=True)
    fig = px.bar(
        y=d.index, x=(d["mean_salary"] / 1000).round(1),
        title="经验薪资曲线",
        labels={"y": "经验", "x": "月薪(K)"},
        orientation="h",
        color=d["mean_salary"], color_continuous_scale="teal",
    )
    fig.update_layout(showlegend=False)
    return fig


def chart_education_salary(df: pd.DataFrame) -> go.Figure:
    d = df[(df["salary_avg"] > 0) & (df["education"] != "")].groupby("education").agg(
        mean_salary=("salary_avg", "mean"),
        count=("salary_avg", "size"),
    ).query("count >= 30")
    order = ["高中", "大专", "本科", "硕士", "博士"]
    d = d.reindex([e for e in order if e in d.index])
    fig = px.bar(
        x=d.index, y=(d["mean_salary"] / 1000).round(1),
        title="学历薪资分布",
        labels={"x": "学历", "y": "月薪(K)"},
        color=d["mean_salary"], color_continuous_scale="cividis",
    )
    fig.update_layout(showlegend=False)
    return fig


def chart_chengdu_source_distribution(df: pd.DataFrame) -> go.Figure:
    cd = df[df["city"] == "成都"]
    vc = cd["source"].value_counts().head(10)
    fig = px.pie(
        values=vc.values, names=vc.index,
        title="成都岗位来源分布",
        color_discrete_sequence=px.colors.qualitative.Pastel,
    )
    fig.update_layout(legend=dict(orientation="h", y=-0.1))
    return fig


def main() -> None:
    print("📊 加载数据...")
    df = load_jobs()
    print(f"   活跃岗位: {len(df):,} 条")

    charts = [
        ("source_distribution.png", chart_source_distribution(df)),
        ("city_top15.png", chart_city_top15(df)),
        ("city_salary_top15.png", chart_city_salary_top15(df)),
        ("cd_skills_top25.png", chart_chengdu_skills(df)),
        ("cd_high_salary_skills.png", chart_chengdu_high_salary_skills(df)),
        ("exp_salary.png", chart_experience_salary(df)),
        ("edu_salary.png", chart_education_salary(df)),
        ("cd_source_distribution.png", chart_chengdu_source_distribution(df)),
    ]

    print("\n🖼️ 导出图表...")
    for name, fig in charts:
        save(fig, name)

    print(f"\n✅ 全部完成，输出目录: {OUTPUT_DIR.absolute()}")


if __name__ == "__main__":
    main()
