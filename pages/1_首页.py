"""Streamlit 多页应用 — 首页 Dashboard。

作为入口页，展示关键指标、快捷入口和最近新增岗位。
"""

import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

from src.database import connect
from src.ui import load_data, render_overview
from src.ui.shared_sidebar import render_shared_sidebar, apply_shared_filters

st.set_page_config(
    page_title="Job Market Analytics - 首页",
    page_icon="📊",
    layout="wide",
)

DB_PATH = ROOT / "data" / "processed" / "jobs.db"


def main():
    st.title("📊 城市岗位大数据分析平台")
    st.caption("多页重构版 · 25 个功能 → 6 个分类页面")

    # 加载数据（load_data 内部已缓存，含 classify_dataframe）
    conn = connect(DB_PATH)
    jobs_all = load_data(conn)
    conn.close()

    if jobs_all.empty:
        st.error("数据库为空，请先运行采集脚本。")
        return

    # 确保有 category 列
    if "category" not in jobs_all.columns:
        from src.nlp import classify_dataframe
        jobs_all = classify_dataframe(jobs_all)

    # 共享侧边栏
    filters = render_shared_sidebar(jobs_all)
    st.session_state["filters"] = filters
    st.session_state["DB_PATH"] = DB_PATH

    # 应用筛选
    filtered = apply_shared_filters(jobs_all, filters)

    # 首页 KPI
    total = len(filtered)
    companies = filtered["company_name"].nunique() if "company_name" in filtered.columns else 0
    avg_salary = filtered["salary_avg"].mean() if "salary_avg" in filtered.columns else 0
    median_salary = filtered["salary_avg"].median() if "salary_avg" in filtered.columns else 0

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("岗位数", f"{total:,}")
    col2.metric("公司数", f"{companies:,}")
    col3.metric("平均薪资", f"¥{avg_salary:,.0f}")
    col4.metric("薪资中位", f"¥{median_salary:,.0f}")

    # 快捷入口
    st.markdown("---")
    st.subheader("🚀 快速入口")

    # 面试准备高亮
    st.markdown("""
    <div style='background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); 
                color: #ffffff; padding: 20px; border-radius: 12px; margin-bottom: 16px;
                text-shadow: 0 1px 2px rgba(0,0,0,0.3);'>
        <h3 style='margin:0; color:#ffffff; text-shadow: 0 1px 3px rgba(0,0,0,0.4);'>🎯 面试准备工坊</h3>
        <p style='margin:6px 0 0 0; opacity:0.95; color:#f0f0f5;'>
            选岗位 → JD深度解读 → 面试题预测 → 话术罐头 → 匹配度报告<br>
            内置你的画像：5-6年前端 / Java+Python+深度学习 / 目标>13K
        </p>
    </div>
    """, unsafe_allow_html=True)
    st.page_link("pages/4_求职工具.py", label="🎯 开始面试准备 →", icon="🎯")

    cols = st.columns(4)
    with cols[0]:
        st.page_link("pages/2_市场分析.py", label="📊 市场分析", icon="📊",
                     help="城市对比、薪资分析、趋势、成都深度")
    with cols[1]:
        st.page_link("pages/3_技能洞察.py", label="🔥 技能洞察", icon="🔥",
                     help="技能排行、技能网络、学习路线、技能ROI")
    with cols[2]:
        st.page_link("pages/5_智能问答.py", label="🤖 智能问答", icon="🤖",
                     help="RAG 问答、Agent 对话、LLM 分析")
    with cols[3]:
        st.page_link("pages/6_数据工具.py", label="🛠 数据工具", icon="🛠",
                     help="岗位明细、薪资预测、公司画像、报告")

    # 成都前端市场速览
    st.markdown("---")
    st.subheader("🐼 成都前端市场速览")
    try:
        from src.analytics.job_discovery import JobDiscovery
        disc = JobDiscovery(DB_PATH)
        ov = disc.market_overview("成都")
        col1, col2, col3, col4, col5 = st.columns(5)
        col1.metric("前端岗位", f"{ov['total']}")
        col2.metric("薪资中位", f"¥{ov['p50']:,.0f}")
        col3.metric("P90 薪资", f"¥{ov['p90']:,.0f}")
        real_pct = ov['real_salary_count'] / ov['total'] if ov['total'] else 0
        jd_pct = ov['has_jd'] / ov['total'] if ov['total'] else 0
        col4.metric("真实薪资占比", f"{real_pct:.0%}")
        col5.metric("有JD占比", f"{jd_pct:.0%}")
    except Exception as e:
        st.caption(f"市场速览加载中...")

    # 概览
    st.markdown("---")
    render_overview(filtered, filters["selected_cities"])


if __name__ == "__main__":
    main()
