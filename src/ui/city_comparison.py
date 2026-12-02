"""横向城市对比 UI — 多城市岗位/薪资/生活成本对比。"""

import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd

from src.analytics.city_comparison import CityComparator, CITY_COST_INDEX, CITY_RENT


def render_city_comparison(db_path) -> None:
    """渲染横向城市对比页面。"""
    st.subheader("🌍 横向城市对比")
    st.caption("对比多城市前端岗位数量、薪资水平、生活成本调整后实际收入")

    # 城市选择
    available_cities = ["成都", "北京", "上海", "深圳", "杭州", "广州", "南京",
                        "武汉", "西安", "苏州", "重庆", "长沙"]

    col1, col2 = st.columns([3, 1])
    with col1:
        selected = st.multiselect(
            "选择对比城市",
            available_cities,
            default=["成都", "北京", "上海", "深圳", "杭州"],
            key="city_cmp_select",
        )
    with col2:
        keyword = st.text_input("岗位关键词", value="前端", key="city_cmp_kw")
        current_salary = st.number_input("当前月薪", value=13000, step=1000, key="city_cmp_sal")

    if len(selected) < 2:
        st.info("请至少选择 2 个城市进行对比。")
        return

    # 执行对比
    comparator = CityComparator(str(db_path))
    result = comparator.compare_cities(selected, keyword, current_salary, "成都")

    if not result.cities:
        st.warning("未找到匹配岗位，请尝试其他关键词。")
        return

    # 1. 推荐
    st.markdown("---")
    st.markdown("### 📋 决策建议")
    for rec in result.recommendations:
        st.markdown(f"- {rec}")

    # 2. 对比表
    st.markdown("### 📊 详细对比")
    df = pd.DataFrame(result.comparison_table)

    display_cols = {
        "city": "城市",
        "total_jobs": "岗位数",
        "avg_salary": "均薪",
        "median_salary": "中位薪",
        "p90_salary": "P90",
        "has_jd_pct": "JD覆盖%",
        "real_salary_pct": "真实薪资%",
        "cost_index": "成本指数",
        "rent": "房租",
        "adjusted_income": "调整后收入",
        "disposable_income": "可支配收入",
        "uplift_vs_current": "vs当前涨幅%",
    }
    df_display = df.rename(columns=display_cols)[list(display_cols.values())]

    # 格式化数字列
    for col in ["均薪", "中位薪", "P90", "房租", "调整后收入", "可支配收入"]:
        if col in df_display.columns:
            df_display[col] = df_display[col].apply(lambda x: f"¥{x:,.0f}")
    for col in ["JD覆盖%", "真实薪资%", "vs当前涨幅%"]:
        if col in df_display.columns:
            df_display[col] = df_display[col].apply(lambda x: f"{x:.0f}%")

    st.dataframe(df_display, use_container_width=True, hide_index=True)

    # 3. 可视化
    st.markdown("### 📈 可视化对比")

    col1, col2 = st.columns(2)

    with col1:
        # 均薪 vs 调整后收入
        fig = go.Figure()
        cities_list = [r["city"] for r in result.comparison_table]
        avg_sals = [r["avg_salary"] for r in result.comparison_table]
        adj_sals = [r["adjusted_income"] for r in result.comparison_table]

        fig.add_trace(go.Bar(name="名义均薪", x=cities_list, y=avg_sals,
                             marker_color="#3B82F6", text=[f"¥{s:,.0f}" for s in avg_sals],
                             textposition="outside"))
        fig.add_trace(go.Bar(name="调整后收入", x=cities_list, y=adj_sals,
                             marker_color="#10B981", text=[f"¥{s:,.0f}" for s in adj_sals],
                             textposition="outside"))
        fig.update_layout(
            title="名义薪资 vs 生活成本调整后",
            barmode="group",
            yaxis_title="¥/月",
            height=400,
        )
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        # 可支配收入（均薪 - 房租）
        fig2 = go.Figure()
        disp = [r["disposable_income"] for r in result.comparison_table]
        rents = [r["rent"] for r in result.comparison_table]

        fig2.add_trace(go.Bar(name="可支配收入", x=cities_list, y=disp,
                              marker_color="#22C55E", text=[f"¥{d:,.0f}" for d in disp],
                              textposition="outside"))
        fig2.add_trace(go.Bar(name="房租", x=cities_list, y=rents,
                              marker_color="#EF4444", text=[f"¥{r:,.0f}" for r in rents],
                              textposition="outside"))
        fig2.update_layout(
            title="可支配收入 vs 房租",
            barmode="stack",
            yaxis_title="¥/月",
            height=400,
        )
        st.plotly_chart(fig2, use_container_width=True)

    # 4. 薪资分位数对比
    st.markdown("### 📊 薪资分位数分布")
    fig3 = go.Figure()
    for cs in result.cities:
        fig3.add_trace(go.Box(
            name=cs.city,
            q1=[cs.p25_salary],
            median=[cs.median_salary],
            q3=[cs.p75_salary],
            lowerfence=[cs.p10_salary],
            upperfence=[cs.p90_salary],
            mean=[cs.avg_salary],
        ))
    fig3.update_layout(
        title="各城市薪资分位数",
        yaxis_title="¥/月",
        height=350,
    )
    st.plotly_chart(fig3, use_container_width=True)

    # 5. 技能需求对比
    if result.skill_comparison:
        st.markdown("### 🔧 技能需求对比")
        skill_data = []
        all_skills = set()
        for city_skills in result.skill_comparison.values():
            all_skills.update(city_skills.keys())

        for skill in list(all_skills)[:10]:
            row = {"技能": skill}
            for city in result.skill_comparison:
                row[city] = result.skill_comparison[city].get(skill, 0)
            skill_data.append(row)

        if skill_data:
            df_skills = pd.DataFrame(skill_data)
            st.dataframe(df_skills, use_container_width=True, hide_index=True)

    # 6. TOP 公司
    st.markdown("### 🏢 各城市 TOP 公司")
    for cs in result.cities:
        if cs.top_companies:
            st.markdown(f"**{cs.city}**: {', '.join(cs.top_companies[:5])}")
