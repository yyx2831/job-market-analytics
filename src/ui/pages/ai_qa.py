"""多页应用 — 智能问答页面。

包含：RAG 问答、Agent 对话、LLM 分析、LLM 增强
"""

import streamlit as st

from src.ui import (
    render_rag_chat,
    render_agent_chat,
    render_llm_analysis,
    render_llm_prompts,
    render_interview_simulator,
)
from src.ui.shared_sidebar import apply_shared_filters


def render(jobs_all) -> None:
    """渲染智能问答页面。"""
    jobs = apply_shared_filters(jobs_all, st.session_state["filters"])

    st.header("🤖 智能问答")

    tabs = st.tabs(["💬 RAG 问答", "🧠 Agent 对话", "🧩 LLM 分析", "✨ LLM 增强", "🎙 面试模拟"])

    with tabs[0]:
        render_rag_chat(jobs)
    with tabs[1]:
        render_agent_chat(jobs)
    with tabs[2]:
        render_llm_analysis(jobs)
    with tabs[3]:
        render_llm_prompts(jobs)
    with tabs[4]:
        render_interview_simulator(jobs)
