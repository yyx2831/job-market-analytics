"""公司画像标签页 — 公司排行榜 / 画像 / 对比 / 行业洞察。"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.analytics.company_profiler import CompanyProfiler


def render_company_profiler(db_path: str | Path) -> None:
    """渲染公司画像标签页。"""
    st.subheader("🏢 公司画像 & 招聘行为分析")
    st.caption("公司招聘规模/薪资/技能/行业洞察 · 2677 家公司数据")

    cp = CompanyProfiler(db_path)

    # ── 子标签 ──
    sub1, sub2, sub3, sub4 = st.tabs([
        "📊 公司排行榜", "🔍 公司画像", "⚖️ 公司对比", "🏭 行业洞察",
    ])

    # ═══════════════════════════════════════
    # Tab 1: 公司排行榜
    # ═══════════════════════════════════════
    with sub1:
        col1, col2, col3 = st.columns(3)
        with col1:
            city = st.selectbox(
                "城市", ["成都", "北京", "上海", "杭州", "深圳", "广州", "全国"],
                key="cp_rank_city",
            )
        with col2:
            by = st.selectbox(
                "排行维度", ["count", "salary", "skill_diversity"],
                format_func=lambda x: {"count": "招聘量", "salary": "薪资", "skill_diversity": "技能多样性"}[x],
                key="cp_rank_by",
            )
        with col3:
            min_jobs = st.slider("最少岗位数", 1, 10, 3, key="cp_min_jobs")

        if st.button("🚀 生成排行榜", type="primary", key="cp_rank_btn"):
            city_param = city if city != "全国" else None
            with st.spinner("计算中..."):
                companies = cp.rank_companies(
                    city=city_param, by=by, min_listings=min_jobs, limit=30,
                )
            st.session_state.cp_companies = companies

        if "cp_companies" in st.session_state:
            companies = st.session_state.cp_companies
            df = pd.DataFrame(companies)
            df["薪资(K)"] = df["avg_salary"].apply(
                lambda x: f"{x/1000:.1f}" if x > 0 else "N/A"
            )

            st.markdown(f"### 🏆 {city} 公司排行 ({len(companies)} 家)")

            # 柱状图
            if by == "count":
                y_col = "total_jobs"
                y_label = "招聘岗位数"
                color_scale = "Blues"
            elif by == "salary":
                y_col = "avg_salary"
                y_label = "平均薪资"
                color_scale = "Greens"
            else:
                y_col = "title_diversity"
                y_label = "岗位多样性"
                color_scale = "Purples"

            fig = px.bar(
                df.head(20).iloc[::-1],
                x=y_col, y="company", orientation="h",
                color=y_col, color_continuous_scale=color_scale,
                hover_data={k: True for k in ["total_jobs", "avg_salary", "main_industry", "cities"]},
            )
            fig.update_layout(
                yaxis={"categoryorder": "total ascending"},
                xaxis_title=y_label,
                height=500,
            )
            st.plotly_chart(fig, use_container_width=True)

            # 表格
            st.dataframe(
                df[["company", "total_jobs", "avg_salary", "main_industry", "cities", "title_diversity"]],
                column_config={
                    "company": "公司",
                    "total_jobs": "岗位数",
                    "avg_salary": st.column_config.NumberColumn("均薪", format="¥%.0f"),
                    "main_industry": "主营行业",
                    "cities": "城市数",
                    "title_diversity": "岗位多样性",
                },
                hide_index=True,
                use_container_width=True,
            )

    # ═══════════════════════════════════════
    # Tab 2: 公司画像
    # ═══════════════════════════════════════
    with sub2:
        company_name = st.text_input(
            "输入公司名",
            value="字节跳动",
            key="cp_profile_name",
            placeholder="支持模糊搜索，如：字节跳动、腾讯...",
        )

        if st.button("🔍 查看画像", type="primary", key="cp_profile_btn"):
            with st.spinner(f"分析 {company_name}..."):
                profile = cp.get_profile(company_name)
            st.session_state.cp_profile = profile
            st.session_state.cp_company = company_name

        if "cp_profile" in st.session_state:
            profile = st.session_state.cp_profile
            company = st.session_state.cp_company

            if "error" in profile:
                st.warning(profile["error"])
            else:
                # 质量标记
                if profile.get("quality_flags"):
                    for flag in profile["quality_flags"]:
                        st.warning(f"⚠️ {flag}")

                # KPI 行
                col_k1, col_k2, col_k3, col_k4 = st.columns(4)
                col_k1.metric("岗位总数", profile["total_jobs"])
                col_k2.metric("活跃岗位", profile["active_jobs"])
                col_k3.metric("技能种类", profile["skill_count"])
                col_k4.metric(
                    "均薪",
                    f"¥{profile['salary']['avg']:,.0f}" if profile['salary']['avg'] else "N/A",
                    help=f"薪资覆盖 {profile['salary']['coverage_pct']}%",
                )

                # 公司信息
                col_info1, col_info2, col_info3 = st.columns(3)
                col_info1.write(f"**规模**: {profile['primary_company_size']}")
                col_info2.write(f"**融资**: {profile['primary_financing']}")
                col_info3.write(f"**城市数**: {len(profile['cities'])}")

                st.markdown("---")

                # 城市分布 & 行业
                col_c1, col_c2 = st.columns(2)
                with col_c1:
                    st.markdown("### 🌍 城市分布")
                    if profile["cities"]:
                        city_df = pd.DataFrame(
                            list(profile["cities"].items()),
                            columns=["城市", "岗位数"],
                        )
                        fig_city = px.pie(city_df, values="岗位数", names="城市", hole=0.4)
                        fig_city.update_layout(height=300)
                        st.plotly_chart(fig_city, use_container_width=True)
                    else:
                        st.info("无城市数据")

                with col_c2:
                    st.markdown("### 🏭 行业分布")
                    if profile["industries"]:
                        ind_df = pd.DataFrame(
                            list(profile["industries"].items()),
                            columns=["行业", "数量"],
                        )
                        fig_ind = px.bar(ind_df, x="数量", y="行业", orientation="h",
                                         color="数量", color_continuous_scale="Blues")
                        fig_ind.update_layout(yaxis={"categoryorder": "total ascending"}, height=300)
                        st.plotly_chart(fig_ind, use_container_width=True)
                    else:
                        st.info("无行业数据")

                # TOP 技能
                st.markdown("### 🔥 TOP 20 技能需求")
                if profile["top_skills"]:
                    skill_df = pd.DataFrame(
                        profile["top_skills"],
                        columns=["技能", "需求数"],
                    )
                    fig_skill = px.bar(skill_df, x="需求数", y="技能", orientation="h",
                                       color="需求数", color_continuous_scale="Oranges")
                    fig_skill.update_layout(yaxis={"categoryorder": "total ascending"}, height=450)
                    st.plotly_chart(fig_skill, use_container_width=True)
                else:
                    st.info("无技能数据")

                # 经验 & 学历 & TOP 岗位
                col_e1, col_e2, col_e3 = st.columns(3)
                with col_e1:
                    st.markdown("### 📚 经验要求")
                    if profile["experience_dist"]:
                        exp_df = pd.DataFrame(
                            list(profile["experience_dist"].items()),
                            columns=["经验", "数量"],
                        )
                        fig_exp = px.pie(exp_df, values="数量", names="经验", hole=0.5)
                        fig_exp.update_layout(height=280)
                        st.plotly_chart(fig_exp, use_container_width=True)

                with col_e2:
                    st.markdown("### 🎓 学历要求")
                    if profile["education_dist"]:
                        edu_df = pd.DataFrame(
                            list(profile["education_dist"].items()),
                            columns=["学历", "数量"],
                        )
                        fig_edu = px.pie(edu_df, values="数量", names="学历", hole=0.5)
                        fig_edu.update_layout(height=280)
                        st.plotly_chart(fig_edu, use_container_width=True)

                with col_e3:
                    st.markdown("### 📋 TOP 岗位")
                    if profile["top_titles"]:
                        for title, cnt in profile["top_titles"][:8]:
                            st.markdown(f"- `{title}` ({cnt})")

                # 招聘趋势
                st.markdown("### 📈 招聘趋势（按月）")
                if profile["hiring_timeline"]:
                    timeline_df = pd.DataFrame(
                        list(profile["hiring_timeline"].items()),
                        columns=["月份", "岗位数"],
                    )
                    timeline_df = timeline_df.sort_values("月份")
                    fig_timeline = px.line(
                        timeline_df, x="月份", y="岗位数",
                        markers=True, line_shape="spline",
                    )
                    fig_timeline.update_layout(height=300)
                    st.plotly_chart(fig_timeline, use_container_width=True)

                # 来源分布
                with st.expander("📡 数据来源 & 新鲜度"):
                    col_s1, col_s2 = st.columns(2)
                    with col_s1:
                        st.markdown("**来源分布**")
                        for src, cnt in profile["sources"].items():
                            st.markdown(f"- {src}: {cnt}")
                    with col_s2:
                        st.markdown("**数据新鲜度**")
                        st.write(f"最新: {profile['data_freshness']['latest_crawl']}")
                        st.write(f"最早: {profile['data_freshness']['oldest_crawl']}")

    # ═══════════════════════════════════════
    # Tab 3: 公司对比
    # ═══════════════════════════════════════
    with sub3:
        st.markdown("### ⚖️ 多公司横向对比")

        compare_names = st.text_input(
            "输入公司名（逗号分隔）",
            value="字节跳动, 腾讯, 网易",
            key="cp_compare_names",
        )

        if st.button("⚖️ 开始对比", type="primary", key="cp_compare_btn"):
            names = [n.strip() for n in compare_names.split(",") if n.strip()]
            if len(names) < 2:
                st.warning("请至少输入 2 家公司")
            else:
                with st.spinner("对比分析中..."):
                    comp = cp.compare(names)
                st.session_state.cp_compare = comp

        if "cp_compare" in st.session_state:
            comp = st.session_state.cp_compare
            if "error" in comp:
                st.warning(comp["error"])
            else:
                # 雷达图数据
                companies = comp["companies"]
                metrics_df = pd.DataFrame(comp["metrics"]).T

                # 归一化用于雷达图
                radar_df = metrics_df.copy()
                for col in radar_df.columns:
                    max_val = radar_df[col].max()
                    if max_val > 0:
                        radar_df[col] = radar_df[col] / max_val

                categories = list(radar_df.index)

                fig_radar = go.Figure()
                for company_name in companies:
                    fig_radar.add_trace(go.Scatterpolar(
                        r=radar_df[company_name].values,
                        theta=categories,
                        fill="toself",
                        name=company_name,
                    ))

                fig_radar.update_layout(
                    polar=dict(radialaxis=dict(visible=True, range=[0, 1])),
                    height=400,
                    title="公司多维对比雷达图",
                )
                st.plotly_chart(fig_radar, use_container_width=True)

                # 柱状图对比
                st.markdown("### 📊 关键指标对比")

                cols = st.columns(len(comp["metrics"]))
                for i, (metric, values) in enumerate(comp["metrics"].items()):
                    with cols[i]:
                        # 并发字典但顺序一致
                        metric_df = pd.DataFrame(
                            list(values.items()),
                            columns=["公司", metric],
                        )
                        fig = px.bar(
                            metric_df, x="公司", y=metric,
                            color="公司", text=metric_df[metric].apply(lambda x: f"{x:.1f}" if isinstance(x, float) else str(x)),
                        )
                        fig.update_layout(height=250, showlegend=False, title=metric)
                        st.plotly_chart(fig, use_container_width=True)

                # 技能重叠矩阵
                st.markdown("### 🔗 技能重叠矩阵 (%)")
                overlap_data = comp["skill_overlap_matrix"]
                overlap_df = pd.DataFrame(overlap_data)

                fig_heatmap = px.imshow(
                    overlap_df, text_auto=True,
                    color_continuous_scale="RdBu_r",
                    aspect="auto",
                )
                fig_heatmap.update_layout(height=350, title="技能 Jaccard 相似度 (%)")
                st.plotly_chart(fig_heatmap, use_container_width=True)

                # 独特技能
                if comp.get("unique_skills"):
                    st.markdown("### 🌟 各公司独特技能")
                    cols_uniq = st.columns(len(companies))
                    for i, (name, skills) in enumerate(comp["unique_skills"].items()):
                        with cols_uniq[i]:
                            st.markdown(f"**{name}**")
                            for s in skills:
                                st.markdown(f"- `{s}`")
                            if not skills:
                                st.info("无独特技能")

                # 共享技能 & 城市
                col_shared1, col_shared2 = st.columns(2)
                with col_shared1:
                    st.markdown("**共享技能**")
                    if comp.get("shared_skills"):
                        for s in comp["shared_skills"][:10]:
                            st.markdown(f"- `{s}`")
                    else:
                        st.info("无共享技能")

                with col_shared2:
                    st.markdown("**共享城市**")
                    if comp.get("shared_cities"):
                        for c in comp["shared_cities"]:
                            st.markdown(f"- {c}")
                    else:
                        st.info("无共享城市")

    # ═══════════════════════════════════════
    # Tab 4: 行业洞察
    # ═══════════════════════════════════════
    with sub4:
        st.markdown("### 🏭 行业招聘洞察")

        ind_city = st.selectbox(
            "城市", ["成都", "北京", "上海", "杭州", "深圳", "广州", "全国"],
            key="cp_ind_city",
        )

        if st.button("📊 分析行业", type="primary", key="cp_ind_btn"):
            city_param = ind_city if ind_city != "全国" else None
            with st.spinner("分析行业数据..."):
                insight = cp.industry_insight(city_param)
            st.session_state.cp_insight = insight

        if "cp_insight" in st.session_state:
            insight = st.session_state.cp_insight

            st.markdown(f"#### {insight['city']} · {len(insight['industries'])} 个行业")

            # 行业薪资 vs 岗位数气泡图
            ind_df = pd.DataFrame(insight["industries"])
            if not ind_df.empty:
                fig_bubble = px.scatter(
                    ind_df, x="jobs", y="avg_salary",
                    size="companies", color="title_diversity",
                    text="name", hover_name="name",
                    color_continuous_scale="Viridis",
                    labels={
                        "jobs": "岗位数", "avg_salary": "均薪",
                        "companies": "公司数", "title_diversity": "岗位多样性",
                    },
                )
                fig_bubble.update_traces(textposition="top center")
                fig_bubble.update_layout(height=450)
                st.plotly_chart(fig_bubble, use_container_width=True)

                # TOP 行业技能矩阵
                st.markdown("### 📚 各行业 TOP 技能需求")
                cols_ind = st.columns(min(4, len(ind_df.head(8))))
                for i, (_, row) in enumerate(ind_df.head(8).iterrows()):
                    with cols_ind[i % 4]:
                        sal_str = f"¥{row['avg_salary']/1000:.1f}K" if row['avg_salary'] else "N/A"
                        st.markdown(f"**{row['name']}** ({row['jobs']}条, {sal_str})")
                        for skill, cnt in (row.get("top_skills") or [])[:5]:
                            st.markdown(f"- `{skill}` ({cnt})")
                        if not row.get("top_skills"):
                            st.caption("无技能数据")
