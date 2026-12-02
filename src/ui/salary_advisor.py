"""薪资谈判助手 Tab — 交互式谈薪工具。"""

from __future__ import annotations

import json
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.analytics.salary_advisor import SalaryAdvisor


def render_salary_advisor(jobs: pd.DataFrame) -> None:
    """渲染薪资谈判助手 Tab。"""
    st.subheader("💼 薪资谈判助手")
    st.caption("基于市场数据 + 预测模型，给出科学的谈薪策略")

    # ── 输入区 ────────────────────────────────────────────────
    col1, col2, col3 = st.columns(3)

    with col1:
        city = st.selectbox(
            "🎯 目标城市",
            ["成都", "北京", "上海", "杭州", "深圳", "广州", "武汉", "南京", "西安"],
            index=0,
            key="neg_city",
        )
        experience = st.selectbox(
            "📊 工作经验",
            ["应届", "1年以下", "1-3年", "3-5年", "5-10年", "10年+", "不限"],
            index=3,
            key="neg_exp",
        )

    with col2:
        education = st.selectbox(
            "🎓 学历",
            ["大专", "本科", "硕士", "博士", "不限"],
            index=1,
            key="neg_edu",
        )
        skills_text = st.text_input(
            "🔧 技能（逗号分隔）",
            value="Python, Docker, Kubernetes",
            key="neg_skills",
        )

    with col3:
        company_size = st.selectbox(
            "🏢 公司规模",
            ["少于15人", "15-50人", "50-150人", "150-500人", "500-1000人", "1000-5000人", "5000-10000人", "10000人以上"],
            index=5,
            key="neg_size",
        )
        industry = st.selectbox(
            "🏭 行业",
            ["互联网", "计算机软件", "通信", "电子技术", "金融", "医疗", "汽车", "教育", "制造业", "其他"],
            index=0,
            key="neg_ind",
        )

    # 可选输入
    with st.expander("📝 更多信息（可选，提升建议精度）", expanded=False):
        col_a, col_b = st.columns(2)
        with col_a:
            current_offer = st.number_input(
                "已拿到 offer 月薪 (¥)",
                min_value=0, value=0, step=1000,
                key="neg_offer",
                help="如果已拿到 offer，填入月薪金额",
            )
            current_salary = st.number_input(
                "当前月薪 (¥)",
                min_value=0, value=0, step=1000,
                key="neg_current",
                help="当前工作的月薪，用于计算涨幅建议",
            )
        with col_b:
            target_company = st.text_input(
                "目标公司名称",
                value="",
                placeholder="如：字节跳动、腾讯...",
                key="neg_company",
                help="输入目标公司名，查看该公司历史薪资基准",
            )

    # ── 执行分析 ────────────────────────────────────────────────
    if st.button("🚀 生成谈薪建议", type="primary", use_container_width=True, key="neg_run"):
        skills = [s.strip() for s in skills_text.split(",") if s.strip()]

        with st.spinner("正在分析市场数据..."):
            advisor = SalaryAdvisor()
            try:
                result = advisor.advise(
                    city=city,
                    experience=experience,
                    education=education,
                    skills=skills,
                    company_size=company_size,
                    industry=industry,
                    current_offer=current_offer if current_offer > 0 else None,
                    current_salary=current_salary if current_salary > 0 else None,
                    target_company=target_company if target_company else None,
                )
                _render_result(result, skills)
            except Exception as e:
                st.error(f"分析失败: {e}")
            finally:
                advisor.close()


