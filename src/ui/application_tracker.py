"""投递追踪标签页 — 求职全流程管理。

功能：
  - 求职漏斗概览
  - 追踪列表（按状态筛选）
  - 岗位详情 + 状态操作
  - 面试时间线
  - 快速搜索 & 加入追踪
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st

from src.analytics.application_tracker import (
    STATUS_FLOW, STATUS_MAP, STATUS_ORDER,
    add_to_tracking, update_status, remove_from_tracking,
    add_interview_date, get_tracking_list, get_tracking_stats,
    get_job_status, init_tracking_table,
)
from src.ui.job_quality_badge import add_quality_columns, render_job_badges


def render_application_tracker(db_path: str | Path, jobs_all: pd.DataFrame) -> None:
    """渲染投递追踪标签页。"""
    init_tracking_table(db_path)

    st.subheader("📋 投递追踪")
    st.caption("管理求职全流程：感兴趣 → 已投递 → 面试中 → 已Offer")

    # ── 漏斗概览 ──
    stats = get_tracking_stats(db_path)

    if stats["total"] == 0:
        st.info("🎯 还没有追踪记录。在下方搜索岗位并添加到追踪列表吧！")
    else:
        _render_funnel(stats)

    st.markdown("---")

    # ── 双栏：左侧追踪列表 | 右侧添加新岗位 ──
    left_col, right_col = st.columns([2, 1])

    with left_col:
        _render_tracking_list(db_path, jobs_all)

    with right_col:
        _render_add_panel(db_path, jobs_all)


def _render_funnel(stats: dict) -> None:
    """渲染求职漏斗。"""
    col_title = st.columns(len(STATUS_FLOW))
    for i, (status_key, label, icon) in enumerate(STATUS_FLOW):
        item = next(f for f in stats["funnel"] if f["status"] == status_key)
        with col_title[i]:
            st.metric(
                f"{icon} {label}",
                f"{item['count']}",
                f"{item['pct']:.0f}%",
            )

    # 漏斗可视化
    try:
        import plotly.graph_objects as go

        labels = [f"{f['icon']} {f['label']}" for f in stats["funnel"]]
        values = [f["count"] for f in stats["funnel"]]

        fig = go.Figure(go.Funnel(
            y=labels,
            x=values,
            textinfo="value+percent initial",
            marker={"color": ["#FBBF24", "#3B82F6", "#8B5CF6", "#10B981", "#22C55E", "#EF4444"]},
        ))
        fig.update_layout(
            title="求职漏斗",
            height=300,
            margin=dict(t=40, b=0, l=0, r=0),
        )
        st.plotly_chart(fig, use_container_width=True)
    except Exception:
        pass


def _render_tracking_list(db_path: str | Path, jobs_all: pd.DataFrame) -> None:
    """渲染追踪列表。"""
    st.markdown("### 📂 追踪列表")

    # 状态筛选
    status_options = ["全部"] + [f"{s[2]} {s[1]}" for s in STATUS_FLOW]
    selected = st.selectbox("筛选状态", status_options, key="tracker_filter_status")

    status_key = None
    if selected != "全部":
        for s in STATUS_FLOW:
            if f"{s[2]} {s[1]}" == selected:
                status_key = s[0]
                break

    df = get_tracking_list(db_path, status=status_key)

    if df.empty:
        st.info("暂无追踪记录。")
        return

    # 为每条记录渲染卡片
    for _, row in df.iterrows():
        _render_tracking_card(db_path, row, jobs_all)


def _render_tracking_card(
    db_path: str | Path,
    tracking_row: pd.Series,
    jobs_all: pd.DataFrame,
) -> None:
    """渲染单条追踪记录卡片。"""
    status = tracking_row.get("status", "interested")
    status_info = STATUS_MAP.get(status, {"label": status, "icon": "❓"})

    title = tracking_row.get("title", "未知岗位")
    company = tracking_row.get("company_name", "未知公司")
    city = tracking_row.get("city", "")
    salary_text = tracking_row.get("salary_text", "")
    salary_avg = tracking_row.get("salary_avg")

    with st.expander(
        f"{status_info['icon']} [{status_info['label']}] {title} @ {company} · {city}",
        expanded=False,
    ):
        # 岗位核心信息
        col1, col2, col3 = st.columns(3)
        with col1:
            st.markdown(f"**岗位**：{title}")
            st.markdown(f"**公司**：{company}")
        with col2:
            st.markdown(f"**城市**：{city}")
            if salary_text:
                st.markdown(f"**薪资**：{salary_text}")
            elif salary_avg and salary_avg > 0:
                st.markdown(f"**薪资**：¥{salary_avg:,.0f}/月")
        with col3:
            exp = tracking_row.get("experience", "")
            edu = tracking_row.get("education", "")
            st.markdown(f"**经验**：{exp or '-'}")
            st.markdown(f"**学历**：{edu or '-'}")

        # 追踪信息
        st.markdown("---")
        col_t1, col_t2, col_t3 = st.columns(3)
        with col_t1:
            created = tracking_row.get("created_at", "")
            st.markdown(f"**添加时间**：{created[:10] if created else '-'}")
        with col_t2:
            applied = tracking_row.get("applied_date", "")
            st.markdown(f"**投递日期**：{applied[:10] if applied else '-'}")
        with col_t3:
            offer = tracking_row.get("offer_date", "")
            offer_sal = tracking_row.get("offer_salary")
            if offer:
                sal_str = f"（¥{offer_sal:,}/月）" if offer_sal else ""
                st.markdown(f"**Offer日期**：{offer[:10]} {sal_str}")
            else:
                st.markdown("**Offer日期**：-")

        # 面试日期
        interview_dates_str = tracking_row.get("interview_dates", "")
        if interview_dates_str:
            try:
                import json
                dates = json.loads(interview_dates_str)
                if dates:
                    st.markdown(f"**面试时间线**：{' → '.join(d[:10] for d in dates)}")
            except (json.JSONDecodeError, TypeError):
                pass

        # 备注
        notes = tracking_row.get("notes", "")
        if notes:
            st.markdown(f"**备注**：{notes}")

        # 状态操作
        st.markdown("---")
        col_s1, col_s2, col_s3 = st.columns([2, 2, 1])

        with col_s1:
            new_status = st.selectbox(
                "更新状态",
                [f"{s[2]} {s[1]}" for s in STATUS_FLOW],
                index=STATUS_ORDER.index(status) if status in STATUS_ORDER else 0,
                key=f"status_select_{tracking_row['job_id']}",
            )
            new_status_key = None
            for s in STATUS_FLOW:
                if f"{s[2]} {s[1]}" == new_status:
                    new_status_key = s[0]
                    break

            if st.button("✅ 更新", key=f"update_btn_{tracking_row['job_id']}"):
                if new_status_key and new_status_key != status:
                    offer_sal = None
                    if new_status_key == "offered":
                        offer_sal = st.session_state.get(f"offer_salary_{tracking_row['job_id']}")
                    update_status(
                        db_path,
                        tracking_row["job_id"],
                        new_status_key,
                        offer_salary=offer_sal,
                    )
                    st.success(f"状态已更新为「{new_status}」")
                    st.rerun()

        with col_s2:
            note_input = st.text_input(
                "备注",
                value=notes,
                placeholder="添加备注...",
                key=f"note_input_{tracking_row['job_id']}",
            )
            if st.button("💾 保存备注", key=f"save_note_{tracking_row['job_id']}"):
                if note_input != notes:
                    update_status(db_path, tracking_row["job_id"], status, notes=note_input)
                    st.success("备注已保存")
                    st.rerun()

        with col_s3:
            if st.button("🗑 移除", key=f"remove_btn_{tracking_row['job_id']}"):
                remove_from_tracking(db_path, tracking_row["job_id"])
                st.success("已从追踪列表移除")
                st.rerun()

        # Offer 薪资输入（条件显示）
        if new_status_key == "offered":
            st.number_input(
                "Offer 薪资 (元/月)",
                min_value=0,
                value=int(salary_avg) if salary_avg and salary_avg > 0 else 15000,
                step=1000,
                key=f"offer_salary_{tracking_row['job_id']}",
            )


def _render_add_panel(db_path: str | Path, jobs_all: pd.DataFrame) -> None:
    """渲染添加岗位面板。"""
    st.markdown("### ➕ 添加到追踪")

    # 搜索
    search = st.text_input(
        "搜索岗位",
        placeholder="输入关键词...",
        key="tracker_search_input",
    )

    # 城市筛选
    cities = sorted(jobs_all["city"].dropna().unique().tolist()) if "city" in jobs_all.columns else []
    city_filter = st.selectbox(
        "城市",
        ["全部"] + cities,
        key="tracker_city_filter",
    )

    # 质量筛选
    min_quality = st.slider("最低质量分", 0, 100, 0, key="tracker_min_quality")

    df = jobs_all.copy()
    df = add_quality_columns(df)

    if city_filter != "全部":
        df = df[df["city"] == city_filter]
    if min_quality > 0 and "quality_score" in df.columns:
        df = df[df["quality_score"] >= min_quality]
    if search:
        mask = pd.Series(False, index=df.index)
        for col in ["title", "company_name", "skills"]:
            if col in df.columns:
                mask |= df[col].astype(str).str.contains(search, case=False, na=False)
        df = df[mask]

    if df.empty:
        st.info("没有匹配的岗位。")
        return

    # 按薪资降序
    if "salary_avg" in df.columns:
        df = df.sort_values("salary_avg", ascending=False)

    st.markdown(f"**找到 {len(df)} 个岗位**（显示前 20）")

    for _, row in df.head(20).iterrows():
        job_id = row.get("id")
        if job_id is None:
            continue

        # 检查是否已在追踪中
        existing = get_job_status(db_path, int(job_id))

        title = row.get("title", "?")
        company = row.get("company_name", "?")
        city = row.get("city", "?")
        salary_text = row.get("salary_text", "")
        quality = row.get("quality_score", 0)

        quality_str = f" · 质量{quality:.0f}" if quality else ""

        if existing:
            status_info = STATUS_MAP.get(existing["status"], {"icon": "❓", "label": existing["status"]})
            st.markdown(
                f"{status_info['icon']} **{title}** @ {company} · {city} · {salary_text}{quality_str}"
                f"  _(已追踪: {status_info['label']})_"
            )
        else:
            col_add, col_info = st.columns([1, 3])
            with col_add:
                if st.button("➕", key=f"add_track_{job_id}", help="添加到追踪"):
                    add_to_tracking(db_path, int(job_id))
                    st.success("已添加！")
                    st.rerun()
            with col_info:
                st.markdown(f"**{title}** @ {company} · {city} · {salary_text}{quality_str}")
