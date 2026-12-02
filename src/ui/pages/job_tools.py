"""多页应用 — 求职工具页面。

包含：简历匹配、岗位推荐、智能推荐、竞争力分析
"""

import streamlit as st

from src.ui import (
    render_resume_matcher,
    render_chengdu_recommender,
    render_recommender,
    render_competitiveness,
    render_job_compare,
    render_application_tracker,
    render_salary_advisor,
    render_career_copilot,
    render_interview_prep,
    render_offer_comparator,
    render_city_comparison,
    render_job_pipeline,
)
from src.ui.shared_sidebar import apply_shared_filters


def render(jobs_all) -> None:
    """渲染求职工具页面。"""
    jobs = apply_shared_filters(jobs_all, st.session_state["filters"])

    st.header("🎯 求职工具")

    tabs = st.tabs([
        "🎯 面试准备工坊", "⚖️ 岗位对比", "📋 投递追踪",
        "📄 简历匹配", "🎯 岗位推荐", "💡 智能推荐",
        "🏅 竞争力", "💼 谈薪助手", "🎯 求职助手",
        "📊 Offer对比",
        "🌍 城市对比",
        "🎯 求职看板",
    ])

    with tabs[0]:
        render_interview_prep(st.session_state["DB_PATH"], jobs_all)
    with tabs[1]:
        render_job_compare(st.session_state["DB_PATH"], jobs_all)
    with tabs[2]:
        render_application_tracker(st.session_state["DB_PATH"], jobs_all)
    with tabs[3]:
        render_resume_matcher(st.session_state["DB_PATH"])
    with tabs[4]:
        render_chengdu_recommender(jobs)
    with tabs[5]:
        render_recommender(jobs)
    with tabs[6]:
        render_competitiveness(jobs)
    with tabs[7]:
        render_salary_advisor(jobs)
    with tabs[8]:
        render_career_copilot(jobs)
    with tabs[9]:
        render_offer_comparator(st.session_state["DB_PATH"])
    with tabs[10]:
        render_city_comparison(st.session_state["DB_PATH"])
    with tabs[11]:
        render_job_pipeline(st.session_state["DB_PATH"])
