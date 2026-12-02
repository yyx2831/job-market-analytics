"""薪资区间矩阵 — 城市×经验的 P25/P50/P75 热力图。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


def render_salary_matrix(jobs: pd.DataFrame) -> None:
    """渲染薪资区间矩阵 Tab。"""
    st.subheader("💰 薪资区间矩阵")
    st.caption("城市 × 经验级别的薪资分位数（P25 / P50 / P75），数据驱动谈薪参考")

    # 过滤有薪资的数据
    df = jobs[jobs["salary_avg"].notna() & (jobs["salary_avg"] > 0)].copy()
    df = df[(df["salary_avg"] >= 3000) & (df["salary_avg"] <= 80000)]

    if df.empty:
        st.warning("暂无有效薪资数据")
        return

    # 经验档位顺序
    exp_order = ["不限", "1-3年", "3-5年", "5-10年", "10年+"]
    df["experience"] = df["experience"].fillna("不限")
    df = df[df["experience"].isin(exp_order)]

    # 城市选择
    city_counts = df["city"].value_counts()
    top_cities = city_counts.head(15).index.tolist()

    col1, col2 = st.columns([1, 3])
    with col1:
        selected_city = st.selectbox(
            "城市",
            options=top_cities,
            index=top_cities.index("成都") if "成都" in top_cities else 0,
        )
    with col2:
        percentile = st.radio(
            "分位数",
            options=["P25", "P50 (中位数)", "P75", "全部"],
            horizontal=True,
        )

    city_df = df[df["city"] == selected_city]

    # ── 计算分位数矩阵 ──
    pivot_data = {}
    for exp in exp_order:
        subset = city_df[city_df["experience"] == exp]["salary_avg"]
        if len(subset) >= 3:
            pivot_data[exp] = {
                "P25": int(subset.quantile(0.25)),
                "P50": int(subset.quantile(0.50)),
                "P75": int(subset.quantile(0.75)),
                "count": len(subset),
            }
        else:
            pivot_data[exp] = {"P25": None, "P50": None, "P75": None, "count": len(subset)}

    # ── KPI 卡片 ──
    st.markdown(f"### {selected_city} 薪资分位概览")
    kpi_cols = st.columns(len(exp_order))
    for i, exp in enumerate(exp_order):
        d = pivot_data[exp]
        with kpi_cols[i]:
            st.metric(
                label=f"{exp}",
                value=f"¥{d['P50']:,}" if d["P50"] else "—",
                help=f"P25: ¥{d['P25']:,} | P75: ¥{d['P75']:,}" if d["P25"] else "样本不足",
            )
            st.caption(f"{d['count']} 条样本")

    st.markdown("---")

    # ── 热力图 ──
    if percentile == "全部":
        # 3 行热力图：P25 / P50 / P75
        fig = make_subplots_heatmap(pivot_data, exp_order, selected_city)
        st.plotly_chart(fig, use_container_width=True)
    else:
        pct_key = "P50" if "P50" in percentile else percentile.replace(" (中位数)", "")
        # 单热力图：城市 TOP15 × 经验
        matrix_data = []
        for city in top_cities:
            row = []
            for exp in exp_order:
                subset = df[(df["city"] == city) & (df["experience"] == exp)]["salary_avg"]
                if len(subset) >= 3:
                    row.append(int(subset.quantile(int(pct_key[1:]) / 100)))
                else:
                    row.append(None)
            matrix_data.append(row)

        matrix_df = pd.DataFrame(matrix_data, index=top_cities, columns=exp_order)

        fig = px.imshow(
            matrix_df,
            labels=dict(x="经验级别", y="城市", color=f"{pct_key} 月薪 (¥)"),
            title=f"{selected_city} 及 TOP15 城市 — {pct_key} 薪资热力图",
            color_continuous_scale="YlOrRd",
            aspect="auto",
            text_auto=",",
        )
        fig.update_layout(height=500)
        st.plotly_chart(fig, use_container_width=True)

    # ── 详细表格 ──
    st.markdown("### 📋 分位数明细表")
    table_data = []
    for exp in exp_order:
        d = pivot_data[exp]
        if d["P25"]:
            table_data.append({
                "经验级别": exp,
                "P25 (下四分位)": f"¥{d['P25']:,}",
                "P50 (中位数)": f"¥{d['P50']:,}",
                "P75 (上四分位)": f"¥{d['P75']:,}",
                "薪资区间": f"¥{d['P25']:,} ~ ¥{d['P75']:,}",
                "样本数": d["count"],
            })
        else:
            table_data.append({
                "经验级别": exp,
                "P25 (下四分位)": "—",
                "P50 (中位数)": "—",
                "P75 (上四分位)": "—",
                "薪资区间": "样本不足",
                "样本数": d["count"],
            })

    st.dataframe(pd.DataFrame(table_data), use_container_width=True, hide_index=True)

    # ── 箱线图 ──
    st.markdown("### 📦 薪资分布箱线图")
    box_df = city_df[city_df["experience"].isin(exp_order)]
    if not box_df.empty:
        fig2 = px.box(
            box_df,
            x="experience",
            y="salary_avg",
            color="experience",
            category_orders={"experience": exp_order},
            labels={"salary_avg": "月薪 (¥)", "experience": "经验级别"},
            title=f"{selected_city} 各经验级别薪资分布",
            points="outliers",
        )
        fig2.update_layout(height=400, showlegend=False)
        st.plotly_chart(fig2, use_container_width=True)

    # ── 跨城市对比 ──
    st.markdown("### 🏙 跨城市中位数对比")
    compare_data = []
    for city in top_cities[:10]:
        for exp in ["1-3年", "3-5年", "5-10年"]:
            subset = df[(df["city"] == city) & (df["experience"] == exp)]["salary_avg"]
            if len(subset) >= 3:
                compare_data.append({
                    "城市": city,
                    "经验": exp,
                    "中位数": int(subset.quantile(0.5)),
                })

    if compare_data:
        compare_df = pd.DataFrame(compare_data)
        fig3 = px.bar(
            compare_df,
            x="城市",
            y="中位数",
            color="经验",
            barmode="group",
            labels={"中位数": "P50 月薪 (¥)"},
            title="TOP10 城市 × 经验级别 — 中位数薪资对比",
            color_discrete_sequence=px.colors.qualitative.Set2,
        )
        fig3.update_layout(height=400)
        st.plotly_chart(fig3, use_container_width=True)


def make_subplots_heatmap(pivot_data: dict, exp_order: list, city: str) -> go.Figure:
    """三行热力图：P25 / P50 / P75 并排。"""
    fig = go.Figure()

    # 只画单城市各经验档位的分位数
    pcts = ["P25", "P50", "P75"]
    values = []
    for pct in pcts:
        row = [pivot_data[exp][pct] or 0 for exp in exp_order]
        values.append(row)

    fig = go.Figure(data=go.Heatmap(
        z=values,
        x=exp_order,
        y=pcts,
        colorscale="YlOrRd",
        text=[[f"¥{v:,}" if v else "—" for v in row] for row in values],
        texttemplate="%{text}",
        hovertemplate="经验: %{x}<br>分位: %{y}<br>薪资: %{text}<extra></extra>",
    ))

    fig.update_layout(
        title=f"{city} — 薪资分位数矩阵 (P25 / P50 / P75)",
        xaxis_title="经验级别",
        yaxis_title="分位数",
        height=300,
    )

    return fig
