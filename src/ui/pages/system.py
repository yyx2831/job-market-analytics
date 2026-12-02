"""多页应用 — 系统监控页面。

包含：采集监控、数据质量
"""

import streamlit as st

from src.ui import render_collection_monitor, render_snapshot_engine, render_weekly_report
from src.database import connect


def render(jobs_all) -> None:
    """渲染系统监控页面。"""
    st.header("📡 系统监控")

    db_path = st.session_state.get("DB_PATH")
    if not db_path:
        st.error("数据库路径未初始化")
        return

    tabs = st.tabs(["📡 采集监控", "✅ 数据质量", "📸 时序快照", "📰 智能周报"])

    with tabs[0]:
        render_collection_monitor(db_path)
    with tabs[1]:
        # 简单数据质量面板
        total = len(jobs_all)
        with_salary = jobs_all[jobs_all["salary_avg"].notna()].shape[0]
        with_desc = jobs_all[jobs_all["description"].notna() & (jobs_all["description"].str.len() > 50)].shape[0]

        col1, col2, col3 = st.columns(3)
        col1.metric("总岗位", total)
        col2.metric("有薪资", f"{with_salary/total*100:.1f}%")
        col3.metric("有效描述", f"{with_desc/total*100:.1f}%")

        st.markdown("""
        **数据质量说明：**
        - 薪资覆盖率：已包含模型预测值，目标 100%
        - 描述覆盖率：受历史 51job / job51_mobile 数据限制
        - 去重状态：跨来源去重已标记 is_active=0
        """)
    with tabs[2]:
        render_snapshot_engine(db_path)
    with tabs[3]:
        render_weekly_report(db_path)
