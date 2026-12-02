"""简历匹配器 — 解析简历/岗位，计算技能匹配度和综合推荐分。

MVP 能力：
  - 从简历文本中提取技能
  - 与城市岗位做技能匹配
  - 输出匹配度 + 推荐列表
  - 支持缺失技能分析
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

import pandas as pd
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np

from src.analytics.salary_predictor import SalaryPredictor, TOP_SKILLS


# 扩展技能词典
SKILL_ALIASES = {
    "py": "python", "python3": "python",
    "js": "javascript", "node.js": "nodejs", "node": "nodejs",
    "golang": "go", "golang": "go",
    "k8s": "kubernetes", "kubenetes": "kubernetes",
    "mysql": "mysql", "msyql": "mysql",
    "postgresql": "postgresql", "postgres": "postgresql",
    "mongo": "mongodb", "mongodb": "mongodb",
    "elastic": "elasticsearch", "es": "elasticsearch",
    "sklearn": "scikit-learn", "scikit learn": "scikit-learn",
    "tf": "tensorflow", "pyt": "pytorch",
    "ml": "machine learning", "机器学习": "machine learning",
    "深度学习": "deep learning", "nlp": "nlp",
    "cv": "cv", "计算机视觉": "cv",
    "大模型": "llm", "llm": "llm",
    "aws": "aws", "amazon web services": "aws",
    "aliyun": "aliyun", "阿里云": "aliyun",
    "azure": "azure",
    "docker": "docker", "container": "docker",
    "redis": "redis", "kafka": "kafka",
    "flask": "flask", "django": "django", "fastapi": "fastapi",
    "spring boot": "springboot", "springboot": "springboot",
    "spring": "spring", "vue.js": "vue", "vue": "vue",
    "react": "react", "react.js": "react",
    "html5": "html", "css3": "css",
}


def extract_skills_from_text(text: str) -> set[str]:
    """从简历文本中提取技能关键词"""
    if not text:
        return set()

    text_lower = text.lower()
    # 替换常见符号为空格
    text_clean = re.sub(r"[，、；;|/\\\[\](){}\n\r]+", " ", text_lower)
    words = set(text_clean.split())

    # 合并整词匹配（处理空格）
    text_flat = text_clean.replace(" ", "")
    text_clean_full = text_clean

    found = set()

    # 1. 别名匹配
    for alias, canonical in SKILL_ALIASES.items():
        pattern = r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])"
        if re.search(pattern, text_clean_full):
            found.add(canonical)

    # 2. TOP 50 技能匹配
    for skill in TOP_SKILLS:
        # 直接匹配
        pattern = r"(?<![a-z0-9-])" + re.escape(skill) + r"(?![a-z0-9-])"
        if re.search(pattern, text_clean_full):
            found.add(skill)
        # 无空格版本（如 machine learning → machinelearning）
        if skill.replace(" ", "") in text_flat:
            found.add(skill)

    return found


def extract_skills_from_job(skills_field: Any) -> set[str]:
    """从岗位 skills 字段提取技能"""
    if pd.isna(skills_field) or not skills_field:
        return set()
    try:
        items = json.loads(str(skills_field))
    except (json.JSONDecodeError, TypeError):
        items = str(skills_field).split(",")
    return {str(s).strip().lower() for s in items if str(s).strip()}


class ResumeMatcher:
    """简历 - 岗位匹配器"""

    def __init__(self, jobs_df: Optional[pd.DataFrame] = None):
        self.jobs_df = jobs_df
        self.model: Optional[SentenceTransformer] = None
        self._job_embeddings: Optional[np.ndarray] = None
        self._job_texts: list[str] = []

    def load_jobs(self, jobs_df: pd.DataFrame) -> None:
        """加载岗位数据"""
        self.jobs_df = jobs_df.copy()
        self.jobs_df["_job_skills"] = self.jobs_df["skills"].apply(extract_skills_from_job)

    def _ensure_embedding_model(self) -> SentenceTransformer:
        """懒加载语义模型"""
        if self.model is None:
            self.model = SentenceTransformer("BAAI/bge-small-zh-v1.5")
        return self.model

    def _build_job_text(self, row: pd.Series) -> str:
        """构建岗位文本用于语义匹配"""
        title = str(row.get("title", ""))
        company = str(row.get("company_name", ""))
        industry = str(row.get("industry", ""))
        skills = ",".join(row.get("_job_skills", set()))
        return f"{title} {company} {industry} {skills}".strip()

    def build_job_embeddings(self) -> None:
        """构建岗位语义向量（首次调用）"""
        if self.jobs_df is None or self.jobs_df.empty:
            raise ValueError("岗位数据为空")

        model = self._ensure_embedding_model()
        self._job_texts = [self._build_job_text(row) for _, row in self.jobs_df.iterrows()]
        self._job_embeddings = model.encode(
            self._job_texts, show_progress_bar=True, convert_to_numpy=True,
        )

    def match_resume(
        self,
        resume_text: str,
        city: Optional[str] = None,
        min_match_score: float = 0.0,
        top_k: int = 20,
        use_semantic: bool = True,
    ) -> dict[str, Any]:
        """匹配简历，返回推荐结果"""
        if self.jobs_df is None:
            raise ValueError("请先调用 load_jobs()")

        resume_skills = extract_skills_from_text(resume_text)

        # 过滤城市
        df = self.jobs_df.copy()
        if city and "city" in df.columns:
            df = df[df["city"] == city]

        if df.empty:
            return {
                "resume_skills": list(resume_skills),
                "matched_count": 0,
                "recommendations": [],
                "skill_coverage": 0.0,
            }

        # 计算技能匹配分
        def skill_match_score(job_skills: set[str]) -> float:
            if not job_skills:
                return 0.0
            common = resume_skills & job_skills
            if not resume_skills:
                return 0.0
            # 综合：简历技能覆盖岗位需求的比例 + 岗位需求被简历覆盖的比例
            recall = len(common) / len(job_skills) if job_skills else 0
            precision = len(common) / len(resume_skills) if resume_skills else 0
            if recall + precision == 0:
                return 0.0
            return 2 * recall * precision / (recall + precision)  # F1

        df["skill_match_score"] = df["_job_skills"].apply(skill_match_score)

        # 语义匹配（可选）
        if use_semantic and len(df) > 0:
            if self._job_embeddings is None:
                self.build_job_embeddings()

            # 找到 df 中的行索引在原始 jobs_df 中的位置
            original_indices = df.index.tolist()
            semantic_scores = self._compute_semantic_scores(resume_text, original_indices)
            df["semantic_score"] = semantic_scores
        else:
            df["semantic_score"] = 0.0

        # 综合得分：70% 技能 + 30% 语义
        df["match_score"] = 0.7 * df["skill_match_score"] + 0.3 * df["semantic_score"]

        # 薪资匹配（有薪资的岗位加分）
        if "salary_avg" in df.columns:
            df["salary_score"] = df["salary_avg"].fillna(0) / 30000  # 归一化到 0~1
        else:
            df["salary_score"] = 0.0

        # 公司规模/行业匹配（简单加成）
        df["company_score"] = 0.0
        if "company_size" in df.columns:
            size_bonus = {
                "1000-5000人": 0.05, "5000-10000人": 0.08, "10000人以上": 0.10,
            }
            df["company_score"] = df["company_size"].map(size_bonus).fillna(0)

        df["final_score"] = (
            0.60 * df["match_score"] +
            0.20 * df["salary_score"] +
            0.15 * df["company_score"] +
            0.05 * df.get("is_active", pd.Series([1] * len(df))).fillna(1)
        )

        # 过滤 + 排序
        df = df[df["final_score"] >= min_match_score]
        df = df.sort_values("final_score", ascending=False).head(top_k)

        # 构建推荐结果
        recommendations = []
        for _, row in df.iterrows():
            job_skills = row["_job_skills"]
            matched = resume_skills & job_skills
            missing = job_skills - resume_skills

            recommendations.append({
                "job_id": row.get("id"),
                "title": row.get("title"),
                "company_name": row.get("company_name"),
                "city": row.get("city"),
                "district": row.get("district"),
                "salary_text": row.get("salary_text"),
                "salary_avg": row.get("salary_avg"),
                "experience": row.get("experience"),
                "education": row.get("education"),
                "source": row.get("source"),
                "source_url": row.get("source_url"),
                "match_score": round(row["final_score"], 3),
                "skill_match_score": round(row["skill_match_score"], 3),
                "semantic_score": round(row["semantic_score"], 3),
                "matched_skills": sorted(matched),
                "missing_skills": sorted(missing)[:10],  # 最多展示10个
                "skill_coverage": round(len(matched) / len(job_skills), 2) if job_skills else 0,
            })

        # 技能覆盖统计
        all_required_skills = set()
        for skills in df["_job_skills"]:
            all_required_skills |= skills
        coverage = len(resume_skills & all_required_skills) / len(all_required_skills) if all_required_skills else 0

        return {
            "resume_skills": sorted(resume_skills),
            "matched_count": len(recommendations),
            "recommendations": recommendations,
            "skill_coverage": round(coverage, 3),
            "top_missing_skills": self._top_missing_skills(resume_skills, df),
        }

    def _compute_semantic_scores(self, resume_text: str, original_indices: list[int]) -> list[float]:
        """计算简历与指定岗位的语义相似度"""
        model = self._ensure_embedding_model()
        resume_embedding = model.encode([resume_text], convert_to_numpy=True)

        scores = []
        for idx in original_indices:
            job_emb = self._job_embeddings[idx]
            sim = cosine_similarity(resume_embedding, job_emb.reshape(1, -1))[0][0]
            scores.append(max(0.0, float(sim)))
        return scores

    def _top_missing_skills(
        self, resume_skills: set[str], df: pd.DataFrame, top_n: int = 10
    ) -> list[dict[str, Any]]:
        """统计推荐岗位中简历缺失的高频技能"""
        missing_counts = {}
        for _, row in df.iterrows():
            job_skills = row["_job_skills"]
            for skill in (job_skills - resume_skills):
                missing_counts[skill] = missing_counts.get(skill, 0) + 1

        return [
            {"skill": skill, "count": count}
            for skill, count in sorted(missing_counts.items(), key=lambda x: -x[1])[:top_n]
        ]

    def analyze_skill_gap(self, resume_text: str, target_city: str = "成都") -> dict[str, Any]:
        """分析简历技能与目标城市市场的差距"""
        if self.jobs_df is None:
            raise ValueError("请先调用 load_jobs()")

        df = self.jobs_df[self.jobs_df["city"] == target_city] if "city" in self.jobs_df.columns else self.jobs_df
        resume_skills = extract_skills_from_text(resume_text)

        # 目标城市 TOP 技能
        skill_counts = {}
        for skills in df["_job_skills"]:
            for skill in skills:
                skill_counts[skill] = skill_counts.get(skill, 0) + 1

        top_skills = sorted(skill_counts.items(), key=lambda x: -x[1])[:30]

        # 已掌握 vs 缺失
        my_top_skills = [(skill, cnt) for skill, cnt in top_skills if skill in resume_skills]
        missing_top_skills = [(skill, cnt) for skill, cnt in top_skills if skill not in resume_skills]

        return {
            "target_city": target_city,
            "resume_skills": sorted(resume_skills),
            "top_skills_in_city": [{"skill": s, "count": c} for s, c in top_skills],
            "my_top_skills": [{"skill": s, "count": c} for s, c in my_top_skills],
            "missing_top_skills": [{"skill": s, "count": c} for s, c in missing_top_skills],
        }
