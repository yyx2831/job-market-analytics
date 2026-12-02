"""JD 深度分析 + 职业路径规划标签页。"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.analytics.jd_analyzer import JDAnalyzer


def render_jd_analyzer(db_path: str | Path) -> None:
    """渲染 JD 分析标签页。"""
    st.subheader("🔍 JD 深度分析 & 职业路径")
    st.caption("从 8,000+ 岗位描述中提取隐藏技能、软技能、工作内容，规划职业学习路径")

    analyzer = JDAnalyzer(db_path)

    # ── 子标签 ──
    sub_tab1, sub_tab2, sub_tab3 = st.tabs([
        "📊 市场洞察", "🛤️ 职业路径", "🔎 单岗位分析",
    ])

    # ═══════════════════════════════════════
    # Tab 1: 市场洞察
    # ═══════════════════════════════════════
    with sub_tab1:
        col1, col2 = st.columns([1, 3])
        with col1:
            city_filter = st.selectbox(
                "城市", ["成都", "全国"], key="jd_city",
            )
            sample_size = st.slider("采样数", 100, 1000, 500, step=100, key="jd_sample")

        if st.button("🚀 分析市场 JD", type="primary", key="jd_analyze_btn"):
            with st.spinner(f"分析 {sample_size} 条 JD..."):
                city_param = city_filter if city_filter != "全国" else None
                result = analyzer.batch_analyze(city=city_param, limit=sample_size)

            st.session_state.jd_result = result
            st.session_state.jd_analyzer = analyzer

        if "jd_result" in st.session_state:
            result = st.session_state.jd_result

            st.markdown(f"**分析岗位: {result['total_analyzed']} 条**")

            # TOP 技能
            st.markdown("### 🏆 TOP 20 技能")
            skills_df = pd.DataFrame(
                result["skill_frequency"][:20],
                columns=["技能", "出现次数"],
            )
            fig = px.bar(skills_df, x="出现次数", y="技能", orientation="h",
                         color="出现次数", color_continuous_scale="Blues")
            fig.update_layout(yaxis={"categoryorder": "total ascending"}, height=500)
            st.plotly_chart(fig, use_container_width=True)

            col_a, col_b = st.columns(2)

            with col_a:
                st.markdown("### 💼 TOP 工作内容")
                act_df = pd.DataFrame(
                    result["top_activities"],
                    columns=["工作内容", "出现次数"],
                )
                fig2 = px.bar(act_df, x="出现次数", y="工作内容", orientation="h",
                              color="出现次数", color_continuous_scale="Greens")
                fig2.update_layout(yaxis={"categoryorder": "total ascending"}, height=400)
                st.plotly_chart(fig2, use_container_width=True)

            with col_b:
                st.markdown("### 🧠 TOP 软技能")
                soft_df = pd.DataFrame(
                    result["top_soft_skills"],
                    columns=["软技能", "出现次数"],
                )
                fig3 = px.bar(soft_df, x="出现次数", y="软技能", orientation="h",
                              color="出现次数", color_continuous_scale="Oranges")
                fig3.update_layout(yaxis={"categoryorder": "total ascending"}, height=400)
                st.plotly_chart(fig3, use_container_width=True)

            # 高薪技能
            st.markdown("### 💰 TOP 15 高薪技能")
            salary_df = pd.DataFrame(
                result["top_salary_skills"][:15],
                columns=["技能", "平均月薪"],
            )
            salary_df["平均月薪"] = salary_df["平均月薪"].astype(int)
            fig4 = px.bar(salary_df, x="平均月薪", y="技能", orientation="h",
                          color="平均月薪", color_continuous_scale="Reds",
                          text=salary_df["平均月薪"].apply(lambda x: f"¥{x:,}"))
            fig4.update_layout(yaxis={"categoryorder": "total ascending"}, height=450)
            st.plotly_chart(fig4, use_container_width=True)

    # ═══════════════════════════════════════
    # Tab 2: 职业路径
    # ═══════════════════════════════════════
    with sub_tab2:
        st.markdown("### 🛤️ 职业路径规划")
        st.caption("输入你当前技能，基于市场数据分析推荐学习路径")

        col1, col2 = st.columns([1, 2])
        with col1:
            direction = st.selectbox(
                "目标方向", ["Python", "数据", "前端", "后端", "AI/算法", "DevOps"],
                key="career_direction",
            )
            current = st.text_input(
                "当前技能（逗号分隔）",
                value="Python, MySQL, Linux",
                key="career_current",
            )

        if st.button("🎯 生成学习路径", type="primary", key="career_btn"):
            current_skills = [s.strip() for s in current.split(",") if s.strip()]

            with st.spinner("分析技能共现矩阵..."):
                # 确保 analyzer 有共现数据
                if analyzer._cooccurrence is None:
                    analyzer.batch_analyze(city="成都", limit=500)

                path = analyzer.career_path(direction, current_skills)

            st.session_state.career_path = path

        if "career_path" in st.session_state:
            path = st.session_state.career_path

            # 覆盖率
            col_m1, col_m2, col_m3 = st.columns(3)
            col_m1.metric("市场相关技能数", path["total_market_skills"])
            col_m2.metric("你已覆盖", len(path["skills_you_have"]))
            col_m3.metric("覆盖率", f"{path['coverage_pct']}%")

            # 已有技能
            if path["skills_you_have"]:
                st.markdown("### ✅ 你已掌握的技能")
                for s in path["skills_you_have"]:
                    st.markdown(f"- **{s['skill']}** (市场出现 {s['frequency']} 次)")

            # 推荐学习
            if path["skills_to_learn"]:
                st.markdown("### 📚 推荐学习路径（按优先级排序）")

                learn_df = pd.DataFrame(path["skills_to_learn"])
                learn_df.columns = ["技能", "市场频率", "与已有技能共现", "优先级"]

                # 用颜色标记优先级
                for _, row in learn_df.iterrows():
                    priority_emoji = {"高": "🔴", "中": "🟡", "低": "🟢"}.get(row["优先级"], "⚪")
                    st.markdown(
                        f"{priority_emoji} **{row['技能']}** "
                        f"— 市场出现 {row['市场频率']} 次, "
                        f"与已有技能共现 {row['与已有技能共现']} 次 "
                        f"(优先级: {row['优先级']})"
                    )

                # 学习路径图
                if len(path["skills_to_learn"]) > 1:
                    fig_path = go.Figure()
                    fig_path.add_trace(go.Scatter(
                        x=list(range(1, len(path["skills_to_learn"]) + 1)),
                        y=[s["skill"] for s in path["skills_to_learn"]],
                        mode="markers+lines+text",
                        text=[s["skill"] for s in path["skills_to_learn"]],
                        textposition="top center",
                        marker=dict(
                            size=[15 + s["overlap_with_current"] * 2 for s in path["skills_to_learn"]],
                            color=[{"高": "#e74c3c", "中": "#f39c12", "低": "#27ae60"}.get(s["priority"], "#95a5a6") for s in path["skills_to_learn"]],
                        ),
                        line=dict(color="#3498db", width=2, dash="dot"),
                    ))
                    fig_path.update_layout(
                        title="学习路径推荐",
                        xaxis_title="学习顺序",
                        yaxis_title="技能",
                        height=400,
                    )
                    st.plotly_chart(fig_path, use_container_width=True)
            else:
                st.success("🎉 你已经掌握了该方向的所有核心技能！")

    # ═══════════════════════════════════════
    # Tab 3: 单岗位分析
    # ═══════════════════════════════════════
    with sub_tab3:
        st.markdown("### 🔎 单岗位 JD 深度分析")

        import sqlite3
        conn = sqlite3.connect(str(db_path))

        # 搜索岗位
        search = st.text_input("搜索岗位标题", value="", key="jd_search", placeholder="输入关键词...")

        if search:
            rows = conn.execute(
                "SELECT id, title, company_name, city, salary_text FROM jobs WHERE is_active=1 "
                "AND description IS NOT NULL AND description != '' "
                "AND (title LIKE ? OR company_name LIKE ?) "
                "ORDER BY crawl_time DESC LIMIT 20",
                (f"%{search}%", f"%{search}%"),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, title, company_name, city, salary_text FROM jobs WHERE is_active=1 "
                "AND description IS NOT NULL AND description != '' "
                "AND city = '成都' "
                "ORDER BY crawl_time DESC LIMIT 20",
            ).fetchall()

        conn.close()

        if rows:
            options = [f"{r[1]} @ {r[2]} ({r[3]})" for r in rows]
            selected = st.selectbox("选择岗位", options, key="jd_select")
            selected_idx = options.index(selected) if selected in options else 0
            job_id = rows[selected_idx][0]

            if st.button("🔍 分析 JD", type="primary", key="jd_single_btn"):
                with st.spinner("分析中..."):
                    result = analyzer.analyze_jd(job_id)

                if "error" in result:
                    st.error(result["error"])
                else:
                    # 基本信息
                    col1, col2, col3 = st.columns(3)
                    col1.write(f"**岗位**: {result['title']}")
                    col2.write(f"**公司**: {result['company']}")
                    col3.write(f"**薪资**: {result['salary']}")

                    col4, col5, col6 = st.columns(3)
                    col4.write(f"**城市**: {result['city']}")
                    col5.write(f"**经验**: {result['experience']}")
                    col6.write(f"**学历**: {result['education']}")

                    st.markdown("---")

                    # 技能对比
                    col_s1, col_s2 = st.columns(2)
                    with col_s1:
                        st.markdown("### 📋 已标注技能")
                        if result["existing_skills"]:
                            for s in result["existing_skills"]:
                                st.markdown(f"- `{s}`")
                        else:
                            st.info("无标注技能")

                    with col_s2:
                        st.markdown("### 🔍 JD 新发现技能")
                        if result["jd_extracted_skills"]:
                            new_skills = result["new_skills_from_jd"]
                            for s in result["jd_extracted_skills"]:
                                if s in new_skills:
                                    st.markdown(f"- 🆕 `{s}`")
                                else:
                                    st.markdown(f"- `{s}`")
                        else:
                            st.info("未发现额外技能")

                    # 软技能 & 工作内容
                    col_a1, col_a2 = st.columns(2)
                    with col_a1:
                        st.markdown("### 🧠 软技能要求")
                        if result["soft_skills"]:
                            for s in result["soft_skills"]:
                                st.markdown(f"- {s}")
                        else:
                            st.info("未识别到")

                    with col_a2:
                        st.markdown("### 💼 工作内容")
                        if result["activities"]:
                            for a in result["activities"]:
                                st.markdown(f"- {a}")
                        else:
                            st.info("未识别到")

                    # JD 摘要
                    st.markdown("### 📄 JD 摘要")
                    st.info(result["jd_summary"])
        else:
            st.info("没有找到匹配的岗位")
