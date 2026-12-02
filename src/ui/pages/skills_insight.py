"""多页应用 — 技能洞察页面。

包含：技能排行、技能网络、学习路线
"""

from pathlib import Path

import streamlit as st

from src.ui import render_skill_guide, render_skill_network, render_salary_trend, render_skill_roi, render_market_intelligence
from src.ui.shared_sidebar import apply_shared_filters

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "processed" / "jobs.db"


def render(jobs_all) -> None:
    """渲染技能洞察页面。"""
    jobs = apply_shared_filters(jobs_all, st.session_state["filters"])

    st.header("🔥 技能洞察")

    tabs = st.tabs(["📚 学习路线", "🔗 技能网络", "📈 薪资追踪", "💎 技能ROI", "🧠 市场智能"])

    with tabs[0]:
        render_skill_guide()
    with tabs[1]:
        render_skill_network(jobs)
    with tabs[2]:
        render_salary_trend(DB_PATH)
    with tabs[3]:
        render_skill_roi(jobs)
    with tabs[4]:
        render_market_intelligence(jobs)
