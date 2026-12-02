"""市场智能分析 UI — 城市比较优势 + 新兴技能 + 城市标签 + 岗位质量。"""

from __future__ import annotations

import plotly.express as px
import pandas as pd
import streamlit as st

from src.analytics.market_intelligence import MarketIntelligence


def render_market_intelligence(jobs_df: pd.DataFrame) -> None:
    """市场智能分析标签页。"""

    st.subheader("🧠 市场智能分析")

    mi = MarketIntelligence()
    cities = sorted(jobs_df["city"].dropna().unique())

    tabs = st.tabs([
        "🏷 城市特色标签",
        "📊 技能比较优势",
        "🚀 新兴技能",
        "⭐ 岗位质量评分",
    ])

    # ── Tab 1: 城市特色标签 ──
    with tabs[0]:
        col1, col2 = st.columns([1, 3])
        with col1:
            target_city = st.selectbox(
                "选择城市", cities,
                index=cities.index("成都") if "成都" in cities else 0,
                key="mi_city_tags"
            )

        if target_city:
            tags = mi.city_tags(target_city)

            with col2:
                c1, c2, c3 = st.columns(3)
                with c1:
                    st.metric("均薪", f"¥{tags['avg_salary']:,.0f}")
                with c2:
                    ratio = tags["salary_vs_national"]
                    st.metric("全国比", f"{ratio:.1%}", delta=f"{'↑' if ratio>1 else '↓'}高薪" if ratio>1 else f"{'↓'}性价比")
                with c3:
                    st.metric("标签数", sum(len(t["tags"]) for t in tags["tags"]))

            st.markdown("---")
            for tag_group in tags["tags"]:
                if tag_group["tags"]:
                    cols = st.columns(len(tag_group["tags"]))
                    for i, tag in enumerate(tag_group["tags"]):
                        with cols[i]:
                            st.info(f"**{tag_group['category']}**\n\n{tag}")

    # ── Tab 2: 技能 RCA ──
    with tabs[1]:
        col1, col2 = st.columns([1, 3])
        with col1:
            rca_city = st.selectbox(
                "选择城市", cities,
                index=cities.index("成都") if "成都" in cities else 0,
                key="mi_rca_city"
            )

        if rca_city:
            rca = mi.skill_rca(rca_city, top_n=20)
            rca_df = pd.DataFrame(rca["top_specializations"])
            if not rca_df.empty:
                # 用 plotly bar chart
                fig = px.bar(
                    rca_df,
                    x="skill", y="rca",
                    title=f"{rca_city} 技能比较优势 (RCA)",
                    labels={"rca": "RCA指数", "skill": "技能"},
                    color="rca",
                    color_continuous_scale="RdYlGn",
                )
                fig.add_hline(y=1, line_dash="dash", line_color="gray",
                              annotation_text="全国平均 (RCA=1)")
                st.plotly_chart(fig, use_container_width=True)

                st.caption(f"RCA > 1 技能 {rca['rca_threshold_1']} 种 | "
                          f"RCA > 1.5 技能 {rca['rca_threshold_15']} 种 | "
                          f"城市岗位 {rca['city_jobs']} / 全国 {rca['national_jobs']}")
            else:
                st.info("该城市样本不足，暂无分析结果")

    # ── Tab 3: 新兴/高增长技能 ──
    with tabs[2]:
        col1, col2 = st.columns([1, 3])
        with col1:
            em_city_opt = st.selectbox(
                "城市", ["全国"] + cities,
                index=cities.index("成都") + 1 if "成都" in cities else 0,
                key="mi_em_city"
            )
            em_days = st.slider("时间窗口", 7, 90, 30, key="mi_em_days")
            em_city = em_city_opt if em_city_opt != "全国" else None

        if em_city_opt:
            em = mi.emerging_skills(em_city, days_recent=em_days, top_n=15)
            if "warning" in em:
                st.warning(em["warning"])
            else:
                with col2:
                    st.metric("近期新增", em["recent_total"])
                    st.metric("存量对比", em["hist_total"])
                    st.metric("新兴技能数", str(em["total_emerging"]) + " 项")

                if em["emerging"]:
                    em_df = pd.DataFrame(em["emerging"])
                    fig = px.bar(
                        em_df,
                        x="skill", y="growth_ratio",
                        title=f"{em_city_opt} 新兴/高增长技能 ({em_days}天窗口)",
                        labels={"growth_ratio": "增长倍数", "skill": "技能"},
                        color="growth_ratio",
                        color_continuous_scale="Blues",
                        hover_data=["recent_count", "hist_count"],
                    )
                    fig.add_hline(y=1, line_dash="dash", line_color="gray",
                                  annotation_text="持平线")
                    st.plotly_chart(fig, use_container_width=True)
                else:
                    st.info("该范围内未检测到显著增长的技能")

    # ── Tab 4: 岗位质量评分 ──
    with tabs[3]:
        st.markdown("#### ⭐ 岗位质量评分")
        st.caption("综合薪资/描述/公司/技能四个维度评估岗位质量")

        col1, col2 = st.columns([1, 3])
        with col1:
            qs_city = st.selectbox(
                "城市筛选", ["全部"] + cities,
                index=cities.index("成都") + 1 if "成都" in cities else 0,
                key="mi_qs_city"
            )

        # 从 DataFrame 取 TOP 高质量岗位
        quality_jobs = jobs_df[jobs_df["salary_avg"] > 0].copy()
        if qs_city != "全部":
            quality_jobs = quality_jobs[quality_jobs["city"] == qs_city]

        if not quality_jobs.empty:
            # 快速评分: 只用 DataFrame 信息做简化评分
            def quick_score(row):
                s = 0
                # 薪资分位
                sal = row.get("salary_avg") or 0
                s += min(100, sal / 300)  # 300元/K 基准
                # 公司规模
                size_map = {"10000人以上": 100, "5000-10000人": 85, "1000-5000人": 70,
                            "500-1000人": 55, "150-500人": 40, "50-150人": 25, "少于50人": 10}
                s += size_map.get(str(row.get("company_size", "")), 20) * 0.25
                # 技能
                skills_str = str(row.get("skills", "") or "")
                s += min(100, len(skills_str) / 10)
                return round(s)

            quality_jobs = quality_jobs.copy()
            quality_jobs["quick_score"] = quality_jobs.apply(quick_score, axis=1)
            top_q = quality_jobs.nlargest(30, "quick_score")

            st.dataframe(
                top_q[[
                    "title", "company_name", "city", "salary_avg",
                    "experience", "education", "quick_score"
                ]].rename(columns={
                    "title": "岗位", "company_name": "公司",
                    "city": "城市", "salary_avg": "月薪",
                    "experience": "经验", "education": "学历",
                    "quick_score": "质量分",
                }),
                use_container_width=True,
                hide_index=True,
            )
            st.caption(f"从 {len(quality_jobs)} 个有效岗位中筛选 TOP 30 高质量岗位")
