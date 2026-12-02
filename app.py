"""Job Market Analytics — Streamlit 仪表盘。

16 个标签页 + 5 个子标签（概览 / 观点 / 趋势 / 薪资中心 / 城市对比 / 明细 / 成都深度 / 技能网络 / 雇主 / 推荐中心 / AI分析 / 薪资预测 / RAG问答 / Agent / 采集监控 / 工具箱 / 谈薪助手 / 求职助手 / 时序快照 / 智能周报 / 市场智能 / 技能ROI / 面试模拟 / 岗位对比 / 投递追踪）。

用法:
  streamlit run app.py
"""

import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import streamlit as st
from src.database import connect
from src.ui import (
    load_data, apply_filters, render_sidebar,
    render_overview, render_insights, render_trends,
    render_salary_analysis, render_city_compare,
    render_job_table, render_skill_guide,
    render_skill_network, render_salary_trend,
    render_employers, render_recommender,
    render_competitiveness, render_llm_prompts,
    render_llm_analysis, render_salary_predictor,
    render_chengdu_vs_national,
    render_chengdu_recommender,
    render_chengdu_special,
    render_rag_chat,
    render_agent_chat,
    render_collection_monitor,
    render_resume_matcher,
    render_salary_matrix,
    render_job_pusher,
    render_jd_analyzer,
    render_company_profiler,
    render_report_generator,
    render_salary_advisor,
    render_career_copilot,
    render_snapshot_engine,
    render_weekly_report,
    render_market_intelligence,
    render_skill_roi,
    render_interview_simulator,
    render_application_tracker,
    render_job_compare,
)

