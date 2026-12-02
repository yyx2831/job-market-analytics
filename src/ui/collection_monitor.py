"""采集监控标签页 — 数据源健康度、采集历史、数据增量趋势。"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


def _load_source_stats(db_path: str | Path) -> pd.DataFrame:
    """加载各数据源统计"""
    conn = sqlite3.connect(str(db_path))
    df = pd.read_sql("""
        SELECT
            source,
            COUNT(*) as total,
            MIN(crawl_time) as first_crawl,
            MAX(crawl_time) as last_crawl,
            COUNT(CASE WHEN salary_avg > 0 THEN 1 END) as has_salary,
            COUNT(CASE WHEN description IS NOT NULL AND length(description) > 20 THEN 1 END) as has_desc,
            COUNT(CASE WHEN is_active = 1 THEN 1 END) as active,
            COUNT(DISTINCT city) as cities
        FROM jobs
        GROUP BY source
        ORDER BY total DESC
    """, conn)
    conn.close()

    df["first_crawl"] = pd.to_datetime(df["first_crawl"], errors="coerce")
    df["last_crawl"] = pd.to_datetime(df["last_crawl"], errors="coerce")
    df["salary_pct"] = (100 * df["has_salary"] / df["total"]).round(1)
    df["desc_pct"] = (100 * df["has_desc"] / df["total"]).round(1)
    df["active_pct"] = (100 * df["active"] / df["total"]).round(1)
    df["days_since_crawl"] = (datetime.now() - df["last_crawl"]).dt.days
    return df


def _load_daily_trend(db_path: str | Path) -> pd.DataFrame:
    """加载每日采集量趋势"""
    conn = sqlite3.connect(str(db_path))
    df = pd.read_sql("""
        SELECT
            DATE(crawl_time) as date,
            source,
            COUNT(*) as count
        FROM jobs
        WHERE crawl_time IS NOT NULL
        GROUP BY DATE(crawl_time), source
        ORDER BY date
    """, conn)
    conn.close()
    df["date"] = pd.to_datetime(df["date"])
    return df


def _load_city_coverage(db_path: str | Path) -> pd.DataFrame:
    """加载各源城市覆盖"""
    conn = sqlite3.connect(str(db_path))
    df = pd.read_sql("""
        SELECT source, city, COUNT(*) as cnt
        FROM jobs
        WHERE city IS NOT NULL AND city != ''
        GROUP BY source, city
        ORDER BY source, cnt DESC
    """, conn)
    conn.close()
    return df


def _status_icon(days: int, active_pct: float) -> str:
    """根据采集时间和活跃率返回状态图标"""
    if days is None or pd.isna(days):
        return "⚪"
    if days <= 1:
        return "🟢"
    elif days <= 7:
        return "🟡"
    elif days <= 30:
        return "🟠"
    else:
        return "🔴"


def render_collection_monitor(db_path):
    """渲染采集监控标签页"""
    st.subheader("📡 采集监控")

    # ── 加载数据 ──
    source_stats = _load_source_stats(db_path)
    daily_trend = _load_daily_trend(db_path)

    # ── KPI 卡片 ──
    total_jobs = source_stats["total"].sum()
    total_sources = len(source_stats)
    avg_salary_pct = source_stats["salary_pct"].mean()
    avg_desc_pct = source_stats["desc_pct"].mean()
    latest_crawl = source_stats["last_crawl"].max()
    days_since_latest = (datetime.now() - latest_crawl).days if pd.notna(latest_crawl) else None

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("总岗位数", f"{total_jobs:,}")
    col2.metric("数据源", f"{total_sources} 个")
    col3.metric("薪资覆盖率", f"{avg_salary_pct:.0f}%")
    col4.metric("描述覆盖率", f"{avg_desc_pct:.0f}%")
    if days_since_latest is not None:
        col5.metric("最近采集", f"{days_since_latest} 天前")
    else:
        col5.metric("最近采集", "未知")

    st.markdown("---")

    # ── 数据源健康度表 ──
    st.markdown("### 🏥 数据源健康度")

    display_cols = ["source", "total", "cities", "salary_pct", "desc_pct",
                    "active_pct", "last_crawl", "days_since_crawl"]
    display_df = source_stats[display_cols].copy()
    display_df["status"] = display_df["days_since_crawl"].apply(
        lambda d: _status_icon(d, 100)
    )
    display_df = display_df.rename(columns={
        "source": "数据源",
        "total": "岗位数",
        "cities": "覆盖城市",
        "salary_pct": "薪资覆盖率%",
        "desc_pct": "描述覆盖率%",
        "active_pct": "活跃率%",
        "last_crawl": "最近采集",
        "days_since_crawl": "距今(天)",
        "status": "状态",
    })

    st.dataframe(
        display_df[["状态", "数据源", "岗位数", "覆盖城市", "薪资覆盖率%",
                     "描述覆盖率%", "活跃率%", "最近采集", "距今(天)"]],
        use_container_width=True,
        hide_index=True,
    )

    # ── 薪资覆盖详情 ──
    st.markdown("### 💰 薪资覆盖率")
    fig_salary = px.bar(
        source_stats.sort_values("salary_pct", ascending=True),
        x="salary_pct", y="source", orientation="h",
        color="salary_pct", color_continuous_scale=["#ff4444", "#ffaa00", "#44aa44"],
        range_color=[0, 100],
        labels={"salary_pct": "薪资覆盖率(%)", "source": "数据源"},
        title="各数据源薪资字段覆盖率",
    )
    fig_salary.update_layout(height=400, showlegend=False)
    st.plotly_chart(fig_salary, use_container_width=True)

    st.info(
        "💡 **大厂数据源薪资覆盖率为 0%**：阿里/小米/美团/网易/字节/腾讯的官网 API 不公开薪资信息。"
        "51job 系列薪资覆盖率 >99%。"
    )

    # ── 每日采集趋势 ──
    st.markdown("### 📈 采集时间线")

    # 按日期 pivot
    daily_pivot = daily_trend.pivot_table(
        index="date", columns="source", values="count", fill_value=0
    ).cumsum()

    fig_timeline = go.Figure()
    for col in daily_pivot.columns:
        fig_timeline.add_trace(go.Scatter(
            x=daily_pivot.index,
            y=daily_pivot[col],
            mode="lines",
            stackgroup="one",
            name=col,
        ))
    fig_timeline.update_layout(
        title="累计岗位数增长趋势",
        xaxis_title="日期",
        yaxis_title="累计岗位数",
        height=400,
    )
    st.plotly_chart(fig_timeline, use_container_width=True)

    # ── 每日新增（非累计） ──
    daily_total = daily_trend.groupby("date")["count"].sum().reset_index()
    daily_total.columns = ["日期", "新增岗位数"]

    fig_daily = px.bar(
        daily_total, x="日期", y="新增岗位数",
        title="每日采集量",
        color="新增岗位数",
        color_continuous_scale="Blues",
    )
    fig_daily.update_layout(height=300, showlegend=False)
    st.plotly_chart(fig_daily, use_container_width=True)

    # ── 数据质量雷达 ──
    st.markdown("### 🎯 数据质量评分")

    quality_metrics = pd.DataFrame([
        {"维度": "薪资覆盖率", "得分": avg_salary_pct},
        {"维度": "描述覆盖率", "得分": avg_desc_pct},
        {"维度": "活跃率", "得分": source_stats["active_pct"].mean()},
        {"维度": "城市去重率", "得分": round(100 * (1 - source_stats["cities"].sum() / source_stats["total"].sum() * 0.1), 1)},
        {"维度": "来源多样性", "得分": round(100 * min(total_sources / 10, 1), 1)},
    ])

    fig_radar = go.Figure(data=go.Scatterpolar(
        r=quality_metrics["得分"].tolist() + [quality_metrics["得分"].iloc[0]],
        theta=quality_metrics["维度"].tolist() + [quality_metrics["维度"].iloc[0]],
        fill="toself",
        fillcolor="rgba(0, 128, 255, 0.2)",
        line_color="rgb(0, 128, 255)",
    ))
    fig_radar.update_layout(
        polar=dict(radialaxis=dict(range=[0, 100], visible=True)),
        title="数据质量综合评分",
        height=400,
    )
    st.plotly_chart(fig_radar, use_container_width=True)

    # ── 建议与告警 ──
    st.markdown("### ⚠️ 告警与建议")

    alerts = []
    for _, row in source_stats.iterrows():
        src = row["source"]
        days = row["days_since_crawl"]
        sal_pct = row["salary_pct"]

        if pd.isna(days) or days > 7:
            alerts.append(f"🔴 **{src}** 已 {int(days) if pd.notna(days) else '?'} 天未采集，建议尽快执行采集")
        if sal_pct < 10 and src not in ("manual",):
            alerts.append(f"🟡 **{src}** 薪资覆盖率仅 {sal_pct:.0f}%，考虑从其他源补充薪资信息")
        if row["active_pct"] < 90:
            alerts.append(f"🟠 **{src}** 活跃率 {row['active_pct']:.0f}%，{row['total'] - row['active']:.0f} 条已下架")

    if not alerts:
        st.success("✅ 所有数据源状态正常")
    else:
        for alert in alerts:
            st.warning(alert)

    # ── 快速操作 ──
    st.markdown("### 🔧 快速操作")
    st.code(
        "# 手动采集 51job\n"
        "python scripts/run_spider.py --source job51_mobile --all-keywords --limit-per-kw 30\n\n"
        "# 查看数据质量报告\n"
        "python scripts/generate_report.py > reports/report_$(date +%Y%m%d).md\n\n"
        "# 数据清洗\n"
        "python scripts/clean_salary_data.py --apply\n"
        "python scripts/clean_city_data.py --apply",
        language="bash",
    )
