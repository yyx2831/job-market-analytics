"""AI 面试模拟器 UI — 对话式模拟面试 + 评分报告。"""

from __future__ import annotations

import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import streamlit as st

from src.analytics.interview_simulator import InterviewSimulator


def render_interview_simulator(jobs_df: pd.DataFrame) -> None:
    """AI 面试模拟器标签页。"""

    st.subheader("🎙 AI 面试模拟器")
    st.caption("基于真实岗位数据，模拟多轮技术/行为面试，实时评分，生成面试报告")

    # 初始化
    if "interview_sim" not in st.session_state:
        st.session_state.interview_sim = InterviewSimulator(use_llm=True)
    if "interview_session" not in st.session_state:
        st.session_state.interview_session = None
    if "interview_messages" not in st.session_state:
        st.session_state.interview_messages = []

    sim = st.session_state.interview_sim

    cols = st.columns([1, 2])

    with cols[0]:
        st.markdown("### ⚙️ 面试设置")
        mode = st.radio(
            "面试模式",
            ["technical", "behavioral", "mixed"],
            format_func=lambda x: {"technical": "🔧 技术面试", "behavioral": "🤝 行为面试", "mixed": "🎯 综合面试"}[x],
            key="iv_mode"
        )

        role = st.text_input(
            "目标岗位",
            value="Python后端开发",
            key="iv_role",
            placeholder="如: Python后端开发 / 数据分析师"
        )

        skills_input = st.text_input(
            "考察技能（逗号分隔）",
            value="Python, Django, MySQL, Redis",
            key="iv_skills",
            placeholder="Python, Django, MySQL"
        )

        jd_text = st.text_area(
            "JD描述 (可选)",
            value="",
            height=100,
            key="iv_jd",
            placeholder="粘贴目标岗位的JD文本，面试会更精准"
        )

        max_q = st.slider("问题数量", 3, 12, 6, key="iv_max")

        col_a, col_b = st.columns(2)
        with col_a:
            if st.button("🚀 开始面试", use_container_width=True, type="primary"):
                skills = [s.strip() for s in skills_input.split(",") if s.strip()] if skills_input else []
                session = sim.start_session(
                    role=role,
                    skills=skills,
                    mode=mode,
                    jd_text=jd_text,
                    max_questions=max_q,
                )
                st.session_state.interview_session = session
                st.session_state.interview_messages = [
                    {"role": "system", "content": f"面试开始！岗位: {role}, 模式: {mode}"},
                    {"role": "interviewer", "content": session["current_question"]},
                ]
                st.rerun()

        with col_b:
            if st.button("🔄 重置", use_container_width=True):
                st.session_state.interview_session = None
                st.session_state.interview_messages = []
                st.rerun()

    # ── 面试对话区 ──
    with cols[1]:
        session = st.session_state.interview_session

        if not session:
            st.info("👈 设置面试参数，点击「开始面试」启动模拟")
            st.markdown("#### 💡 提示")
            st.markdown("- **技术面试**: 考察技术原理、架构设计、编码能力")
            st.markdown("- **行为面试**: 考察团队协作、项目管理、软技能")
            st.markdown("- **综合面试**: 技术+行为混合")
            st.markdown("- 如果已运行 Ollama (qwen2.5:7b)，会智能生成更精准的问题")
            return

        # 显示会话状态
        st.caption(
            f"岗位: {session['role']} | 模式: {session['mode']} | "
            f"进度: {session['questions_asked']}/{session['max_questions']}"
        )

        # 对话消息
        chat_container = st.container(height=450)
        with chat_container:
            for msg in st.session_state.interview_messages:
                if msg["role"] == "system":
                    st.info(msg["content"])
                elif msg["role"] == "interviewer":
                    st.chat_message("assistant").write(msg["content"])
                elif msg["role"] == "candidate":
                    st.chat_message("user").write(msg["content"])
                elif msg["role"] == "score":
                    sc = msg.get("score", {})
                    dims = f"技术{sc.get('technical_depth', 0)}|准确{sc.get('accuracy', 0)}|完整{sc.get('completeness', 0)}|清晰{sc.get('clarity', 0)}"
                    st.caption(f"📊 评分: {dims}")
                    st.caption(f"💬 {msg.get('feedback', '')}")

        # 输入区
        if session and session["questions_asked"] < session["max_questions"]:
            answer = st.chat_input("输入你的回答...")
            if answer:
                # 添加回答
                st.session_state.interview_messages.append(
                    {"role": "candidate", "content": answer}
                )

                # 评分
                result = sim.ask(session["session_id"], answer)

                # 反馈
                if "score" in result:
                    st.session_state.interview_messages.append({
                        "role": "score",
                        "score": result["score"],
                        "feedback": result.get("feedback", ""),
                    })

                # 下一个问题
                if result.get("next_question"):
                    st.session_state.interview_messages.append({
                        "role": "interviewer",
                        "content": result["next_question"],
                    })

                if result.get("is_complete"):
                    st.session_state.interview_report = result.get("report")
                    st.session_state.interview_session = None  # 面试结束

                st.rerun()

        # ── 面试报告 ──
        elif session and session["questions_asked"] >= session["max_questions"]:
            st.success("✅ 面试完成！查看报告 👇")

    # ── 面试报告 ──
    if "interview_report" in st.session_state and st.session_state.interview_report:
        report = st.session_state.interview_report
        st.markdown("---")
        st.markdown("## 📊 面试报告")

        c1, c2, c3, c4 = st.columns(4)
        grade_color = {"S": "green", "A": "blue", "B": "orange", "C": "red", "D": "red"}
        with c1:
            st.metric("总分", f"{report['total_score']}/10")
        with c2:
            color = grade_color.get(report.get("grade", "B"), "gray")
            st.markdown(f"**评级**: :{color}-background[{report['grade']}] {report['grade_text']}")
        with c3:
            st.metric("模式", report["mode"])
        with c4:
            st.metric("题数", report["questions_asked"])

        # 维度雷达图
        dim_scores = report.get("dimension_scores", {})
        if dim_scores:
            rubrics = InterviewSimulator.SCORING_RUBRIC
            categories = [rubrics[d]["name"] for d in dim_scores.keys() if d in rubrics]
            values = [dim_scores[d] for d in dim_scores.keys() if d in rubrics]

            fig = go.Figure()
            fig.add_trace(go.Scatterpolar(
                r=values + [values[0]],
                theta=categories + [categories[0]],
                fill="toself",
                name="评分",
                line=dict(color="#1f77b4"),
            ))
            fig.update_layout(
                polar=dict(radialaxis=dict(range=[0, 10])),
                height=300,
                margin=dict(l=40, r=40, t=20, b=20),
            )
            st.plotly_chart(fig, use_container_width=True)

        # 趋势
        trend = report.get("trend", [])
        if trend:
            fig2 = px.line(
                x=list(range(1, len(trend) + 1)),
                y=trend,
                markers=True,
                labels={"x": "题号", "y": "技术深度"},
                title=f"技术深度趋势 — {report.get('trend_text', '')}",
            )
            fig2.update_layout(height=250, margin=dict(l=20, r=20, t=30, b=20))
            st.plotly_chart(fig2, use_container_width=True)

        # 改进建议
        improvements = report.get("improvements", [])
        if improvements:
            st.markdown("#### 🔧 改进建议")
            for imp in improvements:
                st.markdown(f"- {imp}")

        # 答题明细
        detail_scores = report.get("detail_scores", [])
        if detail_scores:
            with st.expander("📋 答题明细"):
                for i, ds in enumerate(detail_scores):
                    sc = ds
                    st.markdown(
                        f"**Q{i+1}**: 技术{sc.get('technical_depth',0)} "
                        f"| 准确{sc.get('accuracy',0)} "
                        f"| 完整{sc.get('completeness',0)} "
                        f"| 清晰{sc.get('clarity',0)}"
                    )
                    if sc.get("improvement"):
                        st.caption(f"  → {sc['improvement']}")

        if st.button("🔄 开始新一轮面试", use_container_width=True):
            st.session_state.interview_report = None
            st.session_state.interview_session = None
            st.session_state.interview_messages = []
            st.rerun()
