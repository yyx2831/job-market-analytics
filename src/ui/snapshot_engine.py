"""时序快照 Tab — 历史趋势分析 + 快照对比。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.analytics.snapshot_engine import SnapshotEngine


def render_snapshot_engine(db_path) -> None:
    """渲染时序快照 Tab。"""
    st.subheader("📸 时序快照")
    st.caption("市场指标历史追踪 · 快照对比 · 趋势分析")

    engine = SnapshotEngine(db_path)

    mode = st.radio(
        "选择功能",
        ["📊 趋势看板", "📸 创建快照", "🔄 快照对比", "📋 快照列表"],
        horizontal=True,
        key="snap_mode",
    )

    if mode == "📊 趋势看板":
        _render_trend_dashboard(engine)
    elif mode == "📸 创建快照":
        _render_create_snapshot(engine)
    elif mode == "🔄 快照对比":
        _render_compare(engine)
    elif mode == "📋 快照列表":
        _render_list(engine)

    engine.close()


# ═══════════════════════════════════════════════════════════════
# 趋势看板
# ═══════════════════════════════════════════════════════════════

def _render_trend_dashboard(engine: SnapshotEngine) -> None:
    """趋势看板。"""
    st.markdown("#### 📊 趋势看板")

    snapshots = engine.list_snapshots(limit=100)
    if len(snapshots) < 2:
        st.warning("⚠️ 快照数量不足（需要至少 2 个），请先创建多个快照再查看趋势。")
        if snapshots:
            st.info(f"当前仅有 {len(snapshots)} 个快照 (#{snapshots[0]['id']} @ {snapshots[0]['snapshot_time'][:19]})")
        return

    # 指标选择
    col1, col2 = st.columns([1, 3])
    with col1:
        metric = st.selectbox(
            "选择指标",
            [
                ("active_jobs", "活跃岗位数"),
                ("avg_salary", "全国均薪"),
                ("chengdu_jobs", "成都岗位数"),
                ("chengdu_avg_salary", "成都均薪"),
                ("salary_coverage_pct", "薪资覆盖率"),
                ("description_coverage_pct", "描述覆盖率"),
                ("total_companies", "公司总数"),
            ],
            format_func=lambda x: x[1],
            key="trend_metric",
        )

    metric_key = metric[0]
    metric_label = metric[1]

    # 获取趋势数据
    trend = engine.get_trend(metric=metric_key, days=365)

    if not trend:
        st.warning("无趋势数据")
        return

    # 趋势图
    df = pd.DataFrame(trend)
    df["snapshot_time"] = pd.to_datetime(df["snapshot_time"])
    df["value"] = df["value"].astype(float)

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df["snapshot_time"],
        y=df["value"],
        mode="lines+markers",
        name=metric_label,
        line=dict(color="#3b82f6", width=2),
        marker=dict(size=8),
        text=[f"#{r['id']} ({r['trigger_type']})" for _, r in df.iterrows()],
        hovertemplate="<b>%{text}</b><br>时间: %{x}<br>" + metric_label + ": %{y:,.0f}<extra></extra>",
    ))

    fig.update_layout(
        title=f"{metric_label} 趋势 ({len(trend)} 个数据点)",
        xaxis_title="时间",
        yaxis_title=metric_label,
        height=400,
        template="plotly_white",
    )
    st.plotly_chart(fig, use_container_width=True)

    # 数据表
    with st.expander("📋 详细数据"):
        display_df = df[["id", "snapshot_time", "value", "trigger_type"]].copy()
        display_df.columns = ["快照ID", "时间", metric_label, "触发方式"]
        display_df["时间"] = display_df["时间"].dt.strftime("%Y-%m-%d %H:%M")
        st.dataframe(display_df, use_container_width=True, hide_index=True)

    # 多指标对比图
    st.markdown("##### 📈 多指标对比")
    metrics_to_show = ["active_jobs", "avg_salary", "chengdu_jobs", "chengdu_avg_salary"]
    labels = {"active_jobs": "活跃岗位", "avg_salary": "全国均薪",
              "chengdu_jobs": "成都岗位", "chengdu_avg_salary": "成都均薪"}

    fig2 = go.Figure()
    for m in metrics_to_show:
        m_trend = engine.get_trend(metric=m, days=365)
        if m_trend:
            m_df = pd.DataFrame(m_trend)
            m_df["snapshot_time"] = pd.to_datetime(m_df["snapshot_time"])
            # 归一化到 0-100
            vals = m_df["value"].astype(float)
            if vals.max() > vals.min():
                normalized = (vals - vals.min()) / (vals.max() - vals.min()) * 100
            else:
                normalized = vals
            fig2.add_trace(go.Scatter(
                x=m_df["snapshot_time"], y=normalized,
                mode="lines+markers", name=labels[m],
            ))

    fig2.update_layout(
        title="多指标归一化趋势 (0-100)",
        xaxis_title="时间", yaxis_title="归一化值",
        height=300, template="plotly_white",
    )
    st.plotly_chart(fig2, use_container_width=True)

    # 技能趋势
    st.markdown("##### 🔧 技能需求趋势")
    all_snaps = engine.list_snapshots(limit=100)
    if all_snaps:
        # 收集所有技能
        all_skills = set()
        for s in all_snaps:
            detail = engine.get_snapshot(s["id"])
            for sk in detail.get("chengdu_top_skills", []):
                all_skills.add(sk["skill"])

        if all_skills:
            selected_skill = st.selectbox(
                "选择技能", sorted(all_skills), key="trend_skill"
            )
            if selected_skill:
                sk_trend = engine.get_skill_trend(selected_skill, days=365)
                if sk_trend:
                    sk_df = pd.DataFrame(sk_trend)
                    sk_df["snapshot_time"] = pd.to_datetime(sk_df["snapshot_time"])

                    fig3 = go.Figure()
                    fig3.add_trace(go.Bar(
                        x=sk_df["snapshot_time"], y=sk_df["chengdu_count"],
                        name="成都需求量", marker_color="#22c55e",
                    ))
                    fig3.add_trace(go.Scatter(
                        x=sk_df["snapshot_time"], y=sk_df["chengdu_avg_salary"],
                        name="成都均薪", mode="lines+markers+text",
                        text=[f"¥{v:,.0f}" for v in sk_df["chengdu_avg_salary"]],
                        textposition="top center",
                        yaxis="y2", line=dict(color="#3b82f6", width=2),
                    ))
                    fig3.update_layout(
                        title=f"{selected_skill} 需求趋势",
                        yaxis=dict(title="需求量 (岗位数)"),
                        yaxis2=dict(title="均薪 (¥)", overlaying="y", side="right"),
                        height=350, template="plotly_white",
                    )
                    st.plotly_chart(fig3, use_container_width=True)


# ═══════════════════════════════════════════════════════════════
# 创建快照
# ═══════════════════════════════════════════════════════════════

def _render_create_snapshot(engine: SnapshotEngine) -> None:
    """创建快照。"""
    st.markdown("#### 📸 创建快照")

    col1, col2 = st.columns(2)
    with col1:
        trigger = st.selectbox(
            "触发方式",
            ["manual", "cron", "pre_collect", "post_collect"],
            key="snap_trigger",
        )
    with col2:
        notes = st.text_input("备注", value="", placeholder="可选...", key="snap_notes")

    if st.button("📸 立即创建快照", type="primary", use_container_width=True, key="snap_create_btn"):
        with st.spinner("正在采集市场指标..."):
            result = engine.create_snapshot(trigger_type=trigger, notes=notes)

        st.success(f"✅ 快照 #{result['snapshot_id']} 创建成功！")

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("活跃岗位", f"{result['active_jobs']:,}")
        col2.metric("全国均薪", f"¥{result['avg_salary']:,.0f}")
        col3.metric("成都岗位", f"{result['chengdu_jobs']:,}")
        col4.metric("成都均薪", f"¥{result['chengdu_avg_salary']:,.0f}")

        col5, col6, col7 = st.columns(3)
        col5.metric("薪资覆盖率", f"{result['salary_coverage']}%")
        col6.metric("描述覆盖率", f"{result['desc_coverage']}%")
        col7.metric("快照时间", result["snapshot_time"][:19])


# ═══════════════════════════════════════════════════════════════
# 快照对比
# ═══════════════════════════════════════════════════════════════

def _render_compare(engine: SnapshotEngine) -> None:
    """快照对比。"""
    st.markdown("#### 🔄 快照对比")

    snapshots = engine.list_snapshots(limit=100)
    if len(snapshots) < 2:
        st.warning("⚠️ 需要至少 2 个快照才能对比")
        return

    options = {f"#{s['id']} | {s['snapshot_time'][:19]} | 岗位={s['active_jobs']}": s for s in snapshots}

    col1, col2 = st.columns(2)
    with col1:
        sel1 = st.selectbox("快照 A (较早)", list(options.keys()), key="cmp_snap1")
    with col2:
        sel2 = st.selectbox("快照 B (较晚)", list(options.keys()), index=1, key="cmp_snap2")

    if st.button("🔄 对比", type="primary", key="cmp_btn"):
        s1 = options[sel1]
        s2 = options[sel2]

        with st.spinner("正在对比..."):
            result = engine.compare_snapshots(s1["id"], s2["id"])

        if "error" in result:
            st.error(result["error"])
            return

        # 时间信息
        st.info(
            f"📅 **对比周期**: {result['snap1']['time'][:19]} → {result['snap2']['time'][:19]} "
            f"({result['time_delta_days']} 天)"
        )

        # 核心指标变化
        st.markdown("##### 📊 核心指标变化")
        metrics = result["metrics"]
        metric_labels = {
            "active_jobs": "活跃岗位", "avg_salary": "全国均薪", "median_salary": "中位数",
            "salary_coverage_pct": "薪资覆盖率", "description_coverage_pct": "描述覆盖率",
            "chengdu_jobs": "成都岗位", "chengdu_avg_salary": "成都均薪",
            "chengdu_median_salary": "成都中位", "total_cities": "城市数", "total_companies": "公司数",
        }

        rows = []
        for key, label in metric_labels.items():
            if key in metrics:
                m = metrics[key]
                arrow = "📈" if m["diff"] > 0 else "📉" if m["diff"] < 0 else "➡️"
                rows.append({
                    "指标": label,
                    "变化": f"{arrow} {m['diff']:+,.0f}",
                    "百分比": f"{m['pct_change']:+.1f}%",
                    "之前": f"{m['before']:,.0f}",
                    "之后": f"{m['after']:,.0f}",
                })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        # 来源变化
        if result["source_changes"]:
            st.markdown("##### 📡 来源分布变化")
            src_rows = []
            for src, change in sorted(result["source_changes"].items(), key=lambda x: x[1]["diff"], reverse=True):
                src_rows.append({
                    "来源": src,
                    "之前": change["before"],
                    "之后": change["after"],
                    "变化": f"{change['diff']:+d}",
                })
            st.dataframe(pd.DataFrame(src_rows), use_container_width=True, hide_index=True)

        # 城市变化
        if result["city_changes"]:
            st.markdown("##### 🌆 城市分布变化 (TOP 10 变化)")
            city_rows = []
            for city, change in sorted(result["city_changes"].items(), key=lambda x: abs(x[1]["diff"]), reverse=True)[:10]:
                city_rows.append({
                    "城市": city,
                    "之前": change["before"],
                    "之后": change["after"],
                    "变化": f"{change['diff']:+d}",
                })
            st.dataframe(pd.DataFrame(city_rows), use_container_width=True, hide_index=True)

        # 技能变化
        if result["skill_changes"]:
            st.markdown("##### 🔧 成都技能需求变化 (TOP 10)")
            sk_rows = []
            for skill, change in sorted(result["skill_changes"].items(), key=lambda x: x[1]["count_diff"], reverse=True)[:10]:
                sk_rows.append({
                    "技能": skill,
                    "需求之前": change["count_before"],
                    "需求之后": change["count_after"],
                    "需求变化": f"{change['count_diff']:+d}",
                    "均薪之前": f"¥{change['salary_before']:,.0f}" if change["salary_before"] else "—",
                    "均薪之后": f"¥{change['salary_after']:,.0f}" if change["salary_after"] else "—",
                    "均薪变化": f"¥{change['salary_diff']:+,.0f}" if change["salary_diff"] else "—",
                })
            st.dataframe(pd.DataFrame(sk_rows), use_container_width=True, hide_index=True)


# ═══════════════════════════════════════════════════════════════
# 快照列表
# ═══════════════════════════════════════════════════════════════

def _render_list(engine: SnapshotEngine) -> None:
    """快照列表。"""
    st.markdown("#### 📋 快照列表")

    snapshots = engine.list_snapshots(limit=100)
    if not snapshots:
        st.warning("尚无快照，请先创建")
        return

    rows = []
    for s in snapshots:
        rows.append({
            "ID": s["id"],
            "时间": s["snapshot_time"][:19],
            "触发": s["trigger_type"],
            "活跃岗位": s["active_jobs"],
            "全国均薪": f"¥{s['avg_salary']:,.0f}",
            "成都岗位": s["chengdu_jobs"],
            "成都均薪": f"¥{s['chengdu_avg_salary']:,.0f}",
            "薪资覆盖": f"{s['salary_coverage_pct']}%",
            "描述覆盖": f"{s['description_coverage_pct']}%",
            "备注": s.get("notes", ""),
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    # 查看详情
    snap_id = st.number_input("输入快照 ID 查看详情", min_value=1, max_value=snapshots[0]["id"], value=snapshots[0]["id"], key="snap_detail_id")
    if st.button("🔍 查看详情", key="snap_detail_btn"):
        detail = engine.get_snapshot(snap_id)
        if "error" in detail:
            st.error(detail["error"])
            return

        st.json({
            "id": detail["id"],
            "时间": detail["snapshot_time"],
            "触发": detail["trigger_type"],
            "来源分布": detail.get("source_distribution"),
            "城市TOP15": detail.get("city_distribution"),
            "薪资分位数": detail.get("salary_quantiles"),
            "经验分布": detail.get("experience_distribution"),
            "学历分布": detail.get("education_distribution"),
            "行业TOP10": detail.get("industry_distribution"),
        })
