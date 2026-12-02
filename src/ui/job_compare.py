"""岗位对比工具 — 并排对比 2-3 个岗位的详细信息。

对比维度：
  - 基本信息（标题/公司/城市/薪资/经验/学历）
  - 技能要求对比
  - 数据可信度对比
  - 公司实力对比
  - JD 关键词对比
  - 综合评分雷达图
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st

from src.ui.job_quality_badge import add_quality_columns, render_job_badges


def render_job_compare(db_path: str | Path, jobs_all: pd.DataFrame) -> None:
    """渲染岗位对比标签页。"""
    st.subheader("⚖️ 岗位对比")
    st.caption("选择 2-3 个岗位进行并排对比，辅助 offer 决策")

    # 添加质量分
    jobs_all = add_quality_columns(jobs_all)

    # ── 岗位选择 ──
    col_n, col_city = st.columns([1, 1])
    with col_n:
        n_compare = st.radio("对比数量", [2, 3], horizontal=True, key="compare_n")
    with col_city:
        cities = ["全部"] + sorted(jobs_all["city"].dropna().unique().tolist()) if "city" in jobs_all.columns else ["全部"]
        city_filter = st.selectbox("城市筛选", cities, key="compare_city")

    df = jobs_all.copy()
    if city_filter != "全部":
        df = df[df["city"] == city_filter]

    # 搜索框
    search = st.text_input("搜索岗位", placeholder="输入关键词...", key="compare_search")
    if search:
        mask = pd.Series(False, index=df.index)
        for col in ["title", "company_name", "skills"]:
            if col in df.columns:
                mask |= df[col].astype(str).str.contains(search, case=False, na=False)
        df = df[mask]

    if df.empty:
        st.info("没有匹配的岗位。")
        return

    # 按质量分降序
    if "quality_score" in df.columns:
        df = df.sort_values("quality_score", ascending=False)

    # 选择岗位
    selected_ids = []
    for i in range(n_compare):
        options_df = df[~df["id"].isin(selected_ids)] if selected_ids else df
        if options_df.empty:
            st.warning(f"没有更多可选岗位了。")
            break

        options = []
        for _, r in options_df.head(50).iterrows():
            label = f"[{r.get('quality_grade', '?')}] {r.get('title', '?')} @ {r.get('company_name', '?')} · {r.get('city', '?')} · {r.get('salary_text', '')}"
            options.append((label, int(r["id"])))

        col_sel, col_badge = st.columns([3, 1])
        with col_sel:
            selected_label = st.selectbox(
                f"岗位 {i+1}",
                [o[0] for o in options],
                key=f"compare_select_{i}",
            )
            selected_id = next((o[1] for o in options if o[0] == selected_label), None)
            if selected_id:
                selected_ids.append(selected_id)

    if len(selected_ids) < 2:
        st.info("请至少选择 2 个岗位进行对比。")
        return

    st.markdown("---")

    # ── 获取选中岗位数据 ──
    compare_df = jobs_all[jobs_all["id"].isin(selected_ids)].copy()

    # 按选择顺序排列
    compare_df["__order"] = compare_df["id"].map({jid: i for i, jid in enumerate(selected_ids)})
    compare_df = compare_df.sort_values("__order").drop(columns=["__order"])

    # ── 对比表格 ──
    _render_compare_table(compare_df)

    # ── 雷达图 ──
    _render_radar_chart(compare_df)

    # ── 技能对比 ──
    _render_skill_compare(compare_df)

    # ── JD 关键词对比 ──
    _render_jd_keywords(compare_df)


def _render_compare_table(df: pd.DataFrame) -> None:
    """渲染基本信息对比表。"""
    st.markdown("### 📊 基本信息对比")

    rows = []

    # 基本字段
    field_map = [
        ("岗位名称", "title"),
        ("公司", "company_name"),
        ("城市", "city"),
        ("区域", "district"),
        ("薪资", "salary_text"),
        ("月薪(元)", "salary_avg"),
        ("薪月数", "salary_months"),
        ("经验要求", "experience"),
        ("学历要求", "education"),
        ("行业", "industry"),
        ("公司规模", "company_size"),
        ("融资阶段", "financing_stage"),
        ("来源", "source"),
        ("发布时间", "publish_time"),
    ]

    for label, col in field_map:
        if col in df.columns:
            row = {"指标": label}
            for _, r in df.iterrows():
                val = r.get(col)
                if col == "salary_avg" and pd.notna(val) and val > 0:
                    row[f"岗位 {r.name + 1}"] = f"¥{val:,.0f}"
                else:
                    row[f"岗位 {r.name + 1}"] = str(val) if pd.notna(val) else "-"
            rows.append(row)

    # 质量维度
    quality_fields = [
        ("质量评分", "quality_score"),
        ("质量等级", "quality_grade"),
        ("薪资可信度", "salary_confidence"),
        ("新鲜度", "freshness_label"),
        ("薪资真实性分", "quality_salary"),
        ("描述完整度分", "quality_desc"),
        ("公司实力分", "quality_company"),
        ("新鲜度分", "quality_freshness"),
        ("技能匹配分", "quality_skill"),
    ]
    for label, col in quality_fields:
        if col in df.columns:
            row = {"指标": label}
            for _, r in df.iterrows():
                val = r.get(col)
                if isinstance(val, (int, float)) and pd.notna(val):
                    row[f"岗位 {r.name + 1}"] = f"{val:.1f}"
                else:
                    row[f"岗位 {r.name + 1}"] = str(val) if pd.notna(val) else "-"
            rows.append(row)

    compare_table = pd.DataFrame(rows)
    st.dataframe(compare_table, use_container_width=True, hide_index=True)


def _render_radar_chart(df: pd.DataFrame) -> None:
    """渲染质量维度雷达图。"""
    st.markdown("### 📡 质量维度雷达图")

    try:
        import plotly.graph_objects as go

        categories = ["薪资真实性", "描述完整度", "公司实力", "数据新鲜度", "技能匹配"]
        col_map = ["quality_salary", "quality_desc", "quality_company", "quality_freshness", "quality_skill"]

        fig = go.Figure()

        colors = ["#3B82F6", "#EF4444", "#10B981"]

        for i, (_, r) in enumerate(df.iterrows()):
            values = []
            for col in col_map:
                val = r.get(col, 0)
                values.append(float(val) if pd.notna(val) else 0)

            label = f"{r.get('title', '?')[:15]} @ {r.get('company_name', '?')[:10]}"
            fig.add_trace(go.Scatterpolar(
                r=values,
                theta=categories,
                fill="toself",
                name=label[:30],
                line_color=colors[i % len(colors)],
                opacity=0.7,
            ))

        fig.update_layout(
            polar=dict(
                radialaxis=dict(visible=True, range=[0, 20]),
            ),
            height=400,
            margin=dict(t=30, b=0, l=40, r=40),
        )
        st.plotly_chart(fig, use_container_width=True)
    except Exception as e:
        st.warning(f"雷达图渲染失败: {e}")


def _render_skill_compare(df: pd.DataFrame) -> None:
    """渲染技能对比。"""
    st.markdown("### 🔧 技能要求对比")

    import json

    all_skills = set()
    skill_sets = {}

    for _, r in df.iterrows():
        skills_str = r.get("skills", "")
        try:
            skills = json.loads(skills_str) if skills_str else []
        except (json.JSONDecodeError, TypeError):
            skills = [s.strip() for s in str(skills_str).split(",") if s.strip()]

        skill_set = {str(s).strip() for s in skills if s}
        skill_sets[r.name] = skill_set
        all_skills |= skill_set

    if not all_skills:
        st.info("暂无技能数据。")
        return

    # 构建对比矩阵
    rows = []
    for skill in sorted(all_skills):
        row = {"技能": skill}
        for idx, (_, r) in enumerate(df.iterrows()):
            has = skill in skill_sets.get(r.name, set())
            row[f"岗位 {idx + 1}"] = "✅" if has else "—"
        rows.append(row)

    skill_df = pd.DataFrame(rows)
    st.dataframe(skill_df, use_container_width=True, hide_index=True)

    # 韦恩图描述
    if len(skill_sets) == 2:
        sets = list(skill_sets.values())
        s1, s2 = sets[0], sets[1]
        common = s1 & s2
        only1 = s1 - s2
        only2 = s2 - s1
        st.markdown(f"**共有技能** ({len(common)}): {', '.join(sorted(common)) or '无'}")
        st.markdown(f"**仅岗位1** ({len(only1)}): {', '.join(sorted(only1)) or '无'}")
        st.markdown(f"**仅岗位2** ({len(only2)}): {', '.join(sorted(only2)) or '无'}")


def _render_jd_keywords(df: pd.DataFrame) -> None:
    """渲染 JD 关键词对比。"""
    st.markdown("### 📝 JD 关键词对比")

    import re
    from collections import Counter

    # 关键词分类
    keyword_categories = {
        "技术栈": ["python", "java", "go", "rust", "c++", "javascript", "react", "vue",
                   "docker", "kubernetes", "redis", "mysql", "postgresql", "kafka",
                   "hadoop", "spark", "flink", "tensorflow", "pytorch", "llm"],
        "软技能": ["沟通", "协作", "负责", "独立", "主动", "学习", "团队", "抗压",
                   "结果导向", "责任心", "创新", "逻辑"],
        "业务领域": ["金融", "电商", "游戏", "医疗", "教育", "汽车", "物联网",
                     "安全", "云计算", "大数据", "ai", "大模型"],
        "工作内容": ["开发", "设计", "架构", "优化", "维护", "测试", "部署",
                     "文档", "review", "需求分析", "项目管理", " mentoring"],
    }

    for category, keywords in keyword_categories.items():
        st.markdown(f"#### {category}")
        rows = []
        for kw in keywords:
            row = {"关键词": kw}
            for idx, (_, r) in enumerate(df.iterrows()):
                desc = str(r.get("description", "") or "").lower()
                title = str(r.get("title", "") or "").lower()
                skills = str(r.get("skills", "") or "").lower()
                text = f"{desc} {title} {skills}"
                count = text.count(kw.lower())
                row[f"岗位 {idx + 1}"] = f"{count}次" if count > 0 else "—"
            rows.append(row)

        kw_df = pd.DataFrame(rows)
        # 只显示至少有一个岗位命中的行
        mask = kw_df.iloc[:, 1:].apply(lambda x: x != "—").any(axis=1)
        if mask.any():
            st.dataframe(kw_df[mask], use_container_width=True, hide_index=True)
        else:
            st.caption(f"_{category}：暂无匹配_")
