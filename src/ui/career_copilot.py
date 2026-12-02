"""求职助手 Tab — JD 解读 + 简历优化 + 面试准备。"""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from src.analytics.career_copilot import CareerCopilot


def render_career_copilot(jobs: pd.DataFrame) -> None:
    """渲染求职助手 Tab。"""
    st.subheader("🎯 求职助手")
    st.caption("JD 智能解读 · 简历定制建议 · 面试题生成 · 技能差距分析")

    copilot = CareerCopilot()

    # ── 子功能选择 ──────────────────────────────────────────────
    mode = st.radio(
        "选择功能",
        ["📋 JD 智能解读", "📝 简历定制建议", "🎤 面试题生成", "📊 技能差距分析"],
        horizontal=True,
        key="copilot_mode",
    )

    if mode == "📋 JD 智能解读":
        _render_jd_analysis(copilot)
    elif mode == "📝 简历定制建议":
        _render_resume_optimize(copilot)
    elif mode == "🎤 面试题生成":
        _render_interview_prep(copilot)
    elif mode == "📊 技能差距分析":
        _render_skill_gap(copilot)

    copilot.close()


# ═══════════════════════════════════════════════════════════════
# JD 智能解读
# ═══════════════════════════════════════════════════════════════

def _render_jd_analysis(copilot: CareerCopilot) -> None:
    """JD 智能解读。"""
    st.markdown("#### 📋 JD 智能解读")
    st.caption("粘贴 JD 文本，自动提取技能要求、工作内容、面试方向")

    jd_text = st.text_area(
        "JD 文本",
        height=200,
        placeholder="粘贴岗位描述...",
        key="jd_input",
    )

    # 也支持从数据库选择已有岗位
    if st.checkbox("从数据库选择已有岗位 JD", key="jd_from_db"):
        import sqlite3
        conn = sqlite3.connect("data/processed/jobs.db")
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, title, company_name, description FROM jobs "
            "WHERE is_active=1 AND description IS NOT NULL AND description != '' "
            "AND city='成都' ORDER BY salary_avg DESC LIMIT 100"
        ).fetchall()
        options = {f"{r['title']} @ {r['company_name']} (#{r['id']})": r for r in rows}
        selected = st.selectbox("选择岗位", list(options.keys()), key="jd_select")
        if selected and st.button("载入 JD", key="jd_load"):
            jd_text = options[selected]["description"] or ""
            st.session_state["jd_input"] = jd_text
        conn.close()

    if st.button("🔍 解读 JD", type="primary", key=f"jd_analyze_btn_{id(jd_text)}"):
        if not jd_text.strip():
            st.warning("请输入 JD 文本")
            return

        with st.spinner("正在解读..."):
            result = copilot.analyze_jd(jd_text)

        if "error" in result:
            st.error(result["error"])
            return

        # 核心信息
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("学历要求", result["education"])
        col2.metric("经验要求", result["experience"])
        col3.metric("JD 质量评分", f"{result['quality']['score']}分 ({result['quality']['level']})")
        col4.metric("JD 长度", f"{result['jd_length']} 字")

        if result.get("salary_range"):
            st.info(f"💰 **薪资范围**: ¥{result['salary_range']['min']:,.0f} ~ ¥{result['salary_range']['max']:,.0f}/月")

        # 技能要求
        col_l, col_r = st.columns(2)
        with col_l:
            st.markdown("##### 🔴 核心技能要求")
            if result["core_skills"]:
                for skill in result["core_skills"]:
                    st.markdown(f"- `{skill}`")
            else:
                st.markdown("未提取到明确技能要求")

        with col_r:
            st.markdown("##### 🟢 加分技能")
            if result["bonus_skills"]:
                for skill in result["bonus_skills"]:
                    st.markdown(f"- `{skill}`")
            else:
                st.markdown("无明确加分项")

        # 软技能 + 工作内容
        col_l2, col_r2 = st.columns(2)
        with col_l2:
            st.markdown("##### 🧠 软技能要求")
            if result["soft_skills"]:
                for skill in result["soft_skills"]:
                    st.markdown(f"- {skill}")
            else:
                st.markdown("无明确软技能要求")

        with col_r2:
            st.markdown("##### 📌 工作内容")
            if result["work_tags"]:
                for tag in result["work_tags"]:
                    st.markdown(f"- {tag}")
            else:
                st.markdown("未提取到工作内容标签")

        # 面试方向
        st.markdown("##### 🎯 面试可能方向")
        for direction in result["interview_directions"]:
            st.markdown(f"- {direction}")

        # JD 质量评估
        st.markdown("##### 📊 JD 质量评估")
        for issue in result["quality"]["issues"]:
            st.markdown(f"- {issue}")


