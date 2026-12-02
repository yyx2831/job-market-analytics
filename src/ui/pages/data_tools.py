"""多页应用 — 数据工具页面。

包含：岗位明细、薪资预测、雇主画像、公司画像、JD 深度分析、报告生成、数据质量
"""

import streamlit as st

from src.ui import (
    render_job_table,
    render_salary_predictor,
    render_employers,
    render_company_profiler,
    render_jd_analyzer,
    render_report_generator,
    render_chengdu_vs_national,
)
from src.ui.shared_sidebar import apply_shared_filters


def render(jobs_all) -> None:
    """渲染数据工具页面。"""
    jobs = apply_shared_filters(jobs_all, st.session_state["filters"])

    st.header("🛠 数据工具")

    tabs = st.tabs([
        "📋 岗位明细", "🔮 薪资预测", "🏢 雇主画像",
        "🏛 公司画像", "🕵️ JD 深度分析", "📊 成都 vs 全国", "📝 报告生成"
    ])

    with tabs[0]:
        render_job_table(jobs)
    with tabs[1]:
        render_salary_predictor(jobs)
    with tabs[2]:
        render_employers(jobs)
    with tabs[3]:
        render_company_profiler(jobs)
    with tabs[4]:
        render_jd_analyzer(jobs)
    with tabs[5]:
        render_chengdu_vs_national(jobs_all)
    with tabs[6]:
        render_report_generator(jobs)
