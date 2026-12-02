"""面试准备工坊 — UI 渲染模块（Phase 3 体验收敛版）。

五层递进：
1. 求职雷达（3行摘要，不可滚动）
2. 推荐岗位列表（TOP10 行动卡 + 折叠表格）
3. 岗位画像（Tab 切换 5 维度）
4. 面试准备（按需展开）
5. 侧栏：投递清单 + 用户画像
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from src.analytics.interview_prep import (
    InterviewPrep,
    UserProfile,
)
from src.analytics.job_discovery import (
    JobDiscovery,
    JobScore,
    is_web_frontend,
    is_placeholder_jd,
    job_profile_card,
    salary_transparency,
    generate_inferred_jd,
    generate_enhanced_jd,
    generate_recommendation,
    generate_ai_summary,
    identify_scarce_skills,
    identify_cross_discipline_jobs,
    track_job_changes,
    assess_trust_level,
    TrustLevel,
    trust_badge_html,
    job_timing_advisor,
    company_research,
    estimate_interview_roi,
)


def render_interview_prep(db_path: str | Path, jobs_all: pd.DataFrame) -> None:
    """渲染面试准备工坊 Tab。"""
    st.subheader("🎯 面试准备工坊")

    # ── 初始化 ──
    discovery = JobDiscovery(db_path)
    prep = InterviewPrep(db_path)
    st.session_state["_discovery"] = discovery

    # 用户画像
    if "user_profile" not in st.session_state:
        st.session_state["user_profile"] = UserProfile(
            name="",
            years_of_exp="5-6年",
            current_role="前端开发工程师",
            current_salary=13000,
            skills=["JavaScript", "TypeScript", "React", "Vue", "HTML/CSS"],
            bonus_skills=["Java", "Python", "深度学习"],
        )
    user_profile = st.session_state["user_profile"]

    # 获取岗位数据（提前获取，雷达和推荐卡都需要）
    search_kw = st.session_state.get("prep_search_kw", "前端")
    search_city = "成都"
    scores, jobs_raw = discovery.discover_jobs(
        keyword=search_kw,
        city=search_city,
        user_skills=user_profile.skills,
        user_bonus_skills=user_profile.bonus_skills,
        user_experience=user_profile.years_of_exp,
        current_salary=user_profile.current_salary,
    )

    if not scores:
        st.info("未找到匹配岗位，试试其他关键词。")
        _render_profile_editor(user_profile)
        return

    overview = discovery.market_overview("成都")
    match_pool = sum(1 for s in scores if s.salary_avg >= user_profile.current_salary)

    # ══════════════════════════════════════════════════════════════
    # Layer 1: 求职雷达（3 行摘要）
    # ══════════════════════════════════════════════════════════════

    # 稀缺优势
    all_fe_jobs = [j for j in jobs_raw if is_web_frontend(j.get("title", ""), j.get("description", "") or "")]
    scarce = identify_scarce_skills(all_fe_jobs, user_profile.skills, user_profile.bonus_skills, "成都")
    scarce_high = [s for s in scarce if s.scarcity > 0.7]

    # 变化追踪
    changes = track_job_changes(db_path, "成都", 7)
    new_count = sum(1 for ch in changes if ch.change_type == "new")
    expiring_count = sum(1 for ch in changes if ch.change_type == "expiring")

    # 交叉岗识别
    cross_jobs = identify_cross_discipline_jobs(all_fe_jobs, user_profile.bonus_skills, user_profile.current_salary)
    ai_cross = [c for c in cross_jobs if c.cross_type == "ai_frontend"]
    fullstack_cross = [c for c in cross_jobs if c.cross_type == "fullstack"]

    # 四行雷达摘要
    scarce_text = f"💡 稀缺优势：{', '.join(s.skill for s in scarce_high)}" if scarce_high else "💡 你的技能组合在市场中有竞争力"
    market_text = f"📊 成都前端：{overview['total']} 岗 | P50 ¥{overview['p50']:,.0f} | 你的匹配池 {match_pool} 个"
    change_parts = []
    if new_count > 0:
        change_parts.append(f"🆕 {new_count} 新岗位")
    if expiring_count > 0:
        change_parts.append(f"⏰ {expiring_count} 即将过期")
    change_text = "📡 本周：" + " | ".join(change_parts) if change_parts else "📡 本周无显著变化"
    cross_parts = []
    if ai_cross:
        cross_parts.append(f"🤖 {len(ai_cross)} 个 AI+前端")
    if fullstack_cross:
        cross_parts.append(f"🔄 {len(fullstack_cross)} 个全栈")
    cross_text = "⚡ 战略机会：" + " | ".join(cross_parts) if cross_parts else ""

    st.markdown(
        f"""<div style='background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 14px 20px; border-radius: 10px; margin-bottom: 16px;'>
        <div style='color: #ffffff; font-size: 0.95em; font-weight: 600; margin-bottom: 6px;'>{scarce_text}</div>
        <div style='color: #e8e8f0; font-size: 0.88em; margin-bottom: 4px;'>{market_text}</div>
        <div style='color: #d0d0e0; font-size: 0.82em;'>{change_text}</div>
        {f"<div style='color: #ffe082; font-size: 0.85em; margin-top: 4px; font-weight: 600;'>{cross_text}</div>" if cross_text else ""}
        <div style='color: #e8e8f0; font-size: 0.82em; margin-top: 4px;'>数据可信度：{trust_text}</div>
        </div>""",
        unsafe_allow_html=True,
    )

    # 搜索栏（紧凑）
    col_s1, col_s2 = st.columns([4, 1])
    with col_s1:
        new_kw = st.text_input(
            "搜索",
            value=search_kw,
            placeholder="岗位/公司名...",
            key="prep_search_input",
            label_visibility="collapsed",
        )
    with col_s2:
        if st.button("🔍 搜索", key="prep_search_btn", use_container_width=True):
            st.session_state["prep_search_kw"] = new_kw
            st.rerun()

    # ══════════════════════════════════════════════════════════════
    # Layer 2: 推荐岗位列表（TOP10 行动卡）
    # ══════════════════════════════════════════════════════════════

    # ── 两圈筛选 + 可信度排序 ──
    # 会做的（匹配≥50%）∩ 薪资满意的（≥当前薪资），可信度作为排序权重
    intersect_scores = []
    for s in scores:
        is_salary_ok = s.salary_avg >= user_profile.current_salary
        is_match_ok = s.skill_match >= 0.5
        if is_salary_ok and is_match_ok:
            intersect_scores.append(s)

    # 筛选开关
    col_f1, col_f2 = st.columns([3, 1])
    with col_f1:
        show_intersect_only = st.checkbox(
            f"🎯 只看好岗位（匹配≥50% + ≥¥{user_profile.current_salary:,}）— {len(intersect_scores)} 条",
            value=True,
            key="prep_intersect_filter",
        )
    with col_f2:
        if st.button("🔄 刷新", key="prep_refresh_btn", use_container_width=True):
            st.rerun()

    display_scores = intersect_scores if show_intersect_only else scores
    if not display_scores:
        if show_intersect_only:
            st.warning(f"筛选池为空（{len(intersect_scores)} 条），试试取消筛选查看全部 {len(scores)} 条")
        display_scores = scores

    st.markdown(f"### 🏆 值得投的岗位（TOP {min(10, len(display_scores))}）")

    top_n = min(10, len(display_scores))
    for i, s in enumerate(display_scores[:top_n]):
        job = next((j for j in jobs_raw if j.get("id") == s.job_id), {})
        rec = generate_recommendation(
            s, job, user_profile.skills, user_profile.bonus_skills,
            user_profile.current_salary, "成都"
        )

        rec_color = {"strong": "#10b981", "worth": "#3b82f6", "watch": "#f59e0b", "skip": "#ef4444"}.get(rec.level, "#666")
        src_emoji = "🟢" if s.salary_source == "real" else "🟡" if s.salary_source == "predicted" else "🔴"
        bt_emoji = "🏢" if s.is_big_tech else ""
        ai_emoji = "🤖" if s.has_ai_component else ""
        jd_len = len(job.get("description", "") or "")
        jd_tag = "✅有JD" if jd_len > 80 and not is_placeholder_jd(job.get("description", "") or "") else ("⚠️占位符" if is_placeholder_jd(job.get("description", "") or "") else "❌无JD")

        # 交叉岗标签
        cross_match = next((c for c in cross_jobs if c.job_id == s.job_id), None)
        cross_tag = f" | {cross_match.cross_label}" if cross_match else ""

        # 行动卡
        st.markdown(
            f"""<div style='background: #f8f9fb; border-left: 4px solid {rec_color};
            padding: 12px 16px; border-radius: 8px; margin: 6px 0;'>
            <div style='display: flex; justify-content: space-between; align-items: center;'>
                <div>
                    <span style='font-weight: 700; color: #1a1a2e; font-size: 1em;'>#{i+1} {bt_emoji}{ai_emoji} {s.title[:28]}</span>
                    <span style='color: #666; font-size: 0.85em; margin-left: 8px;'>@ {s.company_name[:14]}</span>
                </div>
                <div style='text-align: right;'>
                    <span style='color: {rec_color}; font-weight: 600; font-size: 0.9em;'>{rec.label}</span>
                </div>
            </div>
            <div style='color: #444; font-size: 0.85em; margin: 4px 0;'>
                {src_emoji} ¥{s.salary_avg:,.0f} · 匹配 {s.skill_match:.0%} · {s.total_score:.0f}分 · {jd_tag}{cross_tag}
            </div>
            <div style='color: #666; font-size: 0.82em;'>{rec.conclusion}</div>
            {f"<div style='color: #888; font-size: 0.78em; margin-top: 4px;'>{generate_ai_summary(job, user_profile.skills, user_profile.bonus_skills, user_profile.current_salary).split(chr(10))[2]}</div>" if cross_match else ""}
            </div>""",
            unsafe_allow_html=True,
        )

        # 按钮行
        col1, col2, col3 = st.columns([1, 1, 1])
        with col1:
            if st.button("📊 查看画像", key=f"card_view_{s.job_id}", use_container_width=True):
                st.session_state["prep_selected_id"] = s.job_id
                st.rerun()
        with col2:
            if st.button("🚀 面试准备", key=f"card_prep_{s.job_id}", use_container_width=True):
                st.session_state["prep_selected_id"] = s.job_id
                st.session_state["prep_auto_analysis"] = True
                st.rerun()
        with col3:
            if st.button("📋 加入清单", key=f"card_add_{s.job_id}", use_container_width=True):
                from src.analytics.application_tracker import add_to_tracking, get_job_status
                existing = get_job_status(db_path, s.job_id)
                if not existing:
                    add_to_tracking(db_path, s.job_id, "interested")
                    st.toast(f"已加入清单: {s.title[:20]}", icon="📋")
                else:
                    from src.analytics.application_tracker import remove_from_tracking
                    remove_from_tracking(db_path, s.job_id)
                    st.toast("已移出清单", icon="🗑️")

    # 折叠的全量表格
    with st.expander(f"查看全部 {len(scores)} 个岗位（点击展开表格）", expanded=False):
        df_table = _build_job_table_df(scores, jobs_raw)
        event = st.dataframe(
            df_table,
            column_config={
                "排名": st.column_config.NumberColumn("排名", width="small"),
                "ID": st.column_config.NumberColumn("ID", width="small"),
                "岗位": st.column_config.TextColumn("岗位", width="medium"),
                "公司": st.column_config.TextColumn("公司", width="small"),
                "薪资": st.column_config.TextColumn("薪资", width="small"),
                "薪资来源": st.column_config.TextColumn("来源", width="small"),
                "匹配度": st.column_config.NumberColumn("匹配", format="%.0f%%", width="small"),
                "总分": st.column_config.NumberColumn("总分", format="%.1f", width="small"),
                "经验": st.column_config.TextColumn("经验", width="small"),
                "学历": st.column_config.TextColumn("学历", width="small"),
                "区域": st.column_config.TextColumn("区域", width="small"),
                "JD": st.column_config.TextColumn("JD", width="small"),
            },
            use_container_width=True,
            hide_index=True,
            on_select="rerun",
            selection_mode="multi-row",
            key="prep_job_table",
        )
        selected_rows = event.selection.rows
        if len(selected_rows) == 1:
            selected_ids = [int(df_table.iloc[i]["ID"]) for i in selected_rows]
            st.session_state["prep_selected_id"] = selected_ids[0]
            st.rerun()
        elif len(selected_rows) >= 2:
            # 多选模式：横向对比
            selected_ids = [int(df_table.iloc[i]["ID"]) for i in selected_rows]
            st.session_state["prep_compare_ids"] = selected_ids
            st.rerun()

    # ══════════════════════════════════════════════════════════════
    # Layer 2.5: 多选横向对比
    # ══════════════════════════════════════════════════════════════

    compare_ids = st.session_state.get("prep_compare_ids")
    if compare_ids and len(compare_ids) >= 2:
        st.markdown("---")
        st.markdown(f"### ⚖️ 岗位对比（{len(compare_ids)} 个）")
        _render_compare_cards(compare_ids, scores, jobs_raw, discovery, user_profile, search_city)
        if st.button("✖️ 关闭对比", key="compare_close"):
            st.session_state.pop("prep_compare_ids", None)
            st.rerun()

    # ══════════════════════════════════════════════════════════════
    # Layer 3: 岗位画像（Tab 切换 5 维度）
    # ══════════════════════════════════════════════════════════════

    selected_id = st.session_state.get("prep_selected_id")
    if selected_id:
        job = discovery.get_job_detail(int(selected_id))
        if job:
            score = next((s for s in scores if s.job_id == int(selected_id)), None)
            sal_info = salary_transparency(job, jobs_raw, search_city)
            card = job_profile_card(job, score=score, salary_info=sal_info)
            rec = generate_recommendation(
                score, job, user_profile.skills, user_profile.bonus_skills,
                user_profile.current_salary, "成都"
            )

            rec_color = {"strong": "#10b981", "worth": "#3b82f6", "watch": "#f59e0b", "skip": "#ef4444"}.get(rec.level, "#666")

            st.markdown("---")
            st.markdown(f"### 📊 {card['title']} @ {card['company']}")

            # 投/不投建议横幅
            st.markdown(
                f"""<div style='background: {rec_color}11; border-left: 4px solid {rec_color};
                padding: 10px 16px; border-radius: 8px; margin: 8px 0 16px;'>
                <div style='font-weight: 700; color: {rec_color}; font-size: 1em;'>{rec.label}</div>
                <div style='color: #333; font-size: 0.9em; margin: 4px 0;'>{rec.conclusion}</div>
                <div style='color: #666; font-size: 0.8em;'>{" · ".join(rec.reasons)}{
                    f" · ⚠️ {' · '.join(rec.risks)}" if rec.risks else ""
                }</div>
                </div>""",
                unsafe_allow_html=True,
            )

            # AI 岗位摘要
            ai_summary = generate_ai_summary(job, user_profile.skills, user_profile.bonus_skills, user_profile.current_salary)
            st.info(ai_summary)

            # Tab 切换 5 维度
            tab1, tab2, tab3, tab4, tab5 = st.tabs(["💰 薪资透视", "📐 技能矩阵", "🏢 公司", "📝 JD", "📅 新鲜度"])

            with tab1:
                _render_salary_tab(card, score, sal_info, job, user_profile, db_path)

            with tab2:
                _render_skills_tab(score, scarce_high, job, user_profile, jobs_raw)

            with tab3:
                _render_company_tab(card, job, discovery, search_city)

            with tab4:
                _render_jd_tab(job, card, discovery)

            with tab5:
                _render_freshness_tab(job, db_path=str(discovery.db_path), city=search_city)

            # 行动按钮
            st.markdown("---")
            col1, col2, col3 = st.columns([1, 1, 1])
            with col1:
                if st.button("🚀 开始面试准备", key="profile_prep_btn", type="primary", use_container_width=True):
                    st.session_state["prep_auto_analysis"] = True
                    st.rerun()
            with col2:
                from src.analytics.application_tracker import add_to_tracking, get_job_status, remove_from_tracking
                existing = get_job_status(db_path, selected_id)
                in_cart = existing is not None
                if st.button("✅ 已在清单" if in_cart else "📋 加入清单", key="profile_add_btn", use_container_width=True):
                    if not in_cart:
                        add_to_tracking(db_path, selected_id, "interested")
                        st.toast("已加入清单", icon="📋")
                    else:
                        remove_from_tracking(db_path, selected_id)
                        st.toast("已移出清单", icon="🗑️")
                        st.rerun()
                        st.toast("已移出清单", icon="🗑️")
                    st.rerun()
            with col3:
                if st.button("🔄 换一个岗位", key="profile_clear_btn", use_container_width=True):
                    st.session_state.pop("prep_selected_id", None)
                    st.session_state.pop("prep_auto_analysis", None)
                    for k in list(st.session_state.keys()):
                        if k.startswith("prep_result_"):
                            st.session_state.pop(k, None)
                    st.rerun()

            # 面试 ROI 面板
            _render_roi_panel(score, job, user_profile, search_city)

    # ══════════════════════════════════════════════════════════════
    # Layer 4: 面试准备（按需展开）
    # ══════════════════════════════════════════════════════════════

    if selected_id and st.session_state.get("prep_auto_analysis"):
        job = discovery.get_job_detail(int(selected_id))
        if job:
            result_key = f"prep_result_1_{selected_id}"
            has_result = result_key in st.session_state

            if not has_result:
                _run_single_analysis(prep, {"job": job}, user_profile, result_key)
                st.rerun()

            result = st.session_state.get(result_key)
            if result:
                _render_single_result(result, user_profile, result_key)

            # 面试复盘
            _render_review_panel(db_path, int(selected_id))

    # ══════════════════════════════════════════════════════════════
    # 侧栏：投递清单 + 用户画像
    # ══════════════════════════════════════════════════════════════

    _render_sidebar_cart(scores, jobs_raw, user_profile, db_path)
    _render_profile_editor(user_profile)


# ══════════════════════════════════════════════════════════════
# 面试 ROI 面板
# ══════════════════════════════════════════════════════════════

def _render_roi_panel(score: JobScore | None, job: dict, user_profile, city: str) -> None:
    """渲染面试 ROI 面板。"""
    if not score or not job:
        return

    roi = estimate_interview_roi(
        score, job, user_profile.skills, user_profile.bonus_skills,
        user_profile.current_salary, city
    )

    # ROI 颜色映射
    roi_colors = {
        "🟢 高 ROI": ("#d4edda", "#155724", "#28a745"),
        "🔵 中等 ROI": ("#d1ecf1", "#0c5460", "#17a2b8"),
        "🟡 低 ROI": ("#fff3cd", "#856404", "#ffc107"),
        "🔴 负 ROI": ("#f8d7da", "#721c24", "#dc3545"),
    }
    bg, text, border = roi_colors.get(roi.roi_label, ("#f0f0f0", "#333", "#ccc"))

    st.markdown(f"""
    <div style="background: {bg}; border-left: 4px solid {border}; border-radius: 8px;
         padding: 12px 16px; margin: 12px 0;">
        <div style="font-size: 16px; font-weight: 700; color: {text};">
            💰 面试 ROI：{roi.roi_label}
        </div>
        <div style="font-size: 13px; color: {text}; margin-top: 4px;">{roi.recommendation}</div>
    </div>
    """, unsafe_allow_html=True)

    # 三列 KPI
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("投入时间", f"{roi.total_hours:.0f}h", help=f"技能补齐 {roi.skill_gap_hours:.0f}h + 面试准备 {roi.prep_hours:.0f}h")
    with col2:
        uplift_text = f"+¥{roi.salary_uplift:,.0f}/年" if roi.salary_uplift > 0 else "¥0"
        st.metric("期望年薪涨幅", uplift_text, help=f"月薪涨幅 ¥{(roi.salary_uplift/12):,.0f} × 12")
    with col3:
        st.metric("Offer 概率", f"{roi.offer_probability:.0%}", help="基于匹配度、技能差距、岗位竞争度综合评估")

    # 技能差距明细
    if roi.skill_gap_detail:
        st.markdown("**📊 技能差距与补齐建议：**")
        for d in roi.skill_gap_detail:
            st.markdown(f"- {d['priority']} **{d['skill']}** — {d['advice']}")

    # 投入产出比
    hourly_cost = max(50, user_profile.current_salary / 22 / 8)
    total_cost = roi.total_hours * hourly_cost
    st.caption(f"💡 总投入 ≈ {roi.total_hours:.0f}h × ¥{hourly_cost:.0f}/h = ¥{total_cost:,.0f} | "
               f"期望收益 = ¥{roi.salary_uplift:,.0f} × {roi.offer_probability:.0%} = ¥{roi.expected_value:,.0f} | "
               f"ROI = {roi.roi_ratio:.1f}x")


# ══════════════════════════════════════════════════════════════
# 多岗位横向对比
# ══════════════════════════════════════════════════════════════

def _render_compare_cards(job_ids: list, scores: list, jobs_raw: list, discovery, user_profile, city: str) -> None:
    """多岗位横向对比（3.0 升级版：雷达图+可信度+投递时机+智能结论）。"""
    import plotly.graph_objects as go

    items = []
    for jid in job_ids[:3]:  # 最多 3 个
        job = next((j for j in jobs_raw if j.get("id") == jid), {})
        score = next((s for s in scores if s.job_id == jid), None)
        if not score or not job:
            continue
        rec = generate_recommendation(
            score, job, user_profile.skills, user_profile.bonus_skills,
            user_profile.current_salary, city
        )
        sal_info = salary_transparency(job, jobs_raw, city)
        card = job_profile_card(job, score=score, salary_info=sal_info)
        trust = assess_trust_level(job)
        timing = job_timing_advisor(job, jobs_raw, city)
        comp = company_research(job.get("company_name", ""), jobs_raw, city)
        items.append({"score": score, "job": job, "rec": rec, "card": card, "trust": trust, "timing": timing, "comp": comp})

    if not items:
        st.info("无法获取岗位信息。")
        return

    n = len(items)
    col_headers = [f"{it['score'].title[:15]}\n@ {it['score'].company_name[:8]}" for it in items]

    # ── 1. 雷达图：5 维评分可视化 ──
    st.markdown("#### 📊 综合评分雷达图")
    radar_dims = ["技能匹配", "薪资提升", "成长空间", "可达性", "数据质量"]
    colors = ["#2ecc71", "#3498db", "#e74c3c"]
    fig = go.Figure()
    for i, it in enumerate(items):
        s = it["score"]
        values = [s.skill_match * 100, s.salary_uplift * 100, s.growth_potential * 100,
                  s.accessibility * 100, s.data_quality * 100]
        fig.add_trace(go.Scatterpolar(
            r=values + [values[0]],
            theta=radar_dims + [radar_dims[0]],
            fill="toself",
            name=f"岗位{i+1}: {it['score'].title[:12]}",
            line=dict(color=colors[i % 3], width=2),
            fillcolor=f"rgba{tuple(list(__import__('matplotlib').colors.to_rgb(colors[i % 3])) + [0.15])}",
        ))
    fig.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
        showlegend=True, height=350, margin=dict(l=40, r=40, t=30, b=30),
    )
    st.plotly_chart(fig, use_container_width=True)

    # ── 2. 详细对比表（15+ 维度） ──
    st.markdown("#### 📋 详细对比")
    rows_data = [
        ("薪资", [f"¥{it['score'].salary_avg:,.0f}" for it in items]),
        ("薪资来源", [it["score"].salary_source for it in items]),
        ("可信度", [f"{it['trust'].value}" for it in items]),
        ("经验", [it["card"].get("experience", "-") for it in items]),
        ("学历", [it["card"].get("education", "-") for it in items]),
        ("行业", [it["card"].get("industry", "-") for it in items]),
        ("公司规模", [it["card"].get("company_size", "-") for it in items]),
        ("融资阶段", [it["card"].get("financing_stage", "-") for it in items]),
        ("公司类型", [it["comp"].company_type if it["comp"] else "-" for it in items]),
        ("投递紧迫度", [it["timing"].urgency if it["timing"] else "-" for it in items]),
        ("总分", [f"{it['score'].total_score:.0f}" for it in items]),
        ("匹配度", [f"{it['score'].skill_match:.0%}" for it in items]),
        ("薪资涨幅", [f"+{it['score'].salary_uplift:.0%}" for it in items]),
        ("推荐", [it["rec"].label for it in items]),
        ("JD", ["✅" if len(it["job"].get("description", "") or "") > 80 and not is_placeholder_jd(it["job"].get("description", "") or "") else "⚠️" for it in items]),
    ]
    compare_data = {"维度": [r[0] for r in rows_data]}
    for i, h in enumerate(col_headers):
        compare_data[h] = [r[1][i] for r in rows_data]
    st.dataframe(pd.DataFrame(compare_data), use_container_width=True, hide_index=True)

    # ── 3. 技能对比矩阵（区分掌握/缺失/加分） ──
    st.markdown("#### 🔧 技能对比矩阵")
    all_skills = set()
    for it in items:
        all_skills.update(it["score"].matched_skills)
        all_skills.update(it["score"].missing_skills)
    if all_skills:
        skill_rows = []
        user_all = set(user_profile.skills + user_profile.bonus_skills)
        for sk in sorted(all_skills):
            row = {"技能": sk}
            for i, it in enumerate(items):
                if sk in it["score"].matched_skills:
                    row[f"岗位{i+1}"] = "✅ 要求" if sk in user_all else "✅"
                elif sk in it["score"].missing_skills:
                    row[f"岗位{i+1}"] = "❌ 缺失"
                else:
                    row[f"岗位{i+1}"] = "—"
            skill_rows.append(row)
        st.dataframe(pd.DataFrame(skill_rows), use_container_width=True, hide_index=True)

    # ── 4. 公司背调对比 ──
    st.markdown("#### 🏢 公司对比")
    comp_rows = []
    for i, it in enumerate(items):
        c = it["comp"]
        if not c:
            comp_rows.append({"维度": f"岗位{i+1}", "公司": it["job"].get("company_name", "-"), "类型": "-", "全库岗位": "-", "同城在招": "-", "均薪": "-", "风险": "-"})
            continue
        comp_rows.append({
            "维度": f"岗位{i+1}",
            "公司": it["job"].get("company_name", "-")[:15],
            "类型": c.company_type or "-",
            "全库岗位": c.total_jobs,
            "同城在招": c.city_jobs,
            "均薪": f"¥{c.avg_salary:,.0f}" if c.avg_salary else "-",
            "风险": ", ".join(c.risks[:2]) if c.risks else "无",
        })
    st.dataframe(pd.DataFrame(comp_rows), use_container_width=True, hide_index=True)

    # ── 5. 智能结论：推荐排序 + 高亮 ──
    st.markdown("#### 🎯 智能结论")
    ranked = sorted(enumerate(items), key=lambda x: -x[1]["score"].total_score)
    best_idx, best_item = ranked[0]
    best_rec = best_item["rec"]

    # 最推荐岗位高亮
    gold_bg = "linear-gradient(135deg, #fff9e6, #fff3cd)"
    st.markdown(f"""
    <div style="background: {gold_bg}; border-left: 4px solid #f0ad4e; border-radius: 8px;
         padding: 12px 16px; margin: 8px 0;">
        <div style="font-size: 16px; font-weight: 700; color: #856404;">
            🏆 最推荐：岗位{best_idx+1} — {best_item['score'].title[:25]} @ {best_item['score'].company_name[:12]}
        </div>
        <div style="font-size: 13px; color: #666; margin-top: 4px;">
            {best_rec.label} | 总分 {best_item['score'].total_score:.0f} | 薪资 ¥{best_item['score'].salary_avg:,.0f} | 匹配度 {best_item['score'].skill_match:.0%}
        </div>
        <div style="font-size: 13px; color: #444; margin-top: 6px;">{best_rec.conclusion}</div>
    </div>
    """, unsafe_allow_html=True)

    # 各岗位一句话结论
    for idx, it in enumerate(items):
        rec = it["rec"]
        trust_emoji = {TrustLevel.GOLD: "🥇", TrustLevel.SILVER: "🥈", TrustLevel.BRONZE: "🥉", TrustLevel.NONE: "⚪"}.get(it["trust"], "")
        timing_emoji = {"🔥尽快投递": "🔥", "✅正常投递": "✅", "💤可观望": "💤", "⏰即将截止": "⏰"}.get(it["timing"].urgency if it["timing"] else "", "")
        st.markdown(f"**岗位{idx+1}** {trust_emoji} {timing_emoji}: {rec.label} — {rec.conclusion}")


# ══════════════════════════════════════════════════════════════
# Tab 渲染组件
# ══════════════════════════════════════════════════════════════

def _render_salary_tab(card: dict, score: JobScore | None, sal_info, job: dict = None, user_profile=None, db_path: str = None) -> None:
    """薪资透视 Tab + 谈判建议。"""
    sal_text = card.get("salary_text", "")
    sal_label = card.get("salary_source_label", "")

    st.markdown(f"**{sal_label}** {sal_text}")

    if card.get("market_p50"):
        col1, col2, col3 = st.columns(3)
        col1.metric("市场 P10", f"¥{card.get('market_p10', 0):,.0f}")
        col2.metric("市场 P50", f"¥{card['market_p50']:,.0f}")
        col3.metric("市场 P90", f"¥{card['market_p90']:,.0f}")

    if card.get("company_history_avg"):
        st.info(f"🏢 同公司历史均薪：¥{card['company_history_avg']:,.0f}")

    if score and score.salary_uplift > 0:
        old_sal = score.salary_avg / (1 + score.salary_uplift)
        st.success(f"📈 较当前薪资 +{score.salary_uplift:.0%}（¥{old_sal:,.0f} → ¥{score.salary_avg:,.0f}）")
    elif score and score.salary_uplift < 0:
        old_sal = score.salary_avg / (1 + score.salary_uplift) if score.salary_uplift != -1 else 0
        st.warning(f"📉 较当前薪资 {score.salary_uplift:.0%}（¥{old_sal:,.0f} → ¥{score.salary_avg:,.0f}）")

    if card.get("salary_advice"):
        st.markdown(f"💡 **谈薪建议**：{card['salary_advice']}")

    # ── 薪资谈判助手 ──
    if job and user_profile and db_path:
        st.markdown("---")
        st.markdown("#### 🤝 薪资谈判建议")

        salary_avg = job.get("salary_avg", 0) or 0
        current_sal = user_profile.current_salary

        if salary_avg > 0:
            target_min = max(current_sal, int(salary_avg * 0.85))
            target_reasonable = int(salary_avg * 0.95)
            target_ideal = int(salary_avg * 1.05)
            target_stretch = int(salary_avg * 1.15)

            col1, col2, col3, col4 = st.columns(4)
            col1.metric("底线", f"¥{target_min:,}", help="不低于当前薪资或岗位薪资85%")
            col2.metric("合理", f"¥{target_reasonable:,}", help="岗位薪资95%")
            col3.metric("理想", f"¥{target_ideal:,}", help="岗位薪资105%")
            col4.metric("冲刺", f"¥{target_stretch:,}", help="岗位薪资115%")

            if current_sal > 0:
                uplift_pct = (salary_avg - current_sal) / current_sal * 100
                if uplift_pct > 30:
                    st.success(f"💰 该岗位较你当前薪资 +{uplift_pct:.0f}%，谈判空间大，建议从理想目标开始谈")
                elif uplift_pct > 10:
                    st.info(f"💰 该岗位较你当前薪资 +{uplift_pct:.0f}%，正常涨幅范围，从合理目标开始")
                elif uplift_pct > 0:
                    st.warning(f"💰 该岗位较你当前薪资 +{uplift_pct:.0f}%，涨幅较小，关注其他福利")
                else:
                    st.error(f"💰 该岗位较你当前薪资 {uplift_pct:.0f}%，可能低于现状，谨慎考虑")

        st.markdown("**🎯 你的谈判筹码：**")
        chips = []
        if user_profile.bonus_skills:
            scarce_text = "、".join(user_profile.bonus_skills[:3])
            chips.append(f"稀缺技能组合（{scarce_text}）— 成都市场稀缺")
        if score and score.skill_match > 0.7:
            chips.append(f"技能匹配度 {score.skill_match:.0%}，岗位适配度高")
        if "5" in str(getattr(user_profile, "years_of_exp", "")):
            chips.append("5+ 年经验，可直接上手")
        company_name = job.get("company_name", "")
        if company_name and any(kw in company_name for kw in ["字节", "腾讯", "阿里", "美团", "百度"]):
            chips.append("大厂平台背书，面试表现好可谈更高")
        if not chips:
            chips.append("积极态度和学习能力")
        for chip in chips:
            st.markdown(f"  - {chip}")

        with st.expander("💬 谈判话术参考", expanded=False):
            st.markdown("**问期望薪资时：**")
            st.markdown(f"> 基于我的技能匹配度和市场调研，我的期望是 ¥{target_ideal:,} 左右。"
                        f"我相信我的{'、'.join(user_profile.bonus_skills[:2])}背景能为团队带来额外价值。")
            st.markdown("**对方说预算不够时：**")
            st.markdown("> 我理解预算有限。如果月薪方面有空间，我希望了解整体 package——"
                        "年终奖、股票、签字费等。我对这个岗位很感兴趣，希望找到双方都满意的方案。")
            st.markdown("**最后确认时：**")
            st.markdown("> 感谢这个 offer。我需要 1-2 天时间综合考虑。"
                        "请问薪资结构是怎样的？试用期比例和时长呢？")


def _render_skills_tab(score: JobScore | None, scarce_high: list, job: dict | None = None, user_profile=None, jobs_raw: list | None = None) -> None:
    """技能矩阵 Tab + 简历-JD 热力图。"""
    if not score:
        st.info("无评分数据。")
        return

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**✅ 匹配技能**")
        if score.matched_skills:
            for s in score.matched_skills:
                st.markdown(f"  - {s}")
        else:
            st.markdown("  （无）")

    with col2:
        st.markdown("**❌ 差距技能**")
        if score.missing_skills:
            for s in score.missing_skills:
                st.markdown(f"  - {s}")
        else:
            st.markdown("  （无差距）")

    if scarce_high:
        st.markdown("---")
        st.markdown("**🌟 你的稀缺优势**")
        for s in scarce_high:
            st.markdown(f"  - **{s.skill}** — 稀缺度 {s.scarcity:.0%}（市场 {s.market_count}/{s.market_total}）")

    # ── 简历-JD 热力图 ──
    if job is not None:
        st.markdown("---")
        st.markdown("#### 🔥 简历-JD 匹配热力图")
        jd_text = job.get("description", "") or ""
        if len(jd_text.strip()) < 20:
            # 尝试增强 JD
            from src.analytics.job_discovery import generate_enhanced_jd
            jd_text = generate_enhanced_jd(job, jobs_raw or [])
            st.caption("ℹ️ 原始 JD 不足，以下基于 AI 推断画像分析。")

        # 简历输入：默认用 user_profile 生成摘要
        default_resume = ""
        if user_profile:
            default_resume = f"{user_profile.years_of_exp} {user_profile.current_role}经验，"
            default_resume += f"熟练使用 {', '.join(user_profile.skills[:5])}。"
            if user_profile.bonus_skills:
                default_resume += f"自学 {', '.join(user_profile.bonus_skills)}。"
            default_resume += f"当前薪资 {user_profile.current_salary}元。"

        resume_input = st.text_area(
            "粘贴你的简历文本（或使用默认画像）",
            value=default_resume,
            height=150,
            key="heatmap_resume_input",
        )

        if st.button("🔥 生成热力图", key="heatmap_gen_btn"):
            from src.analytics.resume_heatmap import ResumeHeatmapEngine, build_heatmap_matrix
            import plotly.graph_objects as go

            engine = ResumeHeatmapEngine()
            result = engine.analyze(resume_input, jd_text)

            # 匹配度分数
            score_color = "🟢" if result.match_score >= 0.7 else "🟡" if result.match_score >= 0.4 else "🔴"
            st.markdown(f"### {score_color} 匹配度: {result.match_score:.0%}")

            # 三列汇总
            m1, m2, m3 = st.columns(3)
            with m1:
                st.metric("✅ 已匹配", len(result.matched))
            with m2:
                st.metric("💎 额外优势", len(result.partial))
            with m3:
                st.metric("❌ 缺失", len(result.missing))

            # 热力图可视化
            if result.heatmap:
                skills, categories, matrix = build_heatmap_matrix(result.heatmap)
                if skills:
                    fig = go.Figure(data=go.Heatmap(
                        z=matrix,
                        x=["简历掌握", "JD 要求"],
                        y=skills,
                        colorscale=[[0, "#fee2e2"], [0.5, "#fef3c7"], [1, "#d1fae5"]],
                        showscale=False,
                        hovertemplate="%{y}: 简历=%{x}  级别=%{z}<extra></extra>",
                    ))
                    fig.update_layout(
                        height=max(300, len(skills) * 28),
                        margin=dict(l=0, r=0, t=10, b=0),
                        yaxis=dict(tickfont=dict(size=12)),
                        xaxis=dict(tickfont=dict(size=12)),
                    )
                    st.plotly_chart(fig, use_container_width=True, key="heatmap_plot")

            # 缺失技能建议
            if result.missing_with_advice:
                st.markdown("**📝 缺失技能补救建议**")
                for item in result.missing_with_advice:
                    level_badge = "🔴" if item["level"] == "核心要求" else "🟡"
                    st.markdown(f"  - {level_badge} **{item['skill']}** ({item['level']}): {item['advice']}")

            # 优化建议
            if result.suggestions:
                with st.expander("💡 简历优化建议", expanded=False):
                    for s in result.suggestions:
                        st.markdown(f"  - {s}")

            # 分类得分
            if result.category_scores:
                st.markdown("**📊 分类匹配度**")
                cats = list(result.category_scores.keys())
                vals = [result.category_scores[c] for c in cats]
                cat_fig = go.Figure(data=go.Bar(
                    x=vals,
                    y=cats,
                    orientation="h",
                    marker_color=["#10b981" if v >= 0.7 else "#f59e0b" if v >= 0.4 else "#ef4444" for v in vals],
                    text=[f"{v:.0%}" for v in vals],
                    textposition="outside",
                ))
                cat_fig.update_layout(
                    height=max(200, len(cats) * 35),
                    margin=dict(l=0, r=60, t=10, b=0),
                    xaxis=dict(range=[0, 1.1], tickformat=".0%"),
                    yaxis=dict(tickfont=dict(size=12)),
                )
                st.plotly_chart(cat_fig, use_container_width=True, key="category_scores_plot")


def _render_company_tab(card: dict, job: dict, discovery: JobDiscovery, city: str) -> None:
    """公司背调 Tab。"""
    from src.analytics.job_discovery import company_research, CompanyResearch

    company = job.get("company_name", "")
    if not company:
        st.info("无公司信息。")
        return

    # 执行背调
    research = company_research(company, db_path=discovery.db_path, city=city)

    # ── 公司类型标签 ──
    tag_html = " ".join(
        f'<span style="background:#e0e7ff;color:#3730a3;padding:2px 10px;border-radius:12px;font-size:0.8em;margin:2px;">{t}</span>'
        for t in research.tags
    )
    if tag_html:
        st.markdown(f'<div style="margin:8px 0;">{tag_html}</div>', unsafe_allow_html=True)

    # ── 基本信息息 ──
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("全库岗位数", research.total_jobs)
    with col2:
        st.metric(f"{city}在招", research.city_jobs)
    with col3:
        st.metric("均薪", f"¥{research.avg_salary:,.0f}" if research.avg_salary else "-")

    # ── 详细信息 ──
    info_items = []
    if research.financing_stage:
        info_items.append(f"**融资阶段**：{research.financing_stage}")
    if research.company_size:
        info_items.append(f"**公司规模**：{research.company_size}")
    if research.industry:
        info_items.append(f"**所属行业**：{research.industry}")
    if research.salary_range:
        info_items.append(f"**薪资范围**：{research.salary_range}")
    if research.first_seen and research.latest_seen:
        info_items.append(f"**招聘周期**：{research.first_seen} 至 {research.latest_seen}")

    if info_items:
        with st.expander("📋 详细信息", expanded=True):
            for item in info_items:
                st.markdown(item)

    # ── 亮点 ──
    if research.highlights:
        st.markdown("**✅ 亮点**")
        for h in research.highlights:
            st.markdown(f"  - {h}")

    # ── 风险提示 ──
    if research.risks:
        st.markdown("**⚠️ 风险提示**")
        for r in research.risks:
            st.markdown(f"  - ⚠️ {r}")

    # ── 同公司在招岗位 ──
    if research.same_company_positions:
        st.markdown("---")
        st.markdown(f"**📌 {company} 在 {city} 的其他在招岗位**")
        for pos in research.same_company_positions:
            sal = pos.get("salary_text") or f"¥{pos.get('salary_avg', 0):,.0f}"
            st.markdown(f"  - [{pos['source']}] {pos['title']} | {sal} | {pos.get('publish_time', '-')}")


def _render_jd_tab(job: dict, card: dict, discovery: JobDiscovery | None = None) -> None:
    """JD 评估 Tab。"""
    jd_text = job.get("description", "") or ""
    jd_len = len(jd_text)

    if jd_len < 20:
        st.warning("该岗位无完整 JD。")
        # 生成推断画像
        if st.button("🤖 生成 AI 推断画像", key="jd_infer_btn"):
            # JD 增强器 2.0：优先用同薪资段模板
            all_jobs = []
            if discovery:
                all_jobs = discovery.discover_jobs(keyword="", city="成都")[1]
            if all_jobs:
                inferred = generate_enhanced_jd(job, all_jobs)
            else:
                inferred = generate_inferred_jd(job)
            st.markdown("**AI 推断画像**：")
            st.text_area("推断 JD", value=inferred, height=200, key="jd_inferred_text", label_visibility="collapsed")
            st.caption("⚠️ 以上为 AI 基于标题和技能推断，建议到招聘网站查看完整 JD。")
    else:
        is_ph = is_placeholder_jd(jd_text)
        if is_ph:
            st.warning("⚠️ 该 JD 为采集占位符，内容可能不代表真实岗位要求。")

        st.markdown(f"**JD 完整度**：{card.get('jd_label', '-')}")
        st.text_area("JD 原文", value=jd_text, height=300, key="jd_full_text", label_visibility="collapsed")

    st.markdown(f"**核心技能**：{', '.join(card.get('core_skills', [])[:8])}")


def _render_freshness_tab(job: dict, db_path: str = "", city: str = "成都") -> None:
    """新鲜度 + 投递时机建议 Tab。"""
    from src.analytics.job_discovery import job_timing_advisor

    publish_time = job.get("publish_time", "")
    crawl_time = job.get("crawl_time", "")
    source = job.get("source", "")

    # ── 基本信息 ──
    st.markdown(f"**发布时间**：{publish_time or '未知'}")
    st.markdown(f"**采集时间**：{crawl_time or '未知'}")
    st.markdown(f"**数据来源**：{source}")

    # ── 投递时机建议 ──
    st.markdown("---")
    st.markdown("### 📅 投递时机建议")

    advice = job_timing_advisor(job, db_path=db_path or "data/processed/jobs.db", city=city)

    # 紧迫度横幅
    urgency_colors = {
        "urgent": "#ef4444",
        "normal": "#10b981",
        "relaxed": "#f59e0b",
        "expiring": "#ef4444",
    }
    color = urgency_colors.get(advice.urgency, "#666")
    st.markdown(
        f"""<div style='background: {color}11; border-left: 4px solid {color};
        padding: 12px 16px; border-radius: 8px; margin: 8px 0 16px;'>
        <div style='font-weight: 700; color: {color}; font-size: 1.1em;'>{advice.urgency_label}</div>
        <div style='color: #333; font-size: 0.9em; margin: 4px 0;'>{advice.recommendation}</div>
        </div>""",
        unsafe_allow_html=True,
    )

    # KPI 三列
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("发布天数", f"{advice.days_since_publish} 天")
    with col2:
        st.metric("新鲜度", f"{advice.freshness_score:.0%}")
    with col3:
        st.metric("竞争度", advice.competition_level)

    # 最佳投递时间
    st.markdown(f"**⏰ 最佳投递时间**：{advice.best_time}")

    # 建议理由
    if advice.reasons:
        st.markdown("**理由**")
        for r in advice.reasons:
            st.markdown(f"  - {r}")

    # 投递技巧
    if advice.tips:
        with st.expander("💡 投递技巧", expanded=False):
            for t in advice.tips:
                st.markdown(f"  - {t}")


# ══════════════════════════════════════════════════════════════
# 侧栏投递清单
# ══════════════════════════════════════════════════════════════

def _render_sidebar_cart(scores: list, jobs_raw: list, user_profile, db_path: str = None) -> None:
    """侧栏投递清单（购物车模式 + SQLite 持久化）。"""
    from src.analytics.application_tracker import (
        add_to_tracking, update_status, remove_from_tracking,
        get_tracking_stats, get_tracking_list, get_job_status,
        init_tracking_table, STATUS_FLOW, STATUS_MAP, STATUS_ORDER,
    )

    if db_path:
        init_tracking_table(db_path)

    cart = st.session_state.get("prep_cart", [])

    # 同步内存购物车到 SQLite（如果 db_path 可用）
    if db_path and cart:
        for jid in cart:
            existing = get_job_status(db_path, jid)
            if not existing:
                add_to_tracking(db_path, jid, "interested")
        # 清空内存购物车（已持久化）
        st.session_state["prep_cart"] = []

    st.sidebar.markdown("---")
    st.sidebar.markdown("### 📋 投递清单")

    if not db_path:
        # 无 db_path 时回退到内存模式
        if not cart:
            st.sidebar.caption("暂无追踪岗位")
            return
    else:
        # 从 SQLite 加载
        tracking_df = get_tracking_list(db_path)
        if tracking_df.empty:
            st.sidebar.caption("暂无追踪岗位")
            return

    if db_path:
        stats = get_tracking_stats(db_path)
        total = stats["total"]
        st.sidebar.caption(f"📊 共 {total} 个岗位")

        # 漏斗 KPI（紧凑）
        funnel_parts = []
        for status_key, label, icon in STATUS_FLOW:
            cnt = stats["by_status"].get(status_key, 0)
            if cnt > 0:
                funnel_parts.append(f"{icon}{cnt}")
        if funnel_parts:
            st.sidebar.markdown(" | ".join(funnel_parts))

        # 追踪列表（按更新时间倒序，最多 15 条）
        for _, row in tracking_df.head(15).iterrows():
            jid = int(row["job_id"])
            status = row.get("status", "interested")
            status_info = STATUS_MAP.get(status, {"label": status, "icon": "❓"})
            title = row.get("title", "?")[:18]
            company = row.get("company_name", "?")[:10]
            sal = row.get("salary_avg", 0) or 0

            # 紧凑卡片
            st.sidebar.markdown(
                f"{status_info['icon']} **{title}** @ {company}\n"
                f"  ¥{sal:,.0f}"
            )

            # 状态切换（selectbox）
            status_labels = [f"{s[2]} {s[1]}" for s in STATUS_FLOW]
            current_idx = STATUS_ORDER.index(status) if status in STATUS_ORDER else 0
            new_label = st.sidebar.selectbox(
                "状态",
                status_labels,
                index=current_idx,
                key=f"cart_status_{jid}",
                label_visibility="collapsed",
            )
            for s in STATUS_FLOW:
                if f"{s[2]} {s[1]}" == new_label:
                    if s[0] != status:
                        update_status(db_path, jid, s[0])
                    break

        # 漏斗可视化
        if total > 0:
            try:
                import plotly.graph_objects as go
                labels = [f"{f['icon']} {f['label']}" for f in stats["funnel"]]
                values = [f["count"] for f in stats["funnel"]]
                fig = go.Figure(go.Funnel(
                    y=labels, x=values,
                    textinfo="value+percent initial",
                    marker={"color": ["#FBBF24", "#3B82F6", "#8B5CF6", "#10B981", "#22C55E", "#EF4444"]},
                ))
                fig.update_layout(height=250, margin=dict(t=0, b=0, l=0, r=0))
                st.sidebar.plotly_chart(fig, use_container_width=True)
            except Exception:
                pass

        # 导出
        if st.sidebar.button("📤 导出清单", key="cart_export", use_container_width=True):
            md_lines = [f"# 投递清单 - {pd.Timestamp.now().strftime('%Y-%m-%d')}\n"]
            for status_key, label, icon in STATUS_FLOW:
                items = tracking_df[tracking_df["status"] == status_key]
                if not items.empty:
                    md_lines.append(f"\n## {icon} {label} ({len(items)}个)\n")
                    for _, row in items.iterrows():
                        title = row.get("title", "?")
                        company = row.get("company_name", "?")
                        sal = row.get("salary_avg", 0) or 0
                        md_lines.append(f"- **{title}** @ {company} | ¥{sal:,.0f}")
            st.sidebar.download_button(
                "⬇️ 下载 .md", "\n".join(md_lines),
                file_name=f"投递清单_{pd.Timestamp.now().strftime('%Y%m%d')}.md",
            )

        if st.sidebar.button("🗑️ 清空追踪", key="cart_clear", use_container_width=True):
            for _, row in tracking_df.iterrows():
                remove_from_tracking(db_path, int(row["job_id"]))
            st.rerun()
    else:
        # 内存模式（fallback）
        cart_items = []
        for jid in cart:
            score = next((s for s in scores if s.job_id == jid), None)
            job = next((j for j in jobs_raw if j.get("id") == jid), {})
            if score:
                rec = generate_recommendation(
                    score, job, user_profile.skills, user_profile.bonus_skills,
                    user_profile.current_salary, "成都"
                )
                rec_emoji = {"strong": "🟢", "worth": "🔵", "watch": "🟡", "skip": "🔴"}.get(rec.level, "⚪")
                cart_items.append((score, rec, rec_emoji))

        level_order = {"strong": 0, "worth": 1, "watch": 2, "skip": 3}
        cart_items.sort(key=lambda x: level_order.get(x[1].level, 9))

        for score, rec, emoji in cart_items:
            st.sidebar.markdown(
                f"{emoji} **{score.title[:20]}** @ {score.company_name[:10]}\n"
                f"  ¥{score.salary_avg:,.0f} · {rec.label}"
            )

        strong_count = sum(1 for _, r, _ in cart_items if r.level == "strong")
        worth_count = sum(1 for _, r, _ in cart_items if r.level == "worth")
        st.sidebar.caption(f"🟢 {strong_count} 强烈推荐 · 🔵 {worth_count} 值得尝试")

        if st.sidebar.button("📤 导出清单", key="cart_export", use_container_width=True):
            md_lines = [f"# 投递清单 - {pd.Timestamp.now().strftime('%Y-%m-%d')}\n"]
            for label, items in [("🟢 强烈推荐", [(s, r) for s, r, _ in cart_items if r.level == "strong"]),
                                 ("🔵 值得尝试", [(s, r) for s, r, _ in cart_items if r.level == "worth"]),
                                 ("🟡 可以关注", [(s, r) for s, r, _ in cart_items if r.level == "watch"])]:
                if items:
                    md_lines.append(f"\n## {label} ({len(items)}个)\n")
                    for s, r in items:
                        md_lines.append(f"- **{s.title}** @ {s.company_name} | ¥{s.salary_avg:,.0f} | 匹配{s.skill_match:.0%} | {r.conclusion}")
            st.sidebar.download_button("⬇️ 下载 .md", "\n".join(md_lines), file_name=f"投递清单_{pd.Timestamp.now().strftime('%Y%m%d')}.md")

        if st.sidebar.button("🗑️ 清空清单", key="cart_clear", use_container_width=True):
            st.session_state["prep_cart"] = []
            st.rerun()


# ══════════════════════════════════════════════════════════════
# 表格构建
# ══════════════════════════════════════════════════════════════

def _build_job_table_df(scores: list, jobs_raw: list) -> pd.DataFrame:
    """构建表格 DataFrame。"""
    rows = []
    for i, s in enumerate(scores):
        job = next((j for j in jobs_raw if j.get("id") == s.job_id), {})
        sal_emoji = "🟢" if s.salary_source == "real" else "🟡" if s.salary_source == "predicted" else "🔴"
        jd_len = len(job.get("description", "") or "")
        if is_placeholder_jd(job.get("description", "") or ""):
            jd_label = "⚠️"
        else:
            jd_label = "✅" if jd_len > 80 else "❌"
        rows.append({
            "排名": i + 1,
            "ID": s.job_id,
            "岗位": s.title,
            "公司": s.company_name,
            "薪资": f"¥{s.salary_avg:,.0f}" if s.salary_avg else "-",
            "薪资来源": sal_emoji,
            "匹配度": s.skill_match * 100,
            "总分": s.total_score,
            "经验": job.get("experience", "") or "-",
            "学历": job.get("education", "") or "-",
            "区域": job.get("district", "") or "-",
            "JD": jd_label,
        })
    return pd.DataFrame(rows)


# ══════════════════════════════════════════════════════════════
# 单岗位分析
# ══════════════════════════════════════════════════════════════

def _run_single_analysis(prep, job_item, user_profile, result_key):
    job = job_item["job"]
    jd_text = job.get("description", "") or ""
    title = job.get("title", "")
    company = job.get("company_name", "")

    if len(jd_text.strip()) < 20:
        # JD 增强器 2.0：优先用同薪资段模板
        discovery = st.session_state.get("_discovery")
        if discovery:
            all_jobs = discovery.discover_jobs(keyword="", city="成都")[1]
            jd_text = generate_enhanced_jd(job, all_jobs)
        else:
            jd_text = generate_inferred_jd(job)
        st.session_state[result_key + "_inferred"] = True
    else:
        st.session_state[result_key + "_inferred"] = False

    with st.spinner("正在深度分析 JD..."):
        jd_analysis = prep.analyze_jd_deep(jd_text, company, title)
    if "error" in jd_analysis:
        st.error(jd_analysis["error"])
        return

    with st.spinner("生成面试题预测..."):
        questions = prep.generate_questions(jd_analysis, user_profile)
    with st.spinner("生成话术罐头..."):
        canned = prep.generate_canned_answers(jd_analysis, user_profile)
    with st.spinner("生成匹配度报告..."):
        report = prep.match_report(jd_analysis, user_profile)

    st.session_state[result_key] = {
        "mode": "single",
        "title": title,
        "company": company,
        "jd_analysis": jd_analysis,
        "questions": questions,
        "canned": canned,
        "report": report,
    }


def _render_single_result(result, user_profile, result_key=""):
    """渲染单岗位分析结果。"""
    title = result["title"]
    company = result["company"]
    jd_analysis = result["jd_analysis"]
    questions = result["questions"]
    canned = result["canned"]
    report = result["report"]

    st.markdown("---")
    st.markdown(f"## 🚀 面试准备：{title} @ {company}")

    if st.session_state.get(result_key + "_inferred"):
        st.info("ℹ️ 该岗位无完整 JD，以下分析基于 AI 推断画像生成。")

    # 匹配度报告
    st.markdown("### 匹配度报告")
    col1, col2, col3 = st.columns(3)
    match_pct = report["match_rate"] * 100
    col1.metric("技能匹配度", f"{match_pct:.0f}%")
    col2.metric("匹配技能", f"{len(report['matched_skills'])} 项")
    col3.metric("差距技能", f"{len(report['missing_skills'])} 项")

    rec = report["recommendation"]
    rec_emoji = "🟢" if "强烈" in rec else "🔵" if "值得" in rec else "🟡" if "可以" in rec else "🔴"
    st.markdown(f"### {rec_emoji} {rec}")
    st.caption(report["reason"])

    if report["highlights"]:
        for h in report["highlights"]:
            st.markdown(f"  ✨ {h}")
    st.markdown(f"**经验匹配**: {report['exp_advice']}")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**✅ 已匹配技能**")
        for s in report["matched_skills"]:
            st.markdown(f"  - {s}")
    with col2:
        st.markdown("**❌ 差距技能 + 补救话术**")
        if report["gap_remedies"]:
            for g in report["gap_remedies"]:
                st.markdown(f"  - **{g['skill']}**: {g['remedy']}")
        else:
            st.markdown("  （无差距）")

    if report["extra_skills"]:
        st.markdown("**🌟 额外优势**")
        st.markdown(f"你会但 JD 没要求的：{', '.join(report['extra_skills'])}")

    # JD 深度解读
    st.markdown("---")
    st.markdown("### 🔍 JD 深度解读")
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**显式技能**")
        for s in jd_analysis["explicit_skills"]:
            st.markdown(f"  - {s}")
        st.markdown("**隐含技能**")
        for s in jd_analysis["implicit_skills"]:
            st.markdown(f"  - {s}")
    with col2:
        st.markdown(f"**经验**: {jd_analysis['experience'] or '未明确'}")
        st.markdown(f"**学历**: {jd_analysis['education'] or '未明确'}")
        if jd_analysis["salary"]:
            sal = jd_analysis["salary"]
            st.markdown(f"**薪资**: {sal['min']}-{sal['max']}K · {sal['months']}薪")

    if jd_analysis["red_flags"]:
        st.markdown("⚠️ **红旗词**")
        for flag in jd_analysis["red_flags"]:
            st.markdown(f"  - **{flag['keyword']}**: {flag['warning']}")

    st.markdown("**考点预测**")
    for focus in jd_analysis["exam_focus"]:
        st.markdown(f"  - **{focus['category']}** ({focus['weight']}): {focus['description']}")

    # 面试题预测
    st.markdown("---")
    st.markdown("### 🎯 面试题预测")
    stats = questions["stats"]
    col1, col2, col3 = st.columns(3)
    col1.metric("总题数", stats["total"])
    col2.metric("技术题", stats["tech_count"])
    col3.metric("薄弱领域", stats["weak_areas"])

    st.markdown("#### 技术题")
    for q in questions["technical"]:
        mark = "🔴" if not q["user_has_skill"] else "🟢"
        st.markdown(f"{mark} **[{q['level']}]** {q['question']}")
        st.caption(f"  技能: {q['skill']} | {'已掌握' if q['user_has_skill'] else '重点准备！'}")

    st.markdown("#### 项目深挖题")
    for q in questions["project"]:
        st.markdown(f"  - {q['question']}")
        st.caption(f"  目的: {q['purpose']}")

    st.markdown("#### 行为面问题")
    for q in questions["behavioral"]:
        st.markdown(f"  - {q['question']}")

    st.markdown("#### 💡 反问建议")
    for q in questions["reverse"]:
        st.markdown(f"  - {q['question']}")

    # 话术罐头
    st.markdown("---")
    st.markdown("### 📝 话术罐头")
    st.markdown("#### 自我介绍（2 分钟版）")
    st.text_area("自我介绍", value=canned["self_intro"], height=250, key="prep_self_intro", label_visibility="collapsed")

    st.markdown("#### STAR 故事模板")
    st.text_area("STAR", value=canned["star_template"], height=200, key="prep_star", label_visibility="collapsed")

    st.markdown("#### 离职原因话术")
    for i, reason in enumerate(canned["leave_reasons"], 1):
        st.markdown(f"**版本 {i}**: {reason}")

    st.markdown("#### 薪资期望话术")
    st.text_area("薪资", value=canned["salary_talk"], height=200, key="prep_salary_talk", label_visibility="collapsed")

    st.markdown("#### 为什么选我们公司")
    st.text_area("选公司", value=canned["why_company"], height=150, key="prep_why_company", label_visibility="collapsed")


# ══════════════════════════════════════════════════════════════
# 用户画像编辑器
# ══════════════════════════════════════════════════════════════

def _render_profile_editor(user_profile):
    with st.expander("💾 用户画像（可编辑）", expanded=False):
        col1, col2 = st.columns(2)
        with col1:
            user_profile.years_of_exp = st.text_input("经验年限", value=user_profile.years_of_exp, key="up_years")
            user_profile.current_role = st.text_input("当前岗位", value=user_profile.current_role, key="up_role")
            user_profile.current_salary = st.number_input(
                "当前薪资", value=user_profile.current_salary, step=1000, key="up_salary"
            )
        with col2:
            skills_str = st.text_input("核心技能(逗号分隔)", value=",".join(user_profile.skills), key="up_skills")
            bonus_str = st.text_input("加分技能(逗号分隔)", value=",".join(user_profile.bonus_skills), key="up_bonus")

        if st.button("更新画像", key="up_update_btn"):
            user_profile.skills = [s.strip() for s in skills_str.split(",") if s.strip()]
            user_profile.bonus_skills = [s.strip() for s in bonus_str.split(",") if s.strip()]
            st.session_state["user_profile"] = user_profile
            st.success("画像已更新！")
            st.rerun()


# ══════════════════════════════════════════════════════════════
# 面试复盘面板
# ══════════════════════════════════════════════════════════════

def _render_review_panel(db_path: str, job_id: int) -> None:
    """渲染面试复盘面板。"""
    from src.analytics.application_tracker import (
        init_interview_review_table, add_review, get_reviews,
        get_review_stats, delete_review,
    )
    init_interview_review_table(db_path)

    st.markdown("---")
    st.markdown("### 📝 面试复盘")

    # 统计
    stats = get_review_stats(db_path)
    if stats["total"] > 0:
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("累计复盘", stats["total"])
        with col2:
            st.metric("平均自评", f"{stats['avg_rating']}/5")
        with col3:
            type_str = " · ".join(f"{k}{v}" for k, v in stats["by_type"].items())
            st.metric("类型分布", type_str or "-")

    # 查看已有复盘
    reviews = get_reviews(db_path, job_id)
    if not reviews.empty:
        for _, r in reviews.iterrows():
            with st.expander(
                f"📅 {r['review_date']} · 第{r['round']}轮 · {r['interview_type']} · 自评{r['self_rating']}/5",
                expanded=False,
            ):
                col1, col2 = st.columns(2)
                with col1:
                    st.markdown(f"**难度**：{r['difficulty']}")
                    st.markdown(f"**问题**：{r.get('questions', '-') or '-'}")
                with col2:
                    st.markdown(f"**答得好**：{r.get('went_well', '-') or '-'}")
                    st.markdown(f"**待改进**：{r.get('needs_improvement', '-') or '-'}")
                if r.get('lessons_learned'):
                    st.markdown(f"**💡 经验**：{r['lessons_learned']}")
                if r.get('next_action'):
                    st.markdown(f"**➡️ 下一步**：{r['next_action']}")
                if st.button("🗑️ 删除", key=f"del_review_{r['id']}"):
                    delete_review(db_path, int(r['id']))
                    st.rerun()

    # 新增复盘表单
    with st.expander("➕ 添加复盘", expanded=False):
        col1, col2, col3 = st.columns(3)
        with col1:
            review_date = st.date_input("面试日期", key="review_date")
        with col2:
            review_round = st.number_input("第几轮", 1, 10, 1, key="review_round")
        with col3:
            review_type = st.selectbox("类型", ["技术", "行为", "综合", "HR"], key="review_type")

        review_difficulty = st.selectbox("难度", ["简单", "中等", "困难"], key="review_difficulty")
        review_questions = st.text_area("面试问题", placeholder="问了什么？", key="review_questions")
        review_rating = st.slider("自我评分", 1, 5, 3, key="review_rating")

        col1, col2 = st.columns(2)
        with col1:
            review_well = st.text_area("答得好的地方", placeholder="哪些回答满意？", key="review_well")
        with col2:
            review_bad = st.text_area("待改进", placeholder="哪些没答好？", key="review_bad")

        review_lessons = st.text_area("💡 经验教训", placeholder="学到了什么？", key="review_lessons")
        review_next = st.text_area("➡️ 下一步行动", placeholder="需要怎么改进？", key="review_next")

        if st.button("✅ 保存复盘", key="save_review_btn", type="primary"):
            add_review(
                db_path, job_id,
                review_date=str(review_date),
                round=review_round,
                interview_type=review_type,
                difficulty=review_difficulty,
                questions=review_questions,
                self_rating=review_rating,
                went_well=review_well,
                needs_improvement=review_bad,
                lessons_learned=review_lessons,
                next_action=review_next,
            )
            st.success("复盘已保存！")
            st.rerun()
