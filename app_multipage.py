"""Job Market Analytics — 多页应用入口。

运行方式：
  streamlit run app.py --server.port 8501

页面导航在左侧 sidebar 自动生成。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import streamlit as st

st.set_page_config(
    page_title="Job Market Analytics",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("📊 城市岗位大数据分析平台")
st.caption("12,224 条活跃岗位 · 11 来源 · 成都 1,835 条 · 25 个功能")

st.markdown("""
### 🚀 快速入口

选择左侧导航栏的页面，或点击下方入口：

| 页面 | 功能 |
|------|------|
| 📊 市场分析 | 城市对比、薪资分析、趋势、成都深度 |
| 🔥 技能洞察 | 学习路线、技能网络、技能ROI、市场智能 |
| 🎯 求职工具 | 岗位对比、投递追踪、简历匹配、谈薪助手、面试模拟 |
| 🤖 智能问答 | RAG 问答、Agent 对话、LLM 分析、面试模拟 |
| 🛠 数据工具 | 岗位明细、薪资预测、雇主画像、报告生成 |
| 📡 系统监控 | 采集监控、数据质量、时序快照、智能周报 |
""")

# 快捷入口
cols = st.columns(3)
with cols[0]:
    st.page_link("pages/1_首页.py", label="🏠 首页 Dashboard", icon="🏠")
    st.page_link("pages/3_技能洞察.py", label="🔥 技能洞察", icon="🔥")
    st.page_link("pages/5_智能问答.py", label="🤖 智能问答", icon="🤖")
with cols[1]:
    st.page_link("pages/2_市场分析.py", label="📊 市场分析", icon="📊")
    st.page_link("pages/4_求职工具.py", label="🎯 求职工具", icon="🎯")
    st.page_link("pages/6_数据工具.py", label="🛠 数据工具", icon="🛠")
with cols[2]:
    st.page_link("pages/7_系统监控.py", label="📡 系统监控", icon="📡")

st.markdown("---")
st.markdown("### 📌 数据概览")

import sqlite3
conn = sqlite3.connect(str(ROOT / "data" / "processed" / "jobs.db"))
c = conn.cursor()

total = c.execute("SELECT COUNT(*) FROM jobs WHERE is_active=1").fetchone()[0]
chengdu = c.execute("SELECT COUNT(*) FROM jobs WHERE is_active=1 AND city='成都'").fetchone()[0]
avg_salary = c.execute("SELECT AVG(salary_avg) FROM jobs WHERE is_active=1 AND salary_avg > 0").fetchone()[0]
cd_avg = c.execute("SELECT AVG(salary_avg) FROM jobs WHERE is_active=1 AND city='成都' AND salary_avg > 0").fetchone()[0]
companies = c.execute("SELECT COUNT(DISTINCT company_name) FROM jobs WHERE is_active=1").fetchone()[0]
sources = c.execute("SELECT COUNT(DISTINCT source) FROM jobs WHERE is_active=1").fetchone()[0]

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("活跃岗位", f"{total:,}")
col2.metric("成都岗位", f"{chengdu:,}")
col3.metric("公司数", f"{companies:,}")
col4.metric("全国均薪", f"¥{avg_salary:,.0f}")
col5.metric("成都均薪", f"¥{cd_avg:,.0f}")

st.caption(f"数据来源：{sources} 个渠道 · 薪资覆盖率 100% · 技能覆盖率 90.5%")

conn.close()
