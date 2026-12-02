"""岗位明细表格标签页 — 可排序、可过滤的完整数据列表 + 详情展开。"""

import json
from typing import Any

import pandas as pd
import streamlit as st

from src.ui.job_quality_badge import add_quality_columns, render_job_badges


def _parse_skills(skills_val: Any) -> list[str]:
    """解析 skills 字段 → 技能列表。"""
    if pd.isna(skills_val) or not skills_val:
        return []
    try:
        items = json.loads(skills_val)
        return [str(s).strip() for s in items if s]
    except (json.JSONDecodeError, TypeError):
        return [s.strip() for s in str(skills_val).split(",") if s.strip()]


def _render_job_detail(row: pd.Series, all_jobs: pd.DataFrame) -> None:
    """渲染单个岗位详情卡片。"""
    st.markdown(f"### {row.get('title', '未知岗位')}")
    st.markdown(
        f"**{row.get('company_name', '未知公司')}** · {row.get('city', '')} {row.get('district', '') or ''}"
    )
    # 可信度徽章
    st.markdown(render_job_badges(row), unsafe_allow_html=True)

    # 核心信息行
    info_cols = st.columns(4)
    with info_cols[0]:
        salary = row.get("salary_text", "")
        if not salary and row.get("salary_avg"):
            salary = f"¥{row['salary_avg']:,}/月"
        st.metric("💰 薪资", salary or "面议")
    with info_cols[1]:
        st.metric("📊 经验", row.get("experience", "不限"))
    with info_cols[2]:
        st.metric("🎓 学历", row.get("education", "不限"))
    with info_cols[3]:
        st.metric("📅 发布", str(row.get("publish_time", ""))[:10])

    # 公司信息
    st.markdown("---")
    comp_cols = st.columns(3)
    with comp_cols[0]:
        st.markdown(f"**行业**: {row.get('industry', '未知')}")
    with comp_cols[1]:
        st.markdown(f"**规模**: {row.get('company_size', '未知')}")
    with comp_cols[2]:
        st.markdown(f"**融资**: {row.get('financing_stage', '未知')}")

    # 技能标签
    skills = _parse_skills(row.get("skills"))
    if skills:
        st.markdown("---")
        st.markdown("**技能要求**:")
        skill_cols = st.columns(min(len(skills), 6))
        for i, skill in enumerate(skills[:12]):
            with skill_cols[i % len(skill_cols)]:
                st.code(skill, language="text")

    # 相似岗位推荐
    st.markdown("---")
    st.markdown("**相似岗位** (同城市 · 同类别)")
    city = row.get("city")
    title = row.get("title", "")

    similar = all_jobs[
        (all_jobs["city"] == city)
        & (all_jobs["title"] != title)
    ].head(5)

    if not similar.empty:
        for _, sim_row in similar.iterrows():
            sim_salary = sim_row.get("salary_text", "")
            if not sim_salary and sim_row.get("salary_avg"):
                sim_salary = f"¥{sim_row['salary_avg']:,}/月"
            st.markdown(
                f"- {sim_row.get('title', '')} · {sim_row.get('company_name', '')} · {sim_salary or '面议'}"
            )
    else:
        st.caption("暂无相似岗位")

    # 来源
    st.markdown("---")
    st.caption(f"来源: {row.get('source', '未知')} | 采集: {str(row.get('crawl_time', ''))[:19]}")
    if row.get("source_url"):
        st.markdown(f"[🔗 查看原帖]({row['source_url']})")


def render_job_table(jobs: pd.DataFrame) -> None:
    """渲染明细标签页 — 可筛选、可排序的岗位列表 + 点击展开详情。"""
    st.subheader("📋 岗位明细")
    st.caption(f"共 {len(jobs)} 个岗位 | 点击行展开详情")

    # 添加数据可信度列
    jobs = add_quality_columns(jobs)

    show_cols = [
        "title", "company_name", "city", "salary_text",
        "experience", "education", "industry", "skills", "publish_time", "source"
    ]
    available = [c for c in show_cols if c in jobs.columns]
    display = jobs[available].copy()

    # 加入质量分数用于展示
    if "quality_score" in jobs.columns:
        display["质量分"] = jobs["quality_score"]
    if "salary_confidence_label" in jobs.columns:
        display["薪资类型"] = jobs["salary_confidence_label"]
    if "freshness_label" in jobs.columns:
        display["新鲜度"] = jobs["freshness_label"]

    # 确保有 id 列用于选择
    if "id" in jobs.columns:
        display.insert(0, "id", jobs["id"])
    else:
        display.insert(0, "id", range(len(display)))

    # 排序
    sort_col = "publish_time" if "publish_time" in available else available[0]
    display = display.sort_values(sort_col, ascending=False, na_position="last")

    # ── 搜索 + 筛选 ──
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        search = st.text_input("🔍 搜索岗位/公司", placeholder="输入关键词...")
    with col2:
        if "city" in display.columns:
            cities = sorted(display["city"].dropna().unique())
            selected_city = st.selectbox("城市", ["全部"] + cities)
            if selected_city != "全部":
                display = display[display["city"] == selected_city]
    with col3:
        if "experience" in display.columns:
            exps = sorted(display["experience"].dropna().unique())
            selected_exp = st.selectbox("经验", ["全部"] + exps)
            if selected_exp != "全部":
                display = display[display["experience"] == selected_exp]

    if search:
        mask = pd.Series(False, index=display.index)
        for col in ["title", "company_name", "industry", "skills"]:
            if col in display.columns:
                mask |= display[col].astype(str).str.contains(search, case=False, na=False)
        display = display[mask]

    if display.empty:
        st.info("无匹配岗位")
        return

    # ── 表格展示 ──
    st.dataframe(
        display.drop(columns=["id"], errors="ignore"),
        use_container_width=True,
        hide_index=True,
        height=400,
        column_config={
            "publish_time": st.column_config.TextColumn("发布日期", width="small"),
            "title": st.column_config.TextColumn("岗位", width="large"),
            "skills": st.column_config.TextColumn("技能", width="medium"),
        },
    )

    # ── 详情展开 ──
    st.markdown("---")
    st.markdown("### 📌 岗位详情")

    # 用 selectbox 选岗位
    options = display.apply(
        lambda r: f"{r['title']} · {r['company_name']} · {r.get('city', '')}",
        axis=1
    ).tolist()

    if options:
        selected_idx = st.selectbox(
            "选择岗位查看详情",
            range(len(options)),
            format_func=lambda i: options[i],
        )

        if selected_idx is not None:
            selected_id = display.iloc[selected_idx]["id"]
            # 从原 DataFrame 取完整行
            if "id" in jobs.columns:
                row = jobs[jobs["id"] == selected_id].iloc[0]
            else:
                row = jobs.iloc[selected_idx]
            _render_job_detail(row, jobs)
