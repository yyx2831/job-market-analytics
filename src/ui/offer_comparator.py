"""Offer 对比器 UI — 多 Offer 并排对比 + 总包计算器。"""

import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd

from src.analytics.offer_comparator import OfferPackage, OfferComparator


def render_offer_comparator(db_path) -> None:
    """渲染 Offer 对比器。"""
    st.subheader("📊 Offer 对比与总包计算器")
    st.caption("输入 2-3 个 Offer 详情，自动计算总包、对比排名、生成谈判脚本")

    # 初始化 session state
    if "offer_inputs" not in st.session_state:
        st.session_state["offer_inputs"] = [
            {"company": "", "title": "", "base": 0, "months": 14, "sign_on": 0, "stock": 0, "bonus": 0, "benefits": 0}
        ]

    # 当前薪资输入
    col_sal = st.columns([1, 3])
    with col_sal[0]:
        current_salary = st.number_input("当前月薪 (¥)", min_value=0, value=13000, step=1000, key="offer_current_sal")

    # Offer 输入区
    st.markdown("### 输入 Offer 详情")

    cols = st.columns([2, 2, 1, 1, 1, 1, 1, 1])
    headers = ["公司", "岗位", "月薪(K)", "月数", "签字费", "股票/年", "年终奖", "福利/年"]
    for col, h in zip(cols, headers):
        col.markdown(f"**{h}**")

    offers_data = st.session_state["offer_inputs"]

    for i, offer in enumerate(offers_data):
        cols = st.columns([2, 2, 1, 1, 1, 1, 1, 1])
        offer["company"] = cols[0].text_input("公司", value=offer["company"], key=f"offer_co_{i}", label_visibility="collapsed")
        offer["title"] = cols[1].text_input("岗位", value=offer["title"], key=f"offer_ti_{i}", label_visibility="collapsed")
        offer["base"] = cols[2].number_input("月薪", value=offer["base"], min_value=0, step=1, key=f"offer_ba_{i}", label_visibility="collapsed")
        offer["months"] = cols[3].number_input("月数", value=offer["months"], min_value=12, max_value=18, key=f"offer_mo_{i}", label_visibility="collapsed")
        offer["sign_on"] = cols[4].number_input("签字费", value=offer["sign_on"], min_value=0, step=10000, key=f"offer_so_{i}", label_visibility="collapsed")
        offer["stock"] = cols[5].number_input("股票", value=offer["stock"], min_value=0, step=10000, key=f"offer_st_{i}", label_visibility="collapsed")
        offer["bonus"] = cols[6].number_input("年终奖", value=offer["bonus"], min_value=0, step=5000, key=f"offer_bo_{i}", label_visibility="collapsed")
        offer["benefits"] = cols[7].number_input("福利", value=offer["benefits"], min_value=0, step=5000, key=f"offer_be_{i}", label_visibility="collapsed")

    # 添加/删除按钮
    btn_cols = st.columns([1, 1, 4])
    with btn_cols[0]:
        if st.button("➕ 添加 Offer", key="add_offer"):
            st.session_state["offer_inputs"].append(
                {"company": "", "title": "", "base": 0, "months": 14, "sign_on": 0, "stock": 0, "bonus": 0, "benefits": 0}
            )
            st.rerun()
    with btn_cols[1]:
        if len(st.session_state["offer_inputs"]) > 1:
            if st.button("➖ 删除最后", key="remove_offer"):
                st.session_state["offer_inputs"].pop()
                st.rerun()

    # 快速从投递追踪加载
    st.markdown("---")
    with st.expander("📥 从投递追踪加载 Offer"):
        try:
            from src.analytics.application_tracker import get_tracking_list
            tracked = get_tracking_list(str(db_path))
            offered = [t for t in tracked if t.get("status") == "offered"]
            if offered:
                for t in offered:
                    if st.button(f"加载: {t.get('title', '')} @ {t.get('company_name', '')} (¥{t.get('offer_salary', 0):,})", key=f"load_{t['job_id']}"):
                        st.session_state["offer_inputs"][-1].update({
                            "company": t.get("company_name", ""),
                            "title": t.get("title", ""),
                            "base": (t.get("offer_salary") or 0) // 1000,
                            "months": 14,
                        })
                        st.rerun()
            else:
                st.info("投递追踪中没有已 Offer 的岗位。")
        except Exception:
            st.info("投递追踪数据库未初始化。")

    # 计算对比
    valid_offers = [o for o in st.session_state["offer_inputs"] if o["company"] and o["base"] > 0]

    if len(valid_offers) < 1:
        st.info("👆 请至少输入 1 个 Offer（公司名 + 月薪）开始对比。")
        return

    # 构建 OfferPackage
    packages = []
    for o in valid_offers:
        packages.append(OfferPackage(
            company_name=o["company"],
            job_title=o["title"] or "未填",
            base_monthly=o["base"] * 1000,  # K → 元
            salary_months=o["months"],
            sign_on_bonus=o["sign_on"],
            stock_annual=o["stock"],
            bonus_estimate=o["bonus"],
            benefits_value=o["benefits"],
        ))

    comparator = OfferComparator(str(db_path))
    result = comparator.compare_offers(packages, current_salary)

    # 1. 胜出分析
    st.markdown("---")
    st.markdown("### 🏆 对比结果")
    st.success(result.winner_analysis)

    # 2. 对比表
    st.markdown("### 📋 详细对比")
    df = pd.DataFrame(result.comparison_table)
    display_cols = {
        "rank": "#",
        "company": "公司",
        "title": "岗位",
        "base_monthly": "月薪",
        "months": "月数",
        "annual_cash": "年现金",
        "stock": "股票/年",
        "sign_on": "签字费",
        "benefits": "福利/年",
        "annual_total": "年总包",
        "monthly_equiv": "等效月薪",
        "uplift_pct": "涨幅",
    }
    df_display = df.rename(columns=display_cols)[list(display_cols.values())]
    st.dataframe(df_display, use_container_width=True, hide_index=True)

    # 3. 可视化
    st.markdown("### 📊 可视化对比")

    col1, col2 = st.columns(2)

    with col1:
        # 年总包柱状图
        fig_bar = go.Figure()
        for _, row in df.iterrows():
            color = "#22C55E" if row["is_best"] else "#94A3B8"
            fig_bar.add_trace(go.Bar(
                x=[row["company"]],
                y=[row["annual_total"]],
                name=row["company"],
                marker_color=color,
                text=f"¥{row['annual_total']:,.0f}",
                textposition="outside",
            ))
        fig_bar.update_layout(
            title="年总包对比",
            yaxis_title="年总包 (¥)",
            showlegend=False,
            height=350,
        )
        st.plotly_chart(fig_bar, use_container_width=True)

    with col2:
        # 总包构成堆叠图
        fig_stack = go.Figure()
        for _, row in df.iterrows():
            fig_stack.add_trace(go.Bar(
                x=[row["company"]],
                y=[row["annual_cash"] - row["stock"] - row["benefits"]],
                name="现金" if row.name == 0 else None,
                marker_color="#3B82F6",
            ))
            fig_stack.add_trace(go.Bar(
                x=[row["company"]],
                y=[row["stock"]],
                name="股票" if row.name == 0 else None,
                marker_color="#10B981",
            ))
            fig_stack.add_trace(go.Bar(
                x=[row["company"]],
                y=[row["sign_on"] / 2],
                name="签字费(年化)" if row.name == 0 else None,
                marker_color="#F59E0B",
            ))
            fig_stack.add_trace(go.Bar(
                x=[row["company"]],
                y=[row["benefits"]],
                name="福利" if row.name == 0 else None,
                marker_color="#8B5CF6",
            ))
        fig_stack.update_layout(
            title="总包构成",
            barmode="stack",
            yaxis_title="¥",
            height=350,
        )
        st.plotly_chart(fig_stack, use_container_width=True)

    # 4. 谈判脚本
    st.markdown("### 💬 谈判脚本")
    for company, script in result.negotiation_scripts.items():
        with st.expander(f"📞 {company} 谈判建议"):
            st.text(script)

    # 5. 市场基准
    if result.market_benchmark and "error" not in result.market_benchmark:
        st.markdown("### 📈 市场基准")
        bench = result.market_benchmark
        cols = st.columns(5)
        cols[0].metric("城市", bench.get("city", "N/A"))
        cols[1].metric("样本量", f"{bench.get('sample_size', 0)} 条")
        cols[2].metric("市场均价", f"¥{bench.get('avg', 0):,.0f}")
        cols[3].metric("市场中位", f"¥{bench.get('p50', 0):,.0f}")
        cols[4].metric("市场最高", f"¥{bench.get('max', 0):,.0f}")