st.set_page_config(
    page_title="Job Market Analytics",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

DB_PATH = ROOT / "data" / "processed" / "jobs.db"


def main():
    # 多页重构提示
    st.info(
        "ℹ️ 已启用多页应用版本：请运行 `streamlit run pages/1_首页.py`，"
        "或点击 [此处](/?p=1_首页) 体验新导航。"
    )
    link_col1, link_col2 = st.columns(2)
    with link_col1:
        st.page_link("pages/1_首页.py", label="🏠 进入新首页", icon="🏠")
    with link_col2:
        if st.button("🔄 隐藏提示", key="hide_multipage_banner"):
            st.rerun()

    st.title("📊 城市岗位大数据分析平台")
    # 动态获取统计
    import sqlite3 as _sqlite
    _conn = _sqlite.connect(str(DB_PATH))
    _c = _conn.cursor()
    _c.execute("SELECT COUNT(*) FROM jobs WHERE is_active=1")
    _active = _c.fetchone()[0]
    _c.execute("SELECT COUNT(*) FROM jobs")
    _total = _c.fetchone()[0]
    _c.execute("SELECT COUNT(DISTINCT city) FROM jobs WHERE is_active=1")
    _cities = _c.fetchone()[0]
    _conn.close()
    st.caption(f"数据来源：51job + 阿里/小米/美团/网易/字节/腾讯 · {_active:,} 活跃岗位（{_total:,} 总库 / {_cities} 城）· SQLite + Pandera · RAG + Agent · 薪资预测 R²=0.29")

    conn = connect(DB_PATH)
    jobs_all = load_data(conn)
    conn.close()

    if jobs_all.empty:
        st.error("数据库为空，请先运行采集脚本。")
        return

    # classify_dataframe 已在 load_data 缓存内完成

    filters = render_sidebar(jobs_all)

    # 城市范围过滤
    filtered = jobs_all.copy()
    if filters["selected_cities"]:
        filtered = filtered[filtered["city"].isin(filters["selected_cities"])]

    # 类别过滤
    if filters.get("selected_categories"):
        filtered = filtered[filtered["category"].isin(filters["selected_categories"])]

    # 通用过滤
    filtered = apply_filters(
        filtered,
        keyword=filters["keyword"],
        real_only=filters["real_only"],
        skills_filter=filters["skills_filter"],
    )

    # ── Tab 标签页（注入 CSS + JS 支持横向滚动 & 左右箭头） ──
    _inject_tab_scroll_css()

    tabs = st.tabs([
        "📈 概览",          # 0
        "🧠 观点",            # 1
        "📊 趋势",            # 2
        "💰 薪资中心",        # 3: 薪资分析 + 薪资追踪 + 薪资矩阵
        "🌍 城市对比",        # 4
        "📋 明细",            # 5
        "🐼 成都深度",        # 6: 成都专题 + 成都vs全国 + 成都推荐
        "🔗 技能网络",        # 7: 技能网络 + 学习路线
        "🏢 雇主",            # 8: 雇主画像 + 公司画像
        "🎯 推荐中心",        # 9: 智能推荐 + 岗位推荐 + 竞争力
        "🧠 AI分析",         # 10: LLM增强 + LLM分析
        "🔮 薪资预测",        # 11
        "💬 RAG问答",        # 12
        "🤖 Agent",          # 13
        "📡 采集监控",        # 14
        "🛠️ 工具箱",         # 15: 简历匹配 + JD分析 + 报告生成 + 岗位推送
        "💼 谈薪助手",        # 16
        "🎯 求职助手",        # 17
        "📸 时序快照",        # 18
        "📰 智能周报",        # 19
        "🧠 市场智能",        # 20
        "💎 技能ROI",         # 21
        "🎙 面试模拟",         # 22
        "⚖️ 岗位对比",        # 23
        "📋 投递追踪",        # 24
    ])

    _inject_tab_scroll_js()

    # ── PDF 导出（侧边栏按钮） ──
    st.sidebar.markdown("---")
    city_str = f"{filters['selected_cities'][0]}" if len(filters["selected_cities"]) == 1 else (
        f"{len(filters['selected_cities'])} 城" if filters["selected_cities"] else "全部"
    )
    if st.sidebar.button("📄 导出 PDF 报告", use_container_width=True, help="生成当前筛选条件下的分析报告"):
        from src.ui.pdf_report import generate_report
        with st.spinner("正在生成报告..."):
            report_buf = generate_report(filtered, city_str)
        st.sidebar.download_button(
            "⬇️ 下载报告", data=report_buf, file_name=f"job_report_{city_str}_{datetime.now().strftime('%Y%m%d')}.pdf",
            mime="application/pdf", use_container_width=True,
        )
    with tabs[0]:
        render_overview(filtered, filters["selected_cities"])
    with tabs[1]:
        render_insights(filtered)
    with tabs[2]:
        render_trends(filtered)
    # ── 薪资中心：薪资分析 + 薪资追踪 + 薪资矩阵 ──
    with tabs[3]:
        render_salary_analysis(filtered)
        st.markdown("---")
        render_salary_trend(DB_PATH)
        st.markdown("---")
        render_salary_matrix(filtered)
    with tabs[4]:
        render_city_compare(jobs_all)
    with tabs[5]:
        render_job_table(filtered)
    # ── 成都深度：成都专题 + 成都vs全国 + 成都推荐 ──
    with tabs[6]:
        render_chengdu_special(DB_PATH)
        st.markdown("---")
        render_chengdu_vs_national(DB_PATH)
        st.markdown("---")
        render_chengdu_recommender(jobs_all)
    # ── 技能网络：技能网络 + 学习路线 ──
    with tabs[7]:
        render_skill_network(filtered)
        st.markdown("---")
        render_skill_guide()
    # ── 雇主：雇主画像 + 公司画像 ──
    with tabs[8]:
        render_employers(jobs_all)
        st.markdown("---")
        render_company_profiler(DB_PATH)
    # ── 推荐中心：智能推荐 + 岗位推荐 + 竞争力 ──
    with tabs[9]:
        render_recommender(jobs_all)
        st.markdown("---")
        render_competitiveness(jobs_all)
    # ── AI分析：LLM增强 + LLM分析 ──
    with tabs[10]:
        render_llm_prompts(jobs_all)
        st.markdown("---")
        render_llm_analysis(DB_PATH)
    with tabs[11]:
        render_salary_predictor(DB_PATH)
    with tabs[12]:
        render_rag_chat(DB_PATH)
    with tabs[13]:
        render_agent_chat(DB_PATH)
    with tabs[14]:
        render_collection_monitor(DB_PATH)
    # ── 工具箱：简历匹配 + JD分析 + 报告生成 + 岗位推送 ──
    with tabs[15]:
        render_resume_matcher(DB_PATH)
        st.markdown("---")
        render_jd_analyzer(DB_PATH)
        st.markdown("---")
        render_report_generator(DB_PATH)
        st.markdown("---")
        render_job_pusher(DB_PATH)
    with tabs[16]:
        render_salary_advisor(filtered)
    with tabs[17]:
        render_career_copilot(filtered)
    with tabs[18]:
        render_snapshot_engine(DB_PATH)
    with tabs[19]:
        render_weekly_report(DB_PATH)
    with tabs[20]:
        render_market_intelligence(filtered)
    with tabs[21]:
        render_skill_roi(filtered)
    with tabs[22]:
        render_interview_simulator(filtered)
    with tabs[23]:
        render_job_compare(DB_PATH, jobs_all)
    with tabs[24]:
        render_application_tracker(DB_PATH, jobs_all)


def _inject_tab_scroll_css():
    """注入 CSS：让 tab-list 支持横向滚动 + 细滚动条 + 箭头按钮样式。"""
    st.markdown("""
<style>
/* ── Tab 横向滚动容器 ── */
[data-baseweb="tab-list"] {
    overflow-x: auto !important;
    overflow-y: hidden !important;
    flex-wrap: nowrap !important;
    scroll-behavior: smooth;
    -webkit-overflow-scrolling: touch;
    scrollbar-width: thin;
    scrollbar-color: #ccc transparent;
    padding-bottom: 4px;
    gap: 6px !important;
}
[data-baseweb="tab-list"]::-webkit-scrollbar {
    height: 5px;
}
[data-baseweb="tab-list"]::-webkit-scrollbar-track {
    background: transparent;
}
[data-baseweb="tab-list"]::-webkit-scrollbar-thumb {
    background: #c0c0c0;
    border-radius: 3px;
}
[data-baseweb="tab-list"]::-webkit-scrollbar-thumb:hover {
    background: #999;
}
/* ── 箭头按钮样式 ── */
.tab-scroll-btn {
    cursor: pointer;
    border: 1px solid #e0e0e0;
    background: #fafafa;
    border-radius: 6px;
    width: 30px;
    height: 34px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 12px;
    color: #666;
    transition: all .15s;
    flex-shrink: 0;
    user-select: none;
    line-height: 1;
}
.tab-scroll-btn:hover {
    background: #e8e8e8;
    color: #333;
    border-color: #bbb;
}
.tab-scroll-btn:active {
    background: #d0d0d0;
}
.tab-scroll-btn.faded {
    opacity: 0.25;
    pointer-events: none;
}
</style>
    """, unsafe_allow_html=True)


def _inject_tab_scroll_js():
    """注入 JS：在 tab-list 左右两侧添加箭头按钮，滚轮横向滚动。"""
    from streamlit.components.v1 import html
    html("""
<script>
(function() {
    const SEL = '[data-baseweb="tab-list"]';
    const SCROLL = 280;  // 每次滚动像素

    function setup() {
        const tabList = window.parent.document.querySelector(SEL);
        if (!tabList) return;
        if (tabList.dataset.scrollReady) return;
        tabList.dataset.scrollReady = '1';

        // 创建外层 flex 容器
        const wrapper = window.parent.document.createElement('div');
        wrapper.style.cssText = 'display:flex;align-items:stretch;gap:4px;width:100%;';
        tabList.parentNode.insertBefore(wrapper, tabList);

        // 左箭头
        const leftBtn = window.parent.document.createElement('div');
        leftBtn.className = 'tab-scroll-btn';
        leftBtn.textContent = '\u25C0';
        leftBtn.title = '向左滚动';
        leftBtn.addEventListener('click', function() {
            tabList.scrollBy({ left: -SCROLL, behavior: 'smooth' });
        });

        // 把 tabList 移入 wrapper
        wrapper.appendChild(leftBtn);
        wrapper.appendChild(tabList);

        // 右箭头
        const rightBtn = window.parent.document.createElement('div');
        rightBtn.className = 'tab-scroll-btn';
        rightBtn.textContent = '\u25B6';
        rightBtn.title = '向右滚动';
        rightBtn.addEventListener('click', function() {
            tabList.scrollBy({ left: SCROLL, behavior: 'smooth' });
        });
        wrapper.appendChild(rightBtn);

        // 滚轮 → 横向滚动
        tabList.addEventListener('wheel', function(e) {
            if (Math.abs(e.deltaY) <= Math.abs(e.deltaX)) return;
            e.preventDefault();
            tabList.scrollLeft += e.deltaY;
        }, { passive: false });

        // 更新箭头显隐
        function updateArrows() {
            var atStart = tabList.scrollLeft <= 1;
            var atEnd = tabList.scrollLeft + tabList.clientWidth >= tabList.scrollWidth - 2;
            leftBtn.classList.toggle('faded', atStart);
            rightBtn.classList.toggle('faded', atEnd);
        }
        tabList.addEventListener('scroll', updateArrows);
        window.addEventListener('resize', updateArrows);
        // 初始状态 + MutationObserver（tab 切换后重算）
        updateArrows();
        setTimeout(updateArrows, 200);
        setTimeout(updateArrows, 800);
    }

    // 轮询等待 tab-list 出现在 DOM（Streamlit 异步渲染）
    var attempts = 0;
    var timer = setInterval(function() {
        attempts++;
        var el = window.parent.document.querySelector(SEL);
        if (el && !el.dataset.scrollReady) {
            setup();
            clearInterval(timer);
        } else if (attempts > 60) {
            clearInterval(timer);
        }
    }, 300);
})();
</script>
    """, height=0)


if __name__ == "__main__":
    main()
