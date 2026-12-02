"""
core/vectorstore.py — ChromaDB 向量数据库管理
"""
import chromadb
from chromadb.config import Settings
from langchain_chroma import Chroma
from pathlib import Path
from typing import Optional
from .config import CHROMA_PERSIST_DIR
from .embeddings import get_default_embeddings
from .data_loader import load_jobs_as_documents


def get_chroma_client(persist_dir: str = CHROMA_PERSIST_DIR) -> Chroma:
    """
    获取或创建 ChromaDB 实例
    持久化存储，支持增量更新
    """
    persist_path = Path(persist_dir)
    persist_path.mkdir(parents=True, exist_ok=True)

    embeddings = get_default_embeddings()

    return Chroma(
        client=chromadb.PersistentClient(
            path=str(persist_path),
            settings=Settings(anonymized_telemetry=False),
        ),
        embedding_function=embeddings,
        collection_name="job_descriptions",
    )


def build_job_index(city: Optional[str] = None, keywords: Optional[str] = None) -> Chroma:
    """
    从岗位数据构建向量索引
    """
    print(f"📦 加载岗位数据... (city={city}, keywords={keywords})")
    docs = load_jobs_as_documents(city=city, keywords=keywords)
    print(f"   加载完成: {len(docs)} 条")

    print("🔢 生成向量嵌入...")
    embeddings = get_default_embeddings()

    # text splitter 大文本切分
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        separators=["\n", "。", "，", " ", ""],
    )

    # 拆分文档
    chunked = splitter.split_documents(docs)
    print(f"   切分后: {len(chunked)} 个 chunk")

    # 分批嵌入 + 直接写 ChromaDB
    print("💾 写入 ChromaDB (分批)...")
    import chromadb
    client = chromadb.PersistentClient(
        path=str(CHROMA_PERSIST_DIR),
        settings=Settings(anonymized_telemetry=False),
    )
    # 删除旧 collection 重建
    try:
        client.delete_collection("job_descriptions")
    except Exception:
        pass
    collection = client.create_collection("job_descriptions")

    batch_size = 50
    for i in range(0, len(chunked), batch_size):
        batch = chunked[i:i+batch_size]
        texts = [doc.page_content for doc in batch]
        metas = [doc.metadata for doc in batch]
        ids = [f"doc_{i+j}" for j in range(len(batch))]
        
        # 嵌入
        vectors = embeddings.embed_documents(texts)
        
        # 写入
        collection.add(
            documents=texts,
            embeddings=vectors,
            metadatas=metas,
            ids=ids,
        )
        if (i // batch_size + 1) % 5 == 0:
            print(f"   进度: {i+len(batch)}/{len(chunked)}")
    
    print(f"   ✅ 索引构建完成: {collection.count()} 条向量")
    
    # 返回 LangChain Chroma wrapper
    return get_chroma_client()


def load_or_build_index(city: Optional[str] = None, keywords: Optional[str] = None) -> Chroma:
    """
    加载已有索引，若不存在或为空则构建
    """
    persist_path = Path(CHROMA_PERSIST_DIR)
    if persist_path.exists() and any(persist_path.iterdir()):
        db = get_chroma_client()
        if db._collection.count() > 0:
            print(f"📂 加载已有索引: {CHROMA_PERSIST_DIR} ({db._collection.count()} 条)")
            return db
        else:
            print(f"⚠️ 索引为空，重建中...")
    return build_job_index(city=city, keywords=keywords)
