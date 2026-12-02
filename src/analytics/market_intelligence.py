"""市场智能分析引擎 — 多维度城市/行业/技能深度分析。

能力：
  1. 技能披露比较优势 (RCA) — 各城市哪些技能比全国平均更专精
  2. 行业×城市薪资矩阵 — 找出"行业高薪+城市低成本"机会
  3. 新兴/高增长技能检测 — 最近新增岗位中高频出现、低频存量的技能
  4. 城市特色标签 — 基于技能分布特征给城市打标签
  5. 岗位质量评分 — 综合薪资/公司/技能/描述的多维质量评估

用法:
  from src.analytics.market_intelligence import MarketIntelligence
  mi = MarketIntelligence()
  rca = mi.skill_rca("成都")        # 成都技能比较优势
  hot = mi.emerging_skills()        # 新兴技能检测
  matrix = mi.industry_salary_matrix()  # 行业×城市薪资矩阵
  tags = mi.city_tags("成都")        # 城市特色标签
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

import numpy as np

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "processed" / "jobs.db"


class MarketIntelligence:
    """市场智能分析 — 多维度城市/行业/技能深度分析"""

    def __init__(self, db_path: str | Path = DEFAULT_DB):
        self.db_path = str(db_path)

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _parse_skills(self, skills_str: str | None) -> list[str]:
        """解析技能字段 → 小写技能列表"""
        if not skills_str or skills_str in ("null", "[]"):
            return []
        try:
            items = json.loads(skills_str)
            return [str(s).strip().lower() for s in items if s and str(s).strip() != ""]
        except (json.JSONDecodeError, TypeError):
            return [
                s.strip().lower()
                for s in str(skills_str).split(",")
                if s.strip() and s.strip().lower() != "null"
            ]

    # ── 1. 技能披露比较优势 (RCA) ──

    def skill_rca(
        self, city: str, min_skill_count: int = 10, top_n: int = 20
    ) -> dict[str, Any]:
        """计算城市技能的 RCA (Revealed Comparative Advantage)。

        RCA > 1 表示该技能在此城市比全国更"专精"（供给密度高于平均）。
        公式: RCA = (city_skill_share) / (national_skill_share)

        返回 TOP N 具有比较优势的技能（按 RCA 降序）。
        """
        conn = self._get_conn()

        # 城市技能计数
        city_rows = conn.execute(
            "SELECT skills FROM jobs WHERE is_active=1 AND city=? AND skills IS NOT NULL",
            (city,),
        ).fetchall()

        city_skill_counts: Counter = Counter()
        city_total = len(city_rows)
        for r in city_rows:
            for sk in self._parse_skills(r["skills"]):
                city_skill_counts[sk] += 1

        # 全国技能计数
        natl_rows = conn.execute(
            "SELECT skills FROM jobs WHERE is_active=1 AND skills IS NOT NULL"
        ).fetchall()
        natl_skill_counts: Counter = Counter()
        natl_total = len(natl_rows)
        for r in natl_rows:
            for sk in self._parse_skills(r["skills"]):
                natl_skill_counts[sk] += 1

        conn.close()

        # 计算 RCA
        rca_scores: dict[str, float] = {}
        for skill, city_cnt in city_skill_counts.items():
            if city_cnt < min_skill_count:
                continue
            natl_cnt = natl_skill_counts.get(skill, 0)
            if natl_cnt == 0:
                continue
            city_share = city_cnt / city_total if city_total else 0
            natl_share = natl_cnt / natl_total if natl_total else 1
            if natl_share > 0:
                rca = city_share / natl_share
                rca_scores[skill] = round(rca, 3)

        # 降序排列
        sorted_rca = sorted(rca_scores.items(), key=lambda x: -x[1])
        top = sorted_rca[:top_n]

        return {
            "city": city,
            "city_jobs": city_total,
            "national_jobs": natl_total,
            "top_specializations": [
                {"skill": sk, "rca": rca, "city_count": city_skill_counts[sk]}
                for sk, rca in top
            ],
            "rca_threshold_1": len([s for s in sorted_rca if s[1] > 1]),
            "rca_threshold_15": len([s for s in sorted_rca if s[1] > 1.5]),
        }

    # ── 2. 行业×城市薪资矩阵 ──

    def industry_salary_matrix(
        self, top_cities: int = 10, top_industries: int = 10
    ) -> dict[str, Any]:
        """构建行业×城市薪资热力图矩阵。

        目标：找出"行业高薪 + 城市低生活成本"的机会组合。
        """
        conn = self._get_conn()

        # 城市-行业交集
        rows = conn.execute(
            """SELECT city, industry, COUNT(*) as cnt, ROUND(AVG(salary_avg)) as avg_sal
               FROM jobs WHERE is_active=1 AND salary_avg > 0
               AND city IS NOT NULL AND industry IS NOT NULL
               GROUP BY city, industry HAVING cnt >= 5
               ORDER BY city, industry"""
        ).fetchall()

        conn.close()

        # 组织为矩阵
        cities = sorted(set(r["city"] for r in rows))
        industries = sorted(set(r["industry"] for r in rows))

        # 取 TOP N 城市和行业（按岗位数）
        city_job_counts = defaultdict(int)
        ind_job_counts = defaultdict(int)
        matrix_data: dict[str, dict[str, dict]] = {}

        for r in rows:
            city_job_counts[r["city"]] += r["cnt"]
            ind_job_counts[r["industry"]] += r["cnt"]
            if r["city"] not in matrix_data:
                matrix_data[r["city"]] = {}
            matrix_data[r["city"]][r["industry"]] = {
                "count": r["cnt"],
                "avg_salary": r["avg_sal"],
            }

        top_c = sorted(city_job_counts, key=city_job_counts.get, reverse=True)[:top_cities]
        top_i = sorted(ind_job_counts, key=ind_job_counts.get, reverse=True)[:top_industries]

        # 构建矩阵
        matrix: list[dict] = []
        for city in top_c:
            row_data = {"city": city, "total_jobs": city_job_counts[city]}
            for ind in top_i:
                cell = matrix_data.get(city, {}).get(ind)
                row_data[ind] = (
                    {"count": cell["count"], "avg_salary": cell["avg_salary"]}
                    if cell
                    else None
                )
            matrix.append(row_data)

        return {
            "cities": top_c,
            "industries": top_i,
            "matrix": matrix,
        }

    # ── 3. 新兴/高增长技能检测 ──

    def emerging_skills(
        self,
        city: str | None = None,
        days_recent: int = 30,
        min_new_count: int = 5,
        growth_threshold: float = 1.3,
        top_n: int = 20,
    ) -> dict[str, Any]:
        """检测新兴/高增长技能。

        定义：最近 days_recent 天新增岗位中出现频次较高、
        但在全量岗位中占比仍然较低的技能（即正在快速增长的技能）。
        """
        conn = self._get_conn()
        cutoff = (datetime.now() - timedelta(days=days_recent)).strftime("%Y-%m-%d")

        city_filter = "AND city=?" if city else ""
        city_params = (city,) if city else ()

        # 近期新增岗位
        recent_rows = conn.execute(
            f"SELECT skills FROM jobs WHERE is_active=1 AND crawl_time >= ? {city_filter} AND skills IS NOT NULL",
            (cutoff, *city_params),
        ).fetchall()

        # 历史存量（截止 cutoff 之前）
        hist_rows = conn.execute(
            f"SELECT skills FROM jobs WHERE is_active=1 AND (crawl_time < ? OR crawl_time IS NULL) {city_filter} AND skills IS NOT NULL",
            (cutoff, *city_params),
        ).fetchall()

        recent_total = len(recent_rows)
        hist_total = len(hist_rows)

        if recent_total < min_new_count:
            conn.close()
            return {
                "warning": f"近期新增岗位不足 ({recent_total}), 需要至少 {min_new_count} 条",
                "recent_total": recent_total,
                "hist_total": hist_total,
                "emerging": [],
            }

        # 统计技能频次
        recent_skills: Counter = Counter()
        for r in recent_rows:
            for sk in self._parse_skills(r["skills"]):
                recent_skills[sk] += 1

        hist_skills: Counter = Counter()
        for r in hist_rows:
            for sk in self._parse_skills(r["skills"]):
                hist_skills[sk] += 1

        conn.close()

        # 计算增长倍数
        emerging: list[dict] = []
        for skill, recent_cnt in recent_skills.most_common():
            hist_cnt = hist_skills.get(skill, 0)
            recent_share = recent_cnt / recent_total if recent_total else 0
            hist_share = (
                hist_cnt / hist_total if hist_total else 0.0001
            )  # 避免除零

            if hist_share == 0:
                growth_ratio = float("inf")  # 全新技能！
            else:
                growth_ratio = recent_share / hist_share

            if growth_ratio >= growth_threshold or (
                hist_cnt == 0 and recent_cnt >= min_new_count
            ):
                emerging.append(
                    {
                        "skill": skill,
                        "recent_count": recent_cnt,
                        "hist_count": hist_cnt,
                        "recent_share": round(recent_share, 4),
                        "hist_share": round(hist_share, 4),
                        "growth_ratio": (
                            round(growth_ratio, 2)
                            if growth_ratio != float("inf")
                            else 999.0
                        ),
                        "is_new": hist_cnt == 0,
                    }
                )

        # 按增长倍数排序
        emerging.sort(key=lambda x: (-x["growth_ratio"], -x["recent_count"]))
        top = emerging[:top_n]

        return {
            "city": city or "全国",
            "recent_total": recent_total,
            "hist_total": hist_total,
            "days_window": days_recent,
            "emerging": top,
            "total_emerging": len(emerging),
        }

    # ── 4. 城市特色标签 ──

    def city_tags(self, city: str) -> dict[str, Any]:
        """给城市打特色标签 — 基于技能/行业/薪资的分布特征。

        标签类别:
          - 技能标签: 基于 RCA 的比较优势技能
          - 行业标签: 该城市占比最高的行业
          - 薪资标签: 基于分位数的薪资水平分类
          - 人才标签: 经验/学历分布特征
        """
        conn = self._get_conn()

        # 1. 技能 RCA 标签
        rca_result = self.skill_rca(city, min_skill_count=5, top_n=10)
        skill_tags = [
            s["skill"] for s in rca_result["top_specializations"] if s["rca"] > 1.2
        ][:5]

        # 2. 行业占比标签
        ind_rows = conn.execute(
            """SELECT industry, COUNT(*) as cnt
               FROM jobs WHERE is_active=1 AND city=? AND industry IS NOT NULL
               GROUP BY industry ORDER BY cnt DESC LIMIT 5""",
            (city,),
        ).fetchall()
        city_total = sum(r["cnt"] for r in ind_rows)
        industry_tags = [
            f"{r['industry']}({r['cnt']*100//city_total}%)" for r in ind_rows
        ][:3]

        # 3. 薪资水平标签
        sal_row = conn.execute(
            """SELECT ROUND(AVG(salary_avg)) as avg_sal,
                      ROUND(AVG(CASE WHEN salary_predicted=0 THEN salary_avg END)) as avg_real
               FROM jobs WHERE is_active=1 AND city=? AND salary_avg > 0""",
            (city,),
        ).fetchone()
        avg_sal = sal_row["avg_sal"] or 0
        avg_real = sal_row["avg_real"] or 0

        # 全国均薪对比
        natl_avg = conn.execute(
            "SELECT ROUND(AVG(salary_avg)) FROM jobs WHERE is_active=1 AND salary_avg > 0"
        ).fetchone()[0]

        salary_ratio = avg_sal / natl_avg if natl_avg else 1
        salary_tags = []
        if salary_ratio > 1.1:
            salary_tags.append(f"高薪城市(全国均薪的{salary_ratio:.1%})")
        elif salary_ratio < 0.9:
            salary_tags.append(f"性价比城市(全国均薪的{salary_ratio:.1%})")
        else:
            salary_tags.append(f"中位薪资(全国均薪的{salary_ratio:.1%})")

        if avg_real > 0:
            real_ratio = avg_real / natl_avg if natl_avg else 1
            salary_tags.append(f"真实均薪¥{avg_real:,.0f}(全国{real_ratio:.1%})")

        # 4. 经验/学历特征
        exp_rows = conn.execute(
            """SELECT experience, COUNT(*) as cnt
               FROM jobs WHERE is_active=1 AND city=? AND experience IS NOT NULL
               GROUP BY experience ORDER BY cnt DESC LIMIT 5""",
            (city,),
        ).fetchall()
        exp_total = sum(r["cnt"] for r in exp_rows)
        exp_tags = [
            f"{r['experience']}({r['cnt']*100//exp_total}%)" for r in exp_rows[:3]
        ]

        edu_rows = conn.execute(
            """SELECT education, COUNT(*) as cnt
               FROM jobs WHERE is_active=1 AND city=? AND education IS NOT NULL
               GROUP BY education ORDER BY cnt DESC LIMIT 3""",
            (city,),
        ).fetchall()

        conn.close()

        # 综合标签
        all_tags = []
        all_tags.append({"category": "💰薪资", "tags": salary_tags})
        if skill_tags:
            all_tags.append({"category": "🔧技能", "tags": skill_tags})
        if industry_tags:
            all_tags.append({"category": "🏭行业", "tags": industry_tags})
        all_tags.append({"category": "📊经验", "tags": exp_tags})
        if edu_rows:
            all_tags.append(
                {
                    "category": "🎓学历",
                    "tags": [f"{r['education']}({r['cnt']}岗)" for r in edu_rows],
                }
            )

        return {
            "city": city,
            "avg_salary": avg_sal,
            "salary_vs_national": round(salary_ratio, 3),
            "tags": all_tags,
        }

    # ── 5. 岗位质量评分 ──

    def job_quality_score(self, job_id: int) -> dict[str, Any]:
        """对单个岗位进行多维质量评估。

        维度:
          - 薪资质量: 高于城市同岗位均薪的程度
          - 描述质量: 描述长度、结构化程度
          - 公司质量: 公司规模 + 融资阶段加权
          - 技能质量: 技能数量 + 技术栈深度
        """
        conn = self._get_conn()
        row = conn.execute(
            """SELECT id, title, city, company_name, company_size, financing_stage,
                      salary_avg, skills, description, experience, education
               FROM jobs WHERE id=?""",
            (job_id,),
        ).fetchone()

        if not row:
            conn.close()
            return {"error": f"岗位 {job_id} 不存在"}

        scores: dict[str, dict] = {}

        # 薪资质量: 在城市同 title 关键词中的分位
        title_kw = row["title"] or ""
        city = row["city"]
        sal = row["salary_avg"] or 0

        if sal > 0 and city:
            sim_rows = conn.execute(
                """SELECT salary_avg FROM jobs WHERE is_active=1 AND city=?
                   AND title LIKE ? AND salary_avg > 0""",
                (city, f"%{title_kw[:4]}%"),
            ).fetchall()
            sim_sals = [r["salary_avg"] for r in sim_rows if r["salary_avg"]]
            if sim_sals:
                percentile = sum(1 for s in sim_sals if s < sal) / len(sim_sals)
                scores["salary"] = {
                    "score": min(100, round(percentile * 100)),
                    "percentile": round(percentile * 100),
                    "avg_benchmark": round(np.mean(sim_sals)),
                    "median_benchmark": round(np.median(sim_sals)),
                }
            else:
                scores["salary"] = {"score": 50, "detail": "无对比数据"}

        # 描述质量
        desc = row["description"] or ""
        desc_len = len(desc)
        has_requirements = "要求" in desc or "职责" in desc or "任职" in desc
        has_structured = desc.count("\n") > 3 or "1." in desc
        desc_score = min(100, desc_len / 5 + (20 if has_requirements else 0) + (15 if has_structured else 0))
        scores["description"] = {
            "score": round(desc_score),
            "length": desc_len,
            "has_requirements": has_requirements,
            "is_structured": has_structured,
        }

        # 公司质量
        size_score = {
            "10000人以上": 100, "5000-10000人": 90, "1000-5000人": 80,
            "500-1000人": 60, "150-500人": 45, "50-150人": 30, "少于50人": 15,
        }
        stage_bonus = {
            "已上市": 20, "D轮及以上": 15, "C轮": 10, "B轮": 5,
        }
        company_score = size_score.get(row["company_size"] or "", 20)
        company_score += stage_bonus.get(row["financing_stage"] or "", 0)
        scores["company"] = {
            "score": min(100, company_score),
            "size": row["company_size"],
            "stage": row["financing_stage"],
        }

        # 技能质量
        skills = self._parse_skills(row["skills"])
        skill_count = len(skills)
        # 技术深度: 高价值技能加权
        high_value = {"kubernetes", "docker", "redis", "kafka", "spark",
                      "tensorflow", "pytorch", "go", "rust", "c++", "llm"}
        advanced_count = sum(1 for s in skills if s.lower() in high_value)
        skill_score = min(100, skill_count * 10 + advanced_count * 15)
        scores["skills"] = {
            "score": min(100, skill_score),
            "count": skill_count,
            "advanced_count": advanced_count,
        }

        conn.close()

        # 综合评分 - 加权平均
        weights = {"salary": 0.35, "description": 0.15, "company": 0.25, "skills": 0.25}
        total = sum(
            scores[k]["score"] * weights[k]
            for k in weights
            if k in scores
        )
        total = round(total)

        return {
            "job_id": job_id,
            "title": row["title"],
            "company": row["company_name"],
            "city": row["city"],
            "total_score": total,
            "grade": self._grade(total),
            "dimensions": scores,
        }

    def _grade(self, score: float) -> str:
        if score >= 85:
            return "A+"
        elif score >= 75:
            return "A"
        elif score >= 65:
            return "B"
        elif score >= 50:
            return "C"
        else:
            return "D"
