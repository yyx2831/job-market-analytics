"""
core/data_loader.py — 岗位数据加载与格式化
"""
import sqlite3
from typing import List, Dict, Optional
from pathlib import Path
from .config import JOBS_DB_PATH


def load_jobs(city: Optional[str] = None, keywords: Optional[str] = None, limit: int = 10000) -> List[Dict]:
    """
    从 SQLite 加载岗位数据
    
    Args:
        city: 城市筛选，如 "成都"
        keywords: 关键词筛选（空格分隔）
        limit: 最大条数
    """
    conn = sqlite3.connect(JOBS_DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    sql = "SELECT company_name, city, title, salary_text, skills, experience, education, publish_time, source FROM jobs WHERE 1=1"
    params: list = []

    if city:
        sql += " AND (city = ? OR city LIKE ?)"
        params.extend([city, f"{city}%"])

    if keywords:
        for kw in keywords.split():
            sql += " AND (title LIKE ? OR skills LIKE ? OR company LIKE ?)"
            params.extend([f"%{kw}%", f"%{kw}%", f"%{kw}%"])

    sql += f" ORDER BY publish_time DESC LIMIT ?"
    params.append(limit)

    cur.execute(sql, params)
    rows = cur.fetchall()
    conn.close()

    return [dict(row) for row in rows]


def format_job_text(job: Dict) -> str:
    """将单条岗位转为可读文本（用于 RAG context）"""
    salary = job.get("salary_text", "未标注") or "未标注"
    skills = job.get("skills", "") or ""
    exp = job.get("experience", "不限") or "不限"
    edu = job.get("education", "不限") or "不限"
    source = job.get("source", "") or ""
    time = job.get("publish_time", "") or ""

    return (
        f"【{job['company_name']}】{job['title']} | "
        f"城市：{job['city']} | 薪资：{salary} | "
        f"经验：{exp} | 学历：{edu} | "
        f"技能：{skills} | "
        f"来源：{source} | 发布时间：{time}"
    )


def load_jobs_as_documents(city: Optional[str] = None, keywords: Optional[str] = None) -> List[Dict]:
    """
    加载岗位并格式化为 LangChain Document
    返回: List[Document] with page_content + metadata
    """
    jobs = load_jobs(city=city, keywords=keywords)

    from langchain_core.documents import Document

    docs = []
    for i, job in enumerate(jobs):
        text = format_job_text(job)
        docs.append(Document(
            page_content=text,
            metadata={
                "idx": i,
                "company": job["company_name"],
                "city": job["city"],
                "title": job["title"],
                "salary": job.get("salary_text", "") or "",
                "source": job.get("source", "") or "",
            }
        ))
    return docs


def get_stats() -> Dict:
    """获取数据统计"""
    conn = sqlite3.connect(JOBS_DB_PATH)
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM jobs")
    total = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM jobs WHERE city='成都'")
    cd = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM jobs WHERE salary_text IS NOT NULL AND salary_text != ''")
    with_salary = cur.fetchone()[0]

    conn.close()
    return {
        "total": total,
        "chengdu": cd,
        "with_salary": with_salary,
        "salary_rate": f"{with_salary/total*100:.1f}%",
    }
