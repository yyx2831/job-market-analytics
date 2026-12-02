"""
core/rag_chain.py — RAG 主链：检索 → 增强 → 生成
"""
from typing import Optional
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from .retriever import build_retriever, format_context
from .llm_client import get_llm


# ============ System Prompt ============
JOB_RAG_SYSTEM = """你是一个专业的成都招聘市场分析师，对10,044条真实招聘数据了如指掌。
你的职责是根据检索到的岗位数据，用中文准确、专业地回答用户关于就业市场的问题。

【回答原则】
1. 基于数据事实回答，不编造数字
2. 不知道就说"未找到相关数据"，不胡编
3. 回答结构清晰，适当用表格/列表
4. 涉及薪资时注明数据来源和样本量
5. 适当提及成都与全国对比（全国均薪¥14,660）
6. 回答末尾可给出实际可行的建议

【上下文格式】
每个岗位信息格式为：
【公司名】岗位名 | 城市 | 薪资 | 经验 | 学历 | 技能 | 来源 | 发布时间
"""

USER_PROMPT = """【用户问题】
{question}

【检索到的相关岗位】
{context}

请基于以上岗位数据回答问题。如数据不足，说明情况并给出建议。"""


def build_rag_chain(
    city: Optional[str] = None,
    keywords: Optional[str] = None,
    model: Optional[str] = None,
    temperature: float = 0.3,
    use_mmr: bool = True,
):
    """
    构建完整的 RAG Chain

    Returns:
        LangChain Runnable：输入 question，输出 answer
    """
    # 1. 检索器
    retriever = build_retriever(city=city, keywords=keywords, use_mmr=use_mmr)

    # 2. Prompt
    prompt = ChatPromptTemplate.from_messages([
        ("system", JOB_RAG_SYSTEM),
        ("human", USER_PROMPT),
    ])

    # 3. LLM
    llm = get_llm(model=model or "qwen2.5:7b", temperature=temperature)

    # 4. Chain: retriever → format → prompt → llm → parser
    def get_context(question: str) -> str:
        docs = retriever.invoke(question)
        return format_context(docs)

    chain = (
        {
            "question": RunnablePassthrough(),
            "context": get_context,
        }
        | prompt
        | llm
        | StrOutputParser()
    )

    return chain


# ============ 便捷函数 ============
def ask(question: str, city: Optional[str] = None) -> str:
    """
    一句话问答（同步）
    """
    chain = build_rag_chain(city=city)
    return chain.invoke(question)
