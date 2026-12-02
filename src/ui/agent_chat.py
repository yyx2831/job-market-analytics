"""
src/ui/agent_chat.py — Agent 对话 Tab 页（流式显示推理过程）

与 RAG Tab 的区别：
- RAG：问题 → 向量检索 → LLM 生成答案（单轮，只能查向量库）
- Agent：问题 → LLM 决策调用工具 → 执行工具 → LLM 继续推理 → 多轮工具调用 → 最终答案
- Agent 能调用 7 个工具（搜索/统计/技能/城市/推荐/公司/RAG），能力更强

本页面支持流式显示：
1. LLM 思考过程
2. 工具调用意图
3. 工具执行结果
4. 最终答案
"""
import streamlit as st


def render_agent_chat(db_path):
    """渲染 Agent 对话界面"""
    st.markdown("### 🤖 招聘数据 Agent")
    st.caption("由 Ollama qwen2.5:7b 驱动，支持 7 个工具自主调用：搜索/统计/技能/城市/推荐/公司/RAG")

    # 初始化 session state
    if "agent_instance" not in st.session_state:
        st.session_state.agent_instance = None
    if "agent_messages" not in st.session_state:
        st.session_state.agent_messages = []
    if "agent_streaming" not in st.session_state:
        st.session_state.agent_streaming = False

    # 侧边栏控制
    with st.expander("⚙️ Agent 设置", expanded=False):
        col1, col2 = st.columns(2)
        with col1:
            model = st.selectbox("模型", ["qwen2.5:7b"], index=0)
        with col2:
            max_iter = st.slider("最大迭代次数", 3, 12, 8)

        if st.button("🗑️ 清空对话", use_container_width=True):
            st.session_state.agent_messages = []
            if st.session_state.agent_instance:
                st.session_state.agent_instance.reset()
            st.session_state.agent_streaming = False
            st.rerun()

    # 快速技能推荐入口
    st.markdown("#### 🎯 快速技能推荐")
    st.caption("输入你掌握的技能，直接获取最佳推荐岗位")

    rec_col1, rec_col2, rec_col3 = st.columns([3, 1, 1])
    with rec_col1:
        skills_input = st.text_input(
            "技能",
            placeholder="例如：Python, SQL, 机器学习",
            key="agent_skills_input",
            label_visibility="collapsed",
        )
    with rec_col2:
        rec_city = st.selectbox(
            "城市",
            ["成都", "北京", "上海", "深圳", "杭州", "广州", "武汉", "南京", "西安"],
            key="agent_rec_city",
            label_visibility="collapsed",
        )
    with rec_col3:
        rec_button = st.button("🎯 推荐", type="primary", use_container_width=True)

    if rec_button and skills_input:
        from src.agent.tools import recommend_jobs
        with st.spinner("正在匹配最佳岗位..."):
            rec_result = recommend_jobs(skills_input, city=rec_city, top_n=5)
        st.session_state.agent_messages.append({
            "role": "user",
            "content": f"请帮我基于技能 [{skills_input}] 推荐 {rec_city} 的岗位",
        })
        st.session_state.agent_messages.append({
            "role": "assistant",
            "content": rec_result,
            "tool_calls": [{"tool": "recommend_jobs", "result": rec_result[:200]}],
        })
        st.rerun()

    st.divider()

    # 示例问题
    st.markdown("**示例问题：**")
    example_questions = [
        "成都 Python 岗位薪资多少？需要什么技能？",
        "对比成都、北京、杭州的 AI 算法岗位薪资",
        "我有 Python,SQL,机器学习 的技能，在成都能找什么工作？",
        "成都有哪些公司在招大模型相关岗位？",
        "数据分析师在成都的薪资和技能要求是什么？",
    ]

    cols = st.columns(len(example_questions))
    for i, q in enumerate(example_questions):
        if cols[i].button(q[:12] + "...", key=f"agent_eg_{i}", use_container_width=True):
            st.session_state.agent_input = q
            st.rerun()

    st.divider()

    # 输入框
    question = st.text_input(
        "输入你的问题：",
        placeholder="例如：成都 Python 岗位薪资多少？需要什么技能？",
        key="agent_input",
    )

    # 发送按钮
    col1, col2 = st.columns([1, 5])
    with col1:
        send = st.button("🚀 提问", type="primary", use_container_width=True)

    # 处理问题（流式）
    if send and question and not st.session_state.agent_streaming:
        # 懒加载 Agent
        if st.session_state.agent_instance is None:
            with st.spinner("正在初始化 Agent..."):
                from src.agent.agent import JobMarketAgent

                st.session_state.agent_instance = JobMarketAgent(
                    model=model,
                    max_iterations=max_iter,
                    verbose=False,
                )

        agent = st.session_state.agent_instance
        agent.max_iterations = max_iter
        st.session_state.agent_streaming = True

        # 记录用户消息
        st.session_state.agent_messages.append({
            "role": "user",
            "content": question,
        })

        # 创建新的 assistant 消息容器，用于流式追加
        msg_container = {
            "role": "assistant",
            "content": "",
            "tool_calls": [],
        }
        st.session_state.agent_messages.append(msg_container)

        # 流式执行
        with st.chat_message("assistant"):
            think_placeholder = st.empty()
            tool_placeholder = st.empty()
            result_placeholder = st.empty()
            answer_placeholder = st.empty()

            try:
                for event in agent.chat(question, stream=True):
                    etype = event["type"]
                    content = event["content"]

                    if etype == "think":
                        # 追加思考过程
                        msg_container["content"] += content
                        think_placeholder.markdown(
                            f"💭 **Agent 思考中**\n\n{msg_container['content'][:800]}..."
                            if len(msg_container["content"]) > 800
                            else f"💭 **Agent 思考中**\n\n{msg_container['content']}"
                        )

                    elif etype == "tool":
                        # 显示工具调用
                        msg_container["tool_calls"].append({
                            "tool": content,
                            "result": "",
                        })
                        tool_placeholder.markdown(f"🔧 **正在调用工具**\n\n```\n{content}\n```")

                    elif etype == "result":
                        # 显示工具结果
                        if msg_container["tool_calls"]:
                            msg_container["tool_calls"][-1]["result"] = content
                        result_placeholder.markdown(
                            f"📋 **工具结果**\n\n```\n{content[:1000]}\n```"
                            if len(content) > 1000
                            else f"📋 **工具结果**\n\n```\n{content}\n```"
                        )

                    elif etype == "answer":
                        # 最终答案
                        msg_container["content"] = content
                        think_placeholder.empty()
                        tool_placeholder.empty()
                        result_placeholder.empty()
                        answer_placeholder.markdown(content)

            except Exception as e:
                msg_container["content"] = f"❌ Agent 执行出错：{e}"
                answer_placeholder.error(msg_container["content"])

        st.session_state.agent_streaming = False
        st.rerun()

    # 显示对话历史（非流式状态下）
    if not st.session_state.agent_streaming:
        for msg in st.session_state.agent_messages:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

                # 显示工具调用记录
                tool_calls = msg.get("tool_calls", [])
                if tool_calls:
                    with st.expander(f"🔧 工具调用记录（{len(tool_calls)} 次）"):
                        for i, tc in enumerate(tool_calls):
                            st.markdown(f"**{i+1}. {tc['tool']}**")
                            if tc.get("result"):
                                st.text(tc["result"][:500])

    # 底部说明
    st.divider()
    st.caption("""
    💡 **Agent vs RAG**：
    - **RAG**：问题 → 向量检索 → LLM 生成答案（单轮检索）
    - **Agent**：问题 → LLM 自主决策 → 调用工具 → 多轮推理 → 最终答案
    - Agent 能调用 7 个工具，支持多步推理和复杂分析
    - 完全本地运行，由 Ollama qwen2.5:7b 驱动
    """)