# ═══════════════════════════════════════════════════════════════
# 简历定制建议
# ═══════════════════════════════════════════════════════════════

def _render_resume_optimize(copilot: CareerCopilot) -> None:
    """简历定制建议。"""
    st.markdown("#### 📝 简历定制建议")
    st.caption("输入简历 + JD，生成针对性优化建议（不直接生成简历）")

    col_l, col_r = st.columns(2)
    with col_l:
        resume_text = st.text_area(
            "你的简历",
            height=300,
            placeholder="粘贴简历文本...",
            key="resume_input",
        )
    with col_r:
        jd_text = st.text_area(
            "目标岗位 JD",
            height=300,
            placeholder="粘贴岗位描述...",
            key="resume_jd_input",
        )

    if st.button("🔄 分析匹配度", type="primary", key="resume_optimize_btn"):
        if not resume_text.strip() or not jd_text.strip():
            st.warning("请输入简历和 JD 文本")
            return

        with st.spinner("正在分析匹配度..."):
            result = copilot.optimize_resume(resume_text, jd_text)

        if "error" in result:
            st.error(result["error"])
            return

        # 匹配度
        score = result["total_score"]
        if score >= 80:
            st.success(f"🎯 **匹配度: {score}%** — 高度匹配！")
        elif score >= 50:
            st.warning(f"🎯 **匹配度: {score}%** — 部分匹配，有提升空间")
        else:
            st.error(f"🎯 **匹配度: {score}%** — 匹配度较低，建议补充相关技能")

        # 详细匹配
        col1, col2, col3 = st.columns(3)
        col1.metric("核心技能匹配", f"{result['match_score']}%")
        col2.metric("加分项匹配", f"{result['bonus_score']}%")
        col3.metric("综合评分", f"{result['total_score']}%")

        # 技能详情
        col_l2, col_r2 = st.columns(2)
        with col_l2:
            if result["matched_skills"]:
                st.markdown("##### ✅ 已匹配技能")
                for s in result["matched_skills"]:
                    st.markdown(f"- `{s}`")

            if result["bonus_matched"]:
                st.markdown("##### 🌟 加分项已覆盖")
                for s in result["bonus_matched"]:
                    st.markdown(f"- `{s}`")

        with col_r2:
            if result["missing_skills"]:
                st.markdown("##### ⚠️ 缺失技能")
                for s in result["missing_skills"]:
                    st.markdown(f"- `{s}`")

            if result["extra_skills"]:
                st.markdown("##### ➕ 额外技能（简历有但 JD 未要求）")
                for s in result["extra_skills"]:
                    st.markdown(f"- `{s}`")

        # 关键词密度
        if result["keyword_density"]:
            st.markdown("##### 📊 关键词密度")
            density_data = [{"技能": k, "出现次数": v} for k, v in result["keyword_density"].items()]
            st.dataframe(pd.DataFrame(density_data), use_container_width=True, hide_index=True)

        # 修改建议
        st.markdown("##### 💡 修改建议")
        for suggestion in result["suggestions"]:
            st.markdown(suggestion)

        # 亮点方向
        if result["highlight_directions"]:
            st.markdown("##### ⭐ 亮点提炼方向")
            for direction in result["highlight_directions"]:
                st.markdown(f"- {direction}")


# ═══════════════════════════════════════════════════════════════
# 面试题生成
# ═══════════════════════════════════════════════════════════════