def _render_result(result: dict[str, Any], skills: list[str]) -> None:
    """渲染分析结果。"""
    st.markdown("---")

    # ── 1. 核心预测 ────────────────────────────────────────────
    pred = result["prediction"]
    quantiles = pred.get("quantiles", {})

    st.markdown("### 📊 市场薪资定位")

    # KPI 卡片
    kpi_cols = st.columns(5)
    kpi_cols[0].metric("模型预测", pred.get("monthly", "—"))
    kpi_cols[1].metric("市场 P25", f"¥{quantiles.get('P25', 0):,.0f}")
    kpi_cols[2].metric("市场中位 P50", f"¥{quantiles.get('P50', 0):,.0f}")
    kpi_cols[3].metric("市场 P75", f"¥{quantiles.get('P75', 0):,.0f}")
    kpi_cols[4].metric("市场 P90", f"¥{quantiles.get('P90', 0):,.0f}")

    # 分位数图
    fig = go.Figure()
    p_values = ["P10", "P25", "P50", "P75", "P90"]
    p_nums = [quantiles.get(p, 0) for p in p_values]
    colors = ["#ef4444", "#f97316", "#eab308", "#22c55e", "#3b82f6"]

    fig.add_trace(go.Bar(
        x=p_values, y=p_nums,
        marker_color=colors,
        text=[f"¥{v:,.0f}" for v in p_nums],
        textposition="outside",
        name="薪资分位",
    ))

    # 如果有 offer，标记位置
    offer_eval = result.get("offer_evaluation")
    if offer_eval:
        fig.add_hline(
            y=offer_eval["offer_salary"],
            line_dash="dash", line_color="purple", line_width=2,
            annotation_text=f"你的 offer ¥{offer_eval['offer_salary']:,.0f}",
            annotation_position="top right",
        )

    # 标记预测值
    fig.add_hline(
        y=pred.get("prediction", 0),
        line_dash="dot", line_color="gray", line_width=1,
        annotation_text=f"预测值 ¥{pred.get('prediction', 0):,.0f}",
        annotation_position="bottom right",
    )

    fig.update_layout(
        title=f"薪资分位数分布 — {result['input']['city']} {result['input']['experience']} {result['input']['education']}",
        xaxis_title="分位数",
        yaxis_title="月薪 (¥)",
        height=350,
        showlegend=False,
        template="plotly_white",
    )
    st.plotly_chart(fig, use_container_width=True)

    # ── 2. 市场真实数据 ────────────────────────────────────────
    market = result.get("market_data", {})
    if market.get("sample_size", 0) > 0:
        with st.expander(f"📈 市场真实数据 ({market['sample_size']} 条样本)", expanded=True):
            m_cols = st.columns(4)
            m_cols[0].metric("真实均薪", f"¥{market.get('avg', 0):,.0f}")
            m_cols[1].metric("真实中位", f"¥{market.get('median', 0):,.0f}")
            m_cols[2].metric("样本量", f"{market.get('sample_size', 0)} 条")
            if market.get("skill_matched_sample"):
                m_cols[3].metric(
                    "技能匹配均薪",
                    f"¥{market.get('skill_matched_avg', 0):,.0f}",
                    f"{market.get('skill_matched_sample', 0)} 条匹配",
                )
            else:
                m_cols[3].metric("范围", f"¥{market.get('min', 0):,.0f}~¥{market.get('max', 0):,.0f}")

    # ── 3. Offer 评估 ─────────────────────────────────────────
    if offer_eval:
        st.markdown("### 💼 Offer 评估")
        oe_cols = st.columns(4)
        oe_cols[0].metric(
            "评级",
            f"{offer_eval['emoji']} {offer_eval['grade']}",
            offer_eval["grade_label"],
        )
        oe_cols[1].metric("市场分位", f"P{offer_eval['percentile']}")
        oe_cols[2].metric(
            "vs 预测值",
            f"{offer_eval['vs_predicted']['diff_pct']}%",
            f"{offer_eval['vs_predicted']['direction']} ¥{abs(offer_eval['vs_predicted']['diff']):,.0f}",
        )
        oe_cols[3].metric(
            "vs 市场中位",
            f"{offer_eval['vs_market']['diff_pct']}%",
            f"{offer_eval['vs_market']['direction']} ¥{abs(offer_eval['vs_market']['diff']):,.0f}",
        )

        # 行动建议
        if offer_eval["percentile"] >= 60:
            st.success(f"✅ {offer_eval['action']}")
        elif offer_eval["percentile"] >= 35:
            st.warning(f"⚠️ {offer_eval['action']}")
        else:
            st.error(f"❌ {offer_eval['action']}")

        st.info(f"💡 **谈判建议**: {offer_eval['negotiate_suggestion']}")

    # ── 4. 谈判策略 ───────────────────────────────────────────
    advice = result.get("negotiation_advice", {})
    if advice:
        st.markdown("### 💡 谈判策略")

        # 目标区间
        target = advice.get("target_range", {})
        t_cols = st.columns(4)
        t_cols[0].metric("🛑 底线 (P25)", f"¥{target.get('floor', 0):,.0f}")
        t_cols[1].metric("✅ 合理目标 (P50)", f"¥{target.get('reasonable', 0):,.0f}")
        t_cols[2].metric("🎯 理想目标 (P75)", f"¥{target.get('ideal', 0):,.0f}")
        t_cols[3].metric("🚀 冲刺目标 (P90)", f"¥{target.get('stretch', 0):,.0f}")

        # 涨幅分析
        raise_info = advice.get("raise_analysis")
        if raise_info:
            st.info(
                f"📈 **涨幅分析**: 当前 ¥{raise_info['current_salary']:,.0f} → "
                f"目标 ¥{target.get('reasonable', 0):,.0f} "
                f"(+{raise_info['target_min_raise_pct']}%) | "
                f"理想 ¥{target.get('ideal', 0):,.0f} (+{raise_info['ideal_raise_pct']}%)"
            )

        # 谈判筹码
        leverage = advice.get("leverage_points", [])
        if leverage:
            st.markdown("#### 🏆 你的谈判筹码")
            for point in leverage:
                st.markdown(f"- {point}")

        # 话术建议
        scripts = advice.get("scripts", [])
        if scripts:
            st.markdown("#### 💬 话术参考")
            for i, script in enumerate(scripts, 1):
                st.markdown(f"**话术 {i}**: {script}")

        # 风险提示
        risks = advice.get("risks", [])
        if risks:
            st.markdown("#### ⚠️ 风险提示")
            for risk in risks:
                st.markdown(f"- {risk}")

    # ── 5. 竞争力分析 ─────────────────────────────────────────
    comp = result.get("competitiveness", {})
    if comp:
        st.markdown("### 🏅 竞争力分析")

        # 技能需求
        skill_data = comp.get("skills", [])
        if skill_data:
            skill_df = pd.DataFrame(skill_data)
            skill_df["avg_salary_k"] = skill_df["avg_salary"] / 1000
            skill_df = skill_df.rename(columns={
                "skill": "技能", "demand_count": "需求量",
                "demand_pct": "占比", "avg_salary": "均薪",
                "level": "稀缺度",
            })

            fig2 = go.Figure()
            fig2.add_trace(go.Bar(
                x=skill_df["技能"], y=skill_df["需求量"],
                name="需求量",
                marker_color=skill_df["占比"].apply(
                    lambda x: "#22c55e" if x > 20 else "#eab308" if x > 10 else "#ef4444"
                ),
                text=skill_df["稀缺度"],
                textposition="outside",
                yaxis="y",
            ))
            fig2.add_trace(go.Scatter(
                x=skill_df["技能"], y=skill_df["avg_salary_k"],
                name="均薪 (K)", mode="lines+markers+text",
                text=[f"¥{v:.1f}K" for v in skill_df["avg_salary_k"]],
                textposition="top center",
                yaxis="y2",
                line=dict(color="#3b82f6", width=2),
            ))
            fig2.update_layout(
                title="技能需求量 + 薪资水平",
                yaxis=dict(title="需求量 (岗位数)"),
                yaxis2=dict(title="均薪 (K)", overlaying="y", side="right"),
                height=300,
                template="plotly_white",
            )
            st.plotly_chart(fig2, use_container_width=True)

        # 经验/学历
        ce_cols = st.columns(2)
        exp = comp.get("experience", {})
        edu = comp.get("education", {})
        ce_cols[0].metric(
            f"经验 {exp.get('level', '')}",
            f"{exp.get('demand_count', 0)} 岗",
            f"占 {exp.get('demand_pct', 0)}%",
        )
        ce_cols[1].metric(
            f"学历 {edu.get('level', '')}",
            f"{edu.get('demand_count', 0)} 岗",
            f"占 {edu.get('demand_pct', 0)}%",
        )

    # ── 6. 公司基准 ───────────────────────────────────────────
    cb = result.get("company_benchmark")
    if cb and cb.get("sample_size", 0) > 0:
        st.markdown(f"### 🏢 {cb['company']} 薪资基准")
        cb_cols = st.columns(4)
        cb_cols[0].metric("样本量", f"{cb['sample_size']} 岗")
        cb_cols[1].metric("均薪", f"¥{cb['avg']:,.0f}")
        cb_cols[2].metric("中位", f"¥{cb['median']:,.0f}")
        cb_cols[3].metric("范围", f"¥{cb['min']:,.0f}~¥{cb['max']:,.0f}")

        if cb.get("top_positions"):
            st.markdown("**Top 岗位:**")
            for pos in cb["top_positions"][:5]:
                st.markdown(
                    f"- {pos['title']} | ¥{pos['salary']:,.0f} | {pos['experience']} "
                    f"| 来源: {'真实' if pos['source'] in ('51job','job51','job51_mobile') else '预测'}"
                )

    # ── 总结 ──────────────────────────────────────────────────
    if advice.get("summary"):
        st.markdown("---")
        st.markdown(f"### 📋 **总结**: {advice['summary']}")
