"""
core/retriever.py — 检索策略
"""
from langchain_core.retrievers import BaseRetriever
from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from typing import List, Optional
from pydantic import Field
from .vectorstore import load_or_build_index
from .config import TOP_K, MAX_CONTEXT_JOBS


class JobRetriever(BaseRetriever):
    """
    岗位数据检索器，支持多策略：
    - 相似度搜索（默认）
    - MMR（最大边际相关，确保多样性）
    - 城市 + 关键词过滤
    """
    city: Optional[str] = Field(default=None)
    keywords: Optional[str] = Field(default=None)
    top_k: int = Field(default=TOP_K)
    use_mmr: bool = Field(default=False)
    mmr_fetch_k: int = Field(default=20)

    _db: Optional[object] = None

    @property
    def db(self):
        if self._db is None:
            self._db = load_or_build_index(city=self.city, keywords=self.keywords)
        return self._db

    def _get_relevant_documents(
        self, query: str, *, run_manager: Optional[CallbackManagerForRetrieverRun] = None
    ) -> List[Document]:
        if self.use_mmr:
            return self.db.max_marginal_relevance_search(
                query, k=self.top_k, fetch_k=self.mmr_fetch_k
            )
        else:
            return self.db.similarity_search(query, k=self.top_k)


def format_context(docs: List[Document], max_jobs: int = MAX_CONTEXT_JOBS) -> str:
    """
    将检索到的文档格式化为 LLM 上下文
    按相关性排序，截取前 max_jobs 条
    """
    if not docs:
        return "（未找到相关岗位数据）"

    chunks = [doc.page_content for doc in docs[:max_jobs]]
    return "\n\n".join(chunks)


def build_retriever(
    city: Optional[str] = None,
    keywords: Optional[str] = None,
    top_k: int = TOP_K,
    use_mmr: bool = True,
) -> JobRetriever:
    return JobRetriever(
        city=city,
        keywords=keywords,
        top_k=top_k,
        use_mmr=use_mmr,
    )
