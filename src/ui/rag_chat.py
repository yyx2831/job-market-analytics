"""
src/ui/rag_chat.py — RAG 问答 Tab 页
"""
import sys
from pathlib import Path

# 添加 RAG 模块路径（直接导入本地文件）
RAG_PATH = Path(__file__).parent.parent / "rag"
if str(RAG_PATH) not in sys.path:
    sys.path.insert(0, str(RAG_PATH))

import streamlit as st

# 直接从本地 rag 目录导入
from src.rag.config import JOBS_DB_PATH, OLLAMA_MODEL


def render_rag_chat(db_path):
    """渲染 RAG 问答界面"""
    st.markdown("### 💬 岗位智能问答")
    st.caption(f"基于本地 LLM ({OLLAMA_MODEL}) + 10,044 条岗位数据的 RAG 问答系统")
    
    # 初始化 session state
    if "rag_messages" not in st.session_state:
        st.session_state.rag_messages = []
    
    # 城市选择
    col1, col2 = st.columns([3, 1])
    with col1:
        city = st.selectbox(
            "筛选城市",
            ["全部", "成都", "北京", "上海", "深圳", "杭州", "广州", "武汉", "南京", "西安"],
            key="rag_city",
        )
    with col2:
        use_mmr = st.checkbox("多样性检索", value=True, help="MMR 算法确保检索结果多样化")
    
    # 示例问题
    st.markdown("**示例问题：**")
    example_questions = [
        "成都招Python开发的公司有哪些？平均薪资多少？",
        "3年经验的前端在成都能拿多少？",
        "成都大模型/AI岗位多吗？哪些公司在招？",
        "想转AI方向，需要学什么技能？",
        "成都薪资最高的岗位是什么？",
    ]
    
    cols = st.columns(len(example_questions))
    for i, q in enumerate(example_questions):
        if cols[i].button(q[:15] + "...", key=f"eg_{i}", use_container_width=True):
            st.session_state.rag_input = q
            st.rerun()
    
    st.divider()
    
    # 输入框
    question = st.text_input(
        "输入你的问题：",
        placeholder="例如：成都招Python开发的公司有哪些？",
        key="rag_input",
    )
    
    # 发送按钮
    col1, col2, col3 = st.columns([1, 1, 4])
    with col1:
        send = st.button("🔍 提问", type="primary", use_container_width=True)
    with col2:
        if st.button("🗑️ 清空", use_container_width=True):
            st.session_state.rag_messages = []
            st.rerun()
    
    # 处理问题
    if send and question:
        with st.spinner("正在思考..."):
            try:
                from src.rag.rag_chain import build_rag_chain
                
                # 构建问答链
                chain = build_rag_chain(
                    city=None if city == "全部" else city,
                    use_mmr=use_mmr,
                )
                
                # 执行问答
                answer = chain.invoke(question)
                
                # 保存到历史
                st.session_state.rag_messages.append({
                    "role": "user",
                    "content": question,
                })
                st.session_state.rag_messages.append({
                    "role": "assistant",
                    "content": answer,
                })
                
            except Exception as e:
                st.error(f"问答失败：{e}")
    
    # 显示对话历史
    for msg in st.session_state.rag_messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
    
    # 底部说明
    st.divider()
    st.caption("""
    💡 **工作原理**：
    1. 问题 → 向量化 → ChromaDB 检索相似岗位
    2. 检索结果 + 问题 → 本地 LLM (qwen2.5:7b) 生成回答
    3. 完全本地运行，数据不外传
    """)
