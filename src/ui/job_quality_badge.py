"""岗位数据可信度徽章组件 — 薪资真实性 / 新鲜度 / 质量评分。"""

from __future__ import annotations

from typing import Optional

import pandas as pd
import streamlit as st

from src.analytics.job_quality import enrich_job_quality


def _badge_html(text: str, color: str, bg: str) -> str:
    return (
        f'<span style="display:inline-block; padding:2px 8px; border-radius:12px; '
        f'font-size:12px; font-weight:600; color:{color}; background:{bg}; '
        f'margin-right:6px;">{text}</span>'
    )


def render_salary_badge(row: pd.Series) -> str:
    """渲染薪资真实性徽章。"""
    confidence = row.get("salary_confidence", "unknown")
    if confidence == "real":
        return _badge_html("真实薪资", "#059669", "#ECFDF5")
    elif confidence == "predicted":
        return _badge_html("预测薪资", "#D97706", "#FFFBEB")
    return _badge_html("无薪资", "#6B7280", "#F3F4F6")


def render_freshness_badge(row: pd.Series) -> str:
    """渲染数据新鲜度徽章。"""
    label = row.get("freshness_label", "unknown")
    days = row.get("freshness_days")
    days_text = f" ({int(days)}天)" if pd.notna(days) else ""
    if label == "hot":
        return _badge_html(f"本周更新{days_text}", "#DC2626", "#FEF2F2")
    elif label == "recent":
        return _badge_html(f"30天内{days_text}", "#059669", "#ECFDF5")
    elif label == "warm":
        return _badge_html(f"90天内{days_text}", "#D97706", "#FFFBEB")
    elif label == "stale":
        return _badge_html(f"已过期{days_text}", "#6B7280", "#F3F4F6")
    return _badge_html("时间未知", "#6B7280", "#F3F4F6")


def render_quality_badge(row: pd.Series) -> str:
    """渲染岗位质量评分徽章。"""
    score = row.get("quality_score")
    grade = row.get("quality_grade", "E")
    if pd.isna(score):
        return _badge_html("质量未知", "#6B7280", "#F3F4F6")

    color_map = {
        "A": ("#059669", "#ECFDF5"),
        "B": ("#1A56DB", "#EBF0FA"),
        "C": ("#D97706", "#FFFBEB"),
        "D": ("#DC2626", "#FEF2F2"),
        "E": ("#6B7280", "#F3F4F6"),
    }
    color, bg = color_map.get(grade, ("#6B7280", "#F3F4F6"))
    return _badge_html(f"质量 {grade} {score:.0f}", color, bg)


def render_job_badges(row: pd.Series, show_quality: bool = True,
                      show_freshness: bool = True,
                      show_salary: bool = True) -> str:
    """渲染岗位完整徽章组。"""
    badges = []
    if show_salary:
        badges.append(render_salary_badge(row))
    if show_quality:
        badges.append(render_quality_badge(row))
    if show_freshness:
        badges.append(render_freshness_badge(row))
    return "".join(badges)


def add_quality_columns(jobs: pd.DataFrame) -> pd.DataFrame:
    """为 DataFrame 添加质量相关列（幂等）。"""
    if "quality_score" in jobs.columns:
        return jobs
    return enrich_job_quality(jobs)


def render_quality_filter(jobs: pd.DataFrame) -> pd.DataFrame:
    """在侧边栏渲染质量筛选器，返回筛选后的 DataFrame。"""
    st.sidebar.markdown("---")
    st.sidebar.subheader("🛡️ 数据质量")

    min_quality = st.sidebar.slider(
        "最低质量分", 0, 100, 0, key="quality_filter_slider"
    )

    salary_conf = st.sidebar.multiselect(
        "薪资可信度",
        ["真实薪资", "预测薪资", "无薪资"],
        default=["真实薪资", "预测薪资"],
        key="salary_conf_filter"
    )

    freshness = st.sidebar.multiselect(
        "数据新鲜度",
        ["本周更新", "30天内", "90天内", "已过期", "时间未知"],
        default=["本周更新", "30天内", "90天内"],
        key="freshness_filter"
    )

    label_map = {
        "真实薪资": "real",
        "预测薪资": "predicted",
        "无薪资": "unknown",
        "本周更新": "hot",
        "30天内": "recent",
        "90天内": "warm",
        "已过期": "stale",
        "时间未知": "unknown",
    }

    filtered = jobs.copy()
    if "quality_score" in filtered.columns and min_quality > 0:
        filtered = filtered[filtered["quality_score"] >= min_quality]

    if "salary_confidence_label" in filtered.columns and salary_conf:
        filtered = filtered[filtered["salary_confidence_label"].isin(salary_conf)]

    if "freshness_label" in filtered.columns and freshness:
        want = {label_map[x] for x in freshness}
        filtered = filtered[filtered["freshness_label"].isin(want)]

    return filtered


def render_quality_legend() -> None:
    """渲染图例说明。"""
    st.markdown(
        "#### 图例说明"
        "<span style='margin-left:10px'>" + _badge_html("真实薪资", "#059669", "#ECFDF5") + "</span>"
        "<span style='margin-left:6px'>" + _badge_html("预测薪资", "#D97706", "#FFFBEB") + "</span>"
        "<span style='margin-left:6px'>" + _badge_html("无薪资", "#6B7280", "#F3F4F6") + "</span>"
        "<span style='margin-left:20px'>" + _badge_html("质量 A 90", "#059669", "#ECFDF5") + "</span>"
        "<span style='margin-left:6px'>" + _badge_html("质量 C 60", "#D97706", "#FFFBEB") + "</span>"
        "<span style='margin-left:6px'>" + _badge_html("本周更新", "#DC2626", "#FEF2F2") + "</span>"
        "<span style='margin-left:6px'>" + _badge_html("30天内", "#059669", "#ECFDF5") + "</span>"
        "<span style='margin-left:6px'>" + _badge_html("已过期", "#6B7280", "#F3F4F6") + "</span>",
        unsafe_allow_html=True,
    )
