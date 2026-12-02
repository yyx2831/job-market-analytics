"""智能周报 Tab — 生成 + 预览 + 导出。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import streamlit as st

from src.analytics.weekly_report import WeeklyReport


def render_weekly_report(db_path) -> None:
    """渲染智能周报 Tab。"""
    st.subheader("📰 智能周报")
    st.caption("变化检测 · HTML/Markdown 生成 · 邮件推送准备")

    city = st.selectbox(
        "重点关注城市",
        ["成都", "北京", "上海", "深圳", "杭州", "广州", "南京", "武汉", "西安", "长沙"],
        index=0,
        key="wr_city",
    )

    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        if st.button("🔄 生成周报", type="primary", use_container_width=True, key="wr_gen"):
            with st.spinner("正在采集数据并生成周报..."):
                wr = WeeklyReport(db_path)
                data = wr.generate(city=city)
                st.session_state["wr_data"] = data
                st.session_state["wr_city"] = city

                html = wr.to_html()
                md = wr.to_markdown()
                st.session_state["wr_html"] = html
                st.session_state["wr_md"] = md

                wr.close()

                st.success(f"✅ 周报生成完成！({datetime.now().strftime('%H:%M')})")

    if "wr_data" not in st.session_state:
        st.info("👆 点击「生成周报」开始")
        return

    data = st.session_state["wr_data"]
    city = st.session_state.get("wr_city", city)

    c = data["current"]
    n = data["new_jobs"]

    # ── 核心 KPI ──
    st.markdown("#### 📈 核心指标")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("活跃岗位", f"{c['active_jobs']:,}", delta=f"+{n['total']} 本周")
    col2.metric("全国均薪", f"¥{c['avg_salary']:,}")
    col3.metric(f"{city}岗位", f"{c['chengdu_jobs']:,}", delta=f"+{n.get(city, 0)} 本周")
    col4.metric(f"{city}均薪", f"¥{c['chengdu_avg_salary']:,}")

    # ── Tabs for sections ──
    detail_tab, html_tab, md_tab, export_tab = st.tabs([
        "📊 详细数据", "🌐 HTML 预览", "📝 Markdown", "📤 导出"
    ])

    with detail_tab:
        _render_detail(data, city)

    with html_tab:
        if "wr_html" in st.session_state:
            st.components.v1.html(st.session_state["wr_html"], height=800, scrolling=True)

    with md_tab:
        if "wr_md" in st.session_state:
            st.code(st.session_state["wr_md"], language="markdown")

    with export_tab:
        _render_export()


def _render_detail(data: dict, city: str) -> None:
    """渲染详细数据。"""
    st = data["salary_trend"]
    hs = data["hot_skills"]
    hc = data["hot_companies"]

    # 快照对比
    sc = data["snapshot_compare"]
    if sc.get("metrics"):
        st.markdown("##### 📊 环比变化")
        import pandas as pd
        rows = []
        labels = {
            "active_jobs": "活跃岗位", "avg_salary": "全国均薪",
            "chengdu_jobs": "成都岗位", "chengdu_avg_salary": "成都均薪",
            "salary_coverage_pct": "薪资覆盖率", "total_companies": "公司总数",
        }
        for key, label in labels.items():
            if key in sc["metrics"]:
                m = sc["metrics"][key]
                arrow = "📈" if m["diff"] > 0 else "📉" if m["diff"] < 0 else "➡️"
                rows.append({
                    "指标": label, "上周": m["before"], "本周": m["after"],
                    "变化": f"{arrow} {m['diff']:+,.0f}",
                    "幅度": f"{m['pct_change']:+.1f}%",
                })
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    # 技能
    col1, col2 = st.columns(2)
    with col1:
        st.markdown(f"##### 🔧 {city}技能 TOP 10")
        import pandas as pd
        st.dataframe(pd.DataFrame([{
            "技能": s["skill"], "需求量": s["count"], "均薪": f"¥{s['avg_salary']:,}"
        } for s in hs["chengdu_top15"][:10]]), use_container_width=True, hide_index=True)

    with col2:
        st.markdown(f"##### 💰 {city}高薪技能 TOP 5")
        st.dataframe(pd.DataFrame([{
            "技能": s["skill"], "需求量": s["count"], "均薪": f"¥{s['avg_salary']:,}"
        } for s in hs["chengdu_high_salary"][:5]]), use_container_width=True, hide_index=True)

    # 薪资分位
    st.markdown(f"##### 💰 {city}薪资分布")
    quants = st["chengdu_quantiles"]
    import plotly.graph_objects as go
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=quants["P50"],
        title={"text": "中位数月薪(¥)"},
        gauge={
            "axis": {"range": [quants["P10"], quants["P90"]]},
            "bar": {"color": "#667eea"},
            "steps": [
                {"range": [quants["P10"], quants["P25"]], "color": "#fef3c7"},
                {"range": [quants["P25"], quants["P75"]], "color": "#dbeafe"},
                {"range": [quants["P75"], quants["P90"]], "color": "#dcfce7"},
            ],
            "threshold": {
                "line": {"color": "red", "width": 2},
                "value": quants["P75"],
            },
        },
    ))
    fig.update_layout(height=250)
    st.plotly_chart(fig, use_container_width=True)

    # 热招公司
    st.markdown(f"##### 🏢 {city}热招公司")
    import pandas as pd
    st.dataframe(pd.DataFrame([{
        "公司": r["company"], "岗位数": r["jobs"],
        "均薪": f"¥{r['avg_salary']:,}" if r["avg_salary"] else "—"
    } for r in hc]), use_container_width=True, hide_index=True)

    # 精选岗位
    st.markdown(f"##### ⭐ {city}高薪精选")
    import pandas as pd
    st.dataframe(pd.DataFrame([{
        "岗位": j["title"], "公司": j["company"],
        "月薪": f"¥{j['salary']:,}", "经验": j["experience"], "学历": j["education"],
    } for j in data["top_jobs"]]), use_container_width=True, hide_index=True)


def _render_export() -> None:
    """导出选项。"""
    st.markdown("#### 📤 导出周报")

    col1, col2 = st.columns(2)
    with col1:
        if "wr_html" in st.session_state:
            now = datetime.now().strftime("%Y%m%d")
            st.download_button(
                "🌐 下载 HTML 周报",
                data=st.session_state["wr_html"],
                file_name=f"weekly_report_{now}.html",
                mime="text/html",
                use_container_width=True,
            )
    with col2:
        if "wr_md" in st.session_state:
            now = datetime.now().strftime("%Y%m%d")
            st.download_button(
                "📝 下载 Markdown",
                data=st.session_state["wr_md"],
                file_name=f"weekly_report_{now}.md",
                mime="text/markdown",
                use_container_width=True,
            )

    st.markdown("---")
    st.markdown("#### 🤖 自动推送设置")
    st.info(
        "💡 可通过 cron + 邮件/飞书 Webhook 实现每周一早上自动推送周报。\n"
        "配置示例：`WeeklyReport().to_html()` → SMTP/Webhook 发送"
    )
