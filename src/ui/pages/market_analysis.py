"""多页应用 — 市场分析页面。

包含：城市对比、薪资分析、趋势追踪、成都深度
"""

import streamlit as st

from src.ui import render_city_compare, render_salary_analysis, render_trends, render_chengdu_special
from src.ui.shared_sidebar import apply_shared_filters


def render(jobs_all: st.session_state) -> None:
    """渲染市场分析页面。"""
    jobs = apply_shared_filters(jobs_all, st.session_state["filters"])

    st.header("📊 市场分析")

    tabs = st.tabs(["🌍 城市对比", "💰 薪资分析", "📈 趋势追踪", "🐼 成都深度"])

    with tabs[0]:
        render_city_compare(jobs_all)
    with tabs[1]:
        render_salary_analysis(jobs)
    with tabs[2]:
        render_trends(jobs)
    with tabs[3]:
        render_chengdu_special(jobs)