def _render_interview_prep(copilot: CareerCopilot) -> None:
    """面试题生成。"""
    st.markdown("#### 🎤 面试题生成")
    st.caption("从 JD 或技能列表生成可能的面试题")

    col1, col2 = st.columns(2)
    with col1:
        use_jd = st.checkbox("从 JD 提取技能", value=True, key="iv_use_jd")
        jd_text = st.text_area(
            "JD 文本",
            height=150,
            placeholder="粘贴 JD（可选）...",
            key="iv_jd",
        )
    with col2:
        skills_text = st.text_input(
            "技能列表（逗号分隔）",
            value="Python, Docker, Kubernetes",
            key="iv_skills",
            disabled=use_jd,
        )
        focus_level = st.selectbox(
            "难度级别",
            ["mixed", "基础", "中级", "高级"],
            key="iv_level",
        )

    if st.button("🎤 生成面试题", type="primary", key="iv_gen_btn"):
        with st.spinner("正在生成面试题..."):
            if use_jd and jd_text.strip():
                result = copilot.generate_interview_questions(
                    jd_text=jd_text, focus_level=focus_level
                )
            else:
                skills = [s.strip() for s in skills_text.split(",") if s.strip()]
                result = copilot.generate_interview_questions(
                    skills=skills, focus_level=focus_level
                )

        if not result["technical_questions"]:
            st.warning("未生成面试题，请检查输入")
            return

        # 概览
        col1, col2, col3 = st.columns(3)
        col1.metric("技术题", f"{result['total_questions']} 题")
        col2.metric("行为题", f"{len(result['behavioral_questions'])} 题")
        col3.metric("覆盖技能", f"{len(result['by_skill'])} 个")

        # 按技能分布
        st.markdown("##### 📊 按技能分布")
        dist_data = [{"技能": k, "题数": v} for k, v in result["by_skill"].items()]
        st.dataframe(pd.DataFrame(dist_data), use_container_width=True, hide_index=True)

        # 技术面试题
        st.markdown("##### 🔧 技术面试题")
        level_emoji = {"基础": "🟢", "中级": "🟡", "高级": "🔴"}
        for i, q in enumerate(result["technical_questions"], 1):
            emoji = level_emoji.get(q["level"], "⚪")
            st.markdown(f"**{i}.** {emoji} `[{q['level']}]` `{q['skill']}` — {q['question']}")

        # 行为面试题
        st.markdown("##### 🗣️ 行为面试题")
        for i, q in enumerate(result["behavioral_questions"], 1):
            st.markdown(f"**{i}.** {q}")


# ═══════════════════════════════════════════════════════════════
# 技能差距分析
# ═══════════════════════════════════════════════════════════════

def _render_skill_gap(copilot: CareerCopilot) -> None:
    """技能差距分析。"""
    st.markdown("#### 📊 技能差距分析")
    st.caption("分析简历与 JD 的技能差距，给出补齐建议")

    col_l, col_r = st.columns(2)
    with col_l:
        resume_text = st.text_area(
            "你的简历",
            height=200,
            placeholder="粘贴简历文本...",
            key="gap_resume",
        )
    with col_r:
        jd_text = st.text_area(
            "目标岗位 JD",
            height=200,
            placeholder="粘贴岗位描述...",
            key="gap_jd",
        )

    city = st.selectbox("分析城市", ["成都", "北京", "上海", "杭州", "深圳"], key="gap_city")

    if st.button("📊 分析差距", type="primary", key="gap_btn"):
        if not resume_text.strip() or not jd_text.strip():
            st.warning("请输入简历和 JD 文本")
            return

        with st.spinner("正在分析..."):
            result = copilot.analyze_skill_gap(resume_text, jd_text, city=city)

        st.info(f"📋 **{result['summary']}**")

        if not result["missing_skills"]:
            st.success("🎉 技能完全匹配 JD 要求！")
            return

        # 市场需求
        st.markdown("##### 📈 缺失技能的市场需求")
        market_data = []
        for m in result.get("market_info", []):
            market_data.append({
                "技能": m["skill"],
                "市场需求(岗位数)": m["market_demand"],
                "均薪": f"¥{m['avg_salary']:,.0f}" if m["avg_salary"] > 0 else "—",
                "优先级": m["priority"],
            })
        if market_data:
            st.dataframe(pd.DataFrame(market_data), use_container_width=True, hide_index=True)

        # 学习建议
        st.markdown("##### 📚 学习路径建议")
        for s in result.get("learn_suggestions", []):
            st.markdown(f"- **{s['skill']}**: {s['path']}")

        # 原有建议
        if result.get("suggestions"):
            st.markdown("##### 💡 其他建议")
            for suggestion in result["suggestions"]:
                st.markdown(f"- {suggestion}")
