"""Streamlit 多页应用 — 共享侧边栏。

所有页面共用一套筛选条件，通过 st.session_state 保持跨页状态一致。
"""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st


def _extract_skills(series: pd.Series) -> dict[str, int]:
    """从 skills 列提取技能计数。"""
    counts: dict[str, int] = {}
    for val in series.dropna():
        try:
            import json
            items = json.loads(val)
        except (json.JSONDecodeError, TypeError):
            items = [s.strip() for s in str(val).split(",") if s.strip()]
        for s in items:
            s = str(s).strip()
            if s:
                counts[s] = counts.get(s, 0) + 1
    return counts


def render_shared_sidebar(jobs: pd.DataFrame) -> dict[str, Any]:
    """渲染共享侧边栏，返回筛选参数字典。"""
    st.sidebar.title("🔍 筛选条件")

    # 城市
    if "city" in jobs.columns:
        city_list = sorted(jobs["city"].dropna().unique())
        default_cities = st.session_state.get("selected_cities", city_list)
        selected_cities = st.sidebar.multiselect("城市", city_list, default=default_cities, key="sb_cities")
        st.session_state["selected_cities"] = selected_cities
    else:
        selected_cities = []

    # 关键词
    keyword = st.sidebar.text_input(
        "关键词搜索",
        value=st.session_state.get("keyword", ""),
        placeholder="输入公司/岗位/技能...",
        key="sb_keyword",
    )
    st.session_state["keyword"] = keyword

    # 类别
    category_list: list[str] = []
    selected_categories: list[str] = []
    if "category" in jobs.columns:
        category_list = sorted(jobs["category"].dropna().unique())
        default_categories = st.session_state.get("selected_categories", category_list)
        selected_categories = st.sidebar.multiselect("岗位类别", category_list, default=default_categories, key="sb_categories")
        st.session_state["selected_categories"] = selected_categories

    # 仅真实数据
    real_only = st.sidebar.checkbox(
        "仅真实数据",
        value=st.session_state.get("real_only", True),
        help="仅显示 51job 来源数据，排除 mock 数据",
        key="sb_real_only",
    )
    st.session_state["real_only"] = real_only

    # 技能标签
    skills_filter = None
    try:
        from src.nlp.skill_extractor import extract_skills_enhanced
        all_skills = extract_skills_enhanced(jobs)
    except Exception:
        all_skills = _extract_skills(jobs["skills"])

    if all_skills:
        skills_list = sorted(all_skills.keys())
        default_skill = st.session_state.get("skills_filter", "全部")
        if default_skill not in skills_list and default_skill != "全部":
            default_skill = "全部"
        skills_filter = st.sidebar.selectbox(
            "技能标签", ["全部"] + skills_list,
            index=0 if default_skill == "全部" else (["全部"] + skills_list).index(default_skill),
            key="sb_skill",
        )
        st.session_state["skills_filter"] = skills_filter
        if skills_filter == "全部":
            skills_filter = None

    # 数据摘要
    st.sidebar.markdown("---")
    st.sidebar.markdown(
        f"<small>已加载 {len(jobs)} 条数据，{len(selected_cities)} 个城市</small>",
        unsafe_allow_html=True,
    )

    return {
        "selected_cities": selected_cities,
        "selected_categories": selected_categories,
        "keyword": keyword,
        "real_only": real_only,
        "skills_filter": skills_filter,
    }


def apply_shared_filters(jobs: pd.DataFrame, filters: dict[str, Any]) -> pd.DataFrame:
    """应用侧边栏筛选到 DataFrame。"""
    result = jobs.copy()

    # 过滤非活跃
    if "is_active" in result.columns:
        result = result[result["is_active"] != 0]

    if "city" in result.columns:
        result = result[result["city"].notna()]

    if filters["real_only"]:
        mock_sources = {"boss", "lagou", "liepin"}
        if "source" in result.columns:
            result = result[~result["source"].str.lower().isin(mock_sources)]

    if filters["keyword"]:
        mask = pd.Series(False, index=result.index)
        for col in ["title", "company_name", "industry", "skills"]:
            if col in result.columns:
                mask |= result[col].astype(str).str.contains(filters["keyword"], case=False, na=False)
        result = result[mask]

    if filters["skills_filter"]:
        result = result[
            result["skills"].astype(str).str.contains(filters["skills_filter"], case=False, na=False, regex=False)
        ]

    if filters["selected_cities"]:
        result = result[result["city"].isin(filters["selected_cities"])]

    if filters.get("selected_categories"):
        result = result[result["category"].isin(filters["selected_categories"])]

    return result
