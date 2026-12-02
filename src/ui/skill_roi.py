"""技能 ROI 计算器 UI — 推荐最有"钱途"的技能。"""

from __future__ import annotations

import plotly.express as px
import pandas as pd
import streamlit as st

from src.analytics.skill_roi import SkillROI


def render_skill_roi(jobs_df: pd.DataFrame) -> None:
    """技能 ROI 计算器标签页。"""

    st.subheader("💎 技能 ROI 计算器")
    st.caption("用市场数据帮你选择最有'钱途'的技能投入")

    roi = SkillROI()
    cities = sorted(jobs_df["city"].dropna().unique())

    tabs = st.tabs([
        "📊 ROI 计算",
        "📁 投资组合",
        "🛤 学习路径",
    ])

    # 预置技能集
    preset_skills = {
        "Python后端": ["python", "sql", "flask", "django"],
        "Java后端": ["java", "sql", "spring", "mysql"],
        "前端": ["javascript", "html", "css", "vue", "react"],
        "数据分析": ["python", "sql", "pandas", "numpy"],
        "AI/ML": ["python", "pytorch", "tensorflow", "machine learning"],
        "运维/DevOps": ["linux", "docker", "kubernetes", "nginx"],
    }

    # ── Tab 1: ROI 计算 ──
    with tabs[0]:
        col1, col2 = st.columns([1, 3])

        with col1:
            preset = st.selectbox(
                "快速选择角色", ["自定义"] + list(preset_skills.keys()),
                key="roi_preset"
            )
            if preset != "自定义":
                default_skills = ", ".join(preset_skills[preset])
            else:
                default_skills = "python, sql"

            skills_input = st.text_area(
                "你当前的技能（逗号分隔）",
                value=default_skills,
                height=80,
                key="roi_skills",
                help="输入你已掌握的技能，系统会计算学新技能的增量回报"
            )
            roi_city = st.selectbox(
                "城市", ["全国"] + cities,
                index=cities.index("成都") + 1 if "成都" in cities else 0,
                key="roi_city"
            )
            roi_min = st.slider("最少共现数", 3, 30, 5, key="roi_min")
            roi_top = st.slider("返回数量", 5, 30, 12, key="roi_top")

        if skills_input:
            skills_list = [s.strip() for s in skills_input.split(",") if s.strip()]
            city_val = roi_city if roi_city != "全国" else None
            result = roi.calculate(skills_list, city=city_val, top_n=roi_top, min_overlap=roi_min)

            with col2:
                c1, c2, c3 = st.columns(3)
                with c1:
                    st.metric("基准薪资", f"¥{result['baseline_salary']:,}")
                with c2:
                    st.metric("技能岗位数", f"{result['total_jobs_with_skills']}")
                with c3:
                    st.metric("候选技能", f"{result['total_candidates']} 项")

            if result["recommendations"]:
                df = pd.DataFrame(result["recommendations"])
                # 图表: 薪资提升 vs 共现数
                fig = px.scatter(
                    df,
                    x="overlap_count", y="gain_pct",
                    size="roi_score",
                    color="difficulty",
                    text="skill",
                    title=f"技能 ROI 分布 ({roi_city})",
                    labels={
                        "overlap_count": "共现岗位数",
                        "gain_pct": "薪资提升(%)",
                        "difficulty": "难度",
                    },
                    color_discrete_map={"低": "green", "中": "orange", "高": "red"},
                )
                fig.update_traces(textposition="top center", marker=dict(opacity=0.7))
                fig.add_hline(y=0, line_dash="dash", line_color="gray")
                st.plotly_chart(fig, use_container_width=True)

                # 详细表格
                st.markdown("#### 📋 推荐详情")
                display_df = df.copy()
                display_df["薪资提升"] = display_df.apply(
                    lambda r: f"{'⬆' if r['salary_gain']>0 else '⬇'}¥{abs(r['salary_gain']):,}",
                    axis=1
                )
                st.dataframe(
                    display_df[[
                        "skill", "salary_with", "薪资提升", "gain_pct",
                        "overlap_count", "difficulty", "co_skills"
                    ]].rename(columns={
                        "skill": "技能", "salary_with": "掌握后月薪",
                        "gain_pct": "涨幅%", "overlap_count": "共现岗位",
                        "difficulty": "难度", "co_skills": "伴随技能",
                    }),
                    use_container_width=True, hide_index=True,
                )
            else:
                st.info("未找到符合条件的推荐。请扩大共现数或尝试其他技能组合。")

    # ── Tab 2: 投资组合 ──
    with tabs[1]:
        col1, col2 = st.columns([1, 3])
        with col1:
            pf_preset = st.selectbox(
                "快速选择角色", ["自定义"] + list(preset_skills.keys()),
                key="pf_preset"
            )
            pf_default = ", ".join(preset_skills.get(pf_preset, ["python", "sql"])) if pf_preset != "自定义" else "python, sql"
            pf_skills_input = st.text_area(
                "你当前的技能",
                value=pf_default,
                height=80,
                key="pf_skills"
            )
            pf_city = st.selectbox(
                "城市", ["全国"] + cities,
                index=cities.index("成都") + 1 if "成都" in cities else 0,
                key="pf_city"
            )

        if pf_skills_input:
            pf_list = [s.strip() for s in pf_skills_input.split(",") if s.strip()]
            pf_city_val = pf_city if pf_city != "全国" else None
            pf = roi.portfolio_analysis(pf_list, city=pf_city_val)

            with col2:
                st.metric("基准薪资", f"¥{pf['baseline_salary']:,}")

            if "portfolio" in pf:
                for group, info in pf["portfolio"].items():
                    with st.expander(
                        f"**{group}** — 推荐: {info['top_recommendation'] or '无'} "
                        f"（均涨幅 {info['avg_gain_pct']:+.1f}%）"
                    ):
                        if info["skills"]:
                            for s in info["skills"]:
                                st.markdown(
                                    f"- **{s['skill']}**: "
                                    f"{'⬆' if s['salary_gain']>0 else '⬇'}"
                                    f"¥{s['salary_with']:,} ({s['gain_pct']:+.1f}%) "
                                    f"— 共现 {s['overlap_count']} 岗, "
                                    f"难度: {s['difficulty']} "
                                    f"| co: {', '.join(s['co_skills'][:3])}"
                                )

    # ── Tab 3: 学习路径 ──
    with tabs[2]:
        col1, col2 = st.columns([1, 3])
        with col1:
            lp_preset = st.selectbox(
                "快速选择角色", ["自定义"] + list(preset_skills.keys()),
                key="lp_preset"
            )
            lp_default = ", ".join(preset_skills.get(lp_preset, ["python", "sql"])) if lp_preset != "自定义" else "python, sql"
            lp_skills_input = st.text_area(
                "你当前的技能",
                value=lp_default,
                height=80,
                key="lp_skills"
            )
            lp_target = st.text_input(
                "目标岗位", value="AI工程师",
                key="lp_target",
                help="你想转型到的目标岗位名称"
            )
            lp_city = st.selectbox(
                "城市", ["全国"] + cities,
                index=cities.index("成都") + 1 if "成都" in cities else 0,
                key="lp_city"
            )
            lp_steps = st.slider("路径步数", 2, 5, 3, key="lp_steps")

        if lp_skills_input and lp_target:
            lp_list = [s.strip() for s in lp_skills_input.split(",") if s.strip()]
            lp_city_val = lp_city if lp_city != "全国" else None
            path = roi.learning_path(lp_list, lp_target, city=lp_city_val, steps=lp_steps)

            with col2:
                c1, c2, c3 = st.columns(3)
                with c1:
                    st.metric("当前薪资", f"¥{path['final_salary'] - path['total_gain']:,}")
                with c2:
                    st.metric("最终薪资", f"¥{path['final_salary']:,}")
                with c3:
                    st.metric("总提升", f"+¥{path['total_gain']:,}")

            if path["path"]:
                st.markdown("#### 🛤 学习路径")
                for step in path["path"]:
                    st.markdown(
                        f"**Step {step['step']}**: 学 **{step['skill']}** → "
                        f"薪资 ¥{step['new_salary']:,} "
                        f"({'⬆' if step['gain']>0 else '⬇'}"
                        f"+{step['gain_pct']:.0f}%) "
                        f"| 难度: {step['difficulty']}"
                    )

                st.markdown(
                    f"**新增技能**: {', '.join(path['final_skills'])}"
                )
