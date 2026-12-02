"""求职全流程看板 UI — 漏斗 + 管线 + 建议。"""

import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
from datetime import datetime

from src.analytics.job_pipeline import JobPipeline


def render_job_pipeline(db_path) -> None:
    """渲染求职全流程看板。"""
    st.subheader("🎯 求职全流程看板")
    st.caption("投递漏斗 → 面试进度 → Offer 对比 → 最终决策，一站式追踪")

    pipeline = JobPipeline(str(db_path))
    result = pipeline.get_pipeline()

    if result.total_tracked == 0:
        st.info("📌 还没有追踪任何岗位。去「面试准备工坊」发现好岗位并加入清单吧！")
        return

    # 1. KPI 仪表盘
    st.markdown("---")
    cols = st.columns(6)
    for i, stage in enumerate(result.stages):
        if stage.count > 0 or stage.stage in ("interested", "applied"):
            cols[i].metric(f"{stage.emoji} {stage.label}", stage.count)

    # 2. 建议
    if result.suggestions:
        st.markdown("### 💡 智能建议")
        for rec in result.suggestions:
            st.markdown(f"- {rec}")

    # 3. 漏斗图
    st.markdown("---")
    st.markdown("### 📊 投递漏斗")

    funnel_data = []
    for stage in result.stages:
        if stage.count > 0:
            funnel_data.append({
                "stage": f"{stage.emoji} {stage.label}",
                "count": stage.count,
                "conversion": f"{stage.conversion_rate:.0f}%" if stage.conversion_rate > 0 else "-",
            })

    if funnel_data:
        df_funnel = pd.DataFrame(funnel_data)

        col1, col2 = st.columns([2, 1])
        with col1:
            fig = go.Figure(go.Funnel(
                y=df_funnel["stage"],
                x=df_funnel["count"],
                textinfo="value+percent initial+percent previous",
                marker={"color": ["#3B82F6", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6", "#6B7280"][:len(funnel_data)]},
            ))
            fig.update_layout(height=350)
            st.plotly_chart(fig, use_container_width=True)

        with col2:
            st.dataframe(df_funnel, use_container_width=True, hide_index=True)

    # 4. 各阶段岗位详情
    st.markdown("### 📋 管线岗位")
    for stage in result.stages:
        if not stage.jobs:
            continue

        with st.expander(f"{stage.emoji} {stage.label} ({stage.count})", expanded=stage.stage in ("interviewing", "offered")):
            for job in stage.jobs:
                col1, col2, col3, col4 = st.columns([3, 2, 2, 2])

                with col1:
                    salary_str = f"¥{job['salary_avg']:,.0f}" if job.get("salary_avg") else "N/A"
                    review_tag = f" | ⭐{job['review_rating']:.1f}" if job.get("has_review") else ""
                    st.markdown(f"**{job['title']}** @ {job['company_name']} ({job.get('city', '')})")
                    st.caption(f"薪资 {salary_str} | 来源 {job.get('source', '')}{review_tag}")

                with col2:
                    if job.get("applied_date"):
                        st.caption(f"投递: {job['applied_date'][:10]}")
                    if job.get("offer_salary"):
                        st.caption(f"Offer: ¥{job['offer_salary']:,.0f}")

                with col3:
                    # 状态切换
                    new_status = st.selectbox(
                        "状态",
                        ["interested", "applied", "interviewing", "offered", "accepted", "rejected"],
                        index=["interested", "applied", "interviewing", "offered", "accepted", "rejected"].index(stage.stage),
                        key=f"status_{job['tracking_id']}",
                        label_visibility="collapsed",
                    )
                    if new_status != stage.stage:
                        from src.analytics.application_tracker import update_status
                        update_status(str(db_path), job["tracking_id"], new_status)
                        st.rerun()

                with col4:
                    if st.button("📊 详情", key=f"detail_{job['tracking_id']}"):
                        st.session_state["pipeline_selected_job"] = job["job_id"]

    # 5. 即将到来的面试
    if result.upcoming_interviews:
        st.markdown("### 🎤 即将到来的面试")
        for iv in result.upcoming_interviews:
            urgency = "🔴" if iv["days_until"] <= 1 else ("🟡" if iv["days_until"] <= 3 else "🟢")
            st.markdown(f"{urgency} **{iv['company']}** - {iv['title']} | {iv['interview_date'][:10]} (还有 {iv['days_until']} 天)")

    # 6. 近期 Offer
    if result.recent_offers:
        st.markdown("### 🎉 Offer 列表")
        offer_cols = st.columns([1, 1, 1])
        offer_cols[0].metric("Offer 数", len(result.recent_offers))
        offer_cols[1].metric("平均薪资", f"¥{result.avg_offer_salary:,.0f}")
        offer_cols[2].metric("最高薪资", f"¥{result.highest_offer:,.0f}")

        for offer in result.recent_offers:
            st.markdown(f"- **{offer['title']}** @ {offer['company']} — ¥{offer['offer_salary']:,.0f}/月 ({offer.get('offer_date', 'N/A')[:10] if offer.get('offer_date') else 'N/A'})")

    # 7. 停滞岗位
    if result.stale_jobs:
        st.markdown("### 💤 需要决策的岗位（超过7天未操作）")
        for job in result.stale_jobs:
            st.markdown(f"- **{job['title']}** @ {job['company']} (¥{job['salary']:,.0f}) — 已停留 {job['days_stale']} 天")

    # 8. 近7天活动
    st.markdown("### 📈 近7天活动")
    if result.weekly_activity:
        df_act = pd.DataFrame(result.weekly_activity)
        fig_bar = px.bar(df_act, x="date", y="count", title="每日操作数",
                         labels={"date": "日期", "count": "操作数"},
                         color_discrete_sequence=["#3B82F6"])
        fig_bar.update_layout(height=250, showlegend=False)
        st.plotly_chart(fig_bar, use_container_width=True)
