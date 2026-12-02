"""技能薪资 ROI 计算器 — 基于市场数据计算学习新技能的薪资回报。

核心逻辑:
  1. 对比"拥有技能A+目标技能" vs "只有技能A"的薪资差异
  2. 结合学习难度（用技能稀有度/出现频率评估）
  3. 考虑技能共现关系（学了之后能不能用到更多岗位）

用法:
  from src.analytics.skill_roi import SkillROI
  roi = SkillROI()
  result = roi.calculate(["python", "sql"], city="成都", top_n=10)
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "processed" / "jobs.db"


class SkillROI:
    """技能薪资ROI计算器 — 帮你选择最有"钱途"的技能投入。"""

    def __init__(self, db_path: str | Path = DEFAULT_DB):
        self.db_path = str(db_path)
        self._cache: dict[str, Any] = {}

    def _get_conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _parse_skills(self, raw: str | None) -> set[str]:
        if not raw or raw in ("null", "[]", ""):
            return set()
        try:
            items = json.loads(raw)
            return {str(s).strip().lower() for s in items if s and str(s).strip()}
        except (json.JSONDecodeError, TypeError):
            return {
                s.strip().lower()
                for s in str(raw).split(",")
                if s.strip() and s.strip().lower() != "null"
            }

    def _load_skill_data(
        self, city: str | None = None
    ) -> list[tuple[set[str], float, int]]:
        """加载技能-薪资数据 (skills_set, salary, count_for_grouping)。"""
        cache_key = f"skill_data_{city or 'all'}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        conn = self._get_conn()
        q = (
            "SELECT skills, salary_avg FROM jobs "
            "WHERE is_active=1 AND skills IS NOT NULL AND salary_avg > 0"
        )
        params: tuple = ()
        if city:
            q += " AND city=?"
            params = (city,)

        rows = conn.execute(q, params).fetchall()
        conn.close()

        data = [(self._parse_skills(r[0]), r[1], 0) for r in rows]
        self._cache[cache_key] = data
        return data

    # ── 核心：ROI 计算 ──

    def calculate(
        self,
        current_skills: list[str],
        city: str | None = None,
        top_n: int = 15,
        min_overlap: int = 5,
        exclude_current: bool = True,
    ) -> dict[str, Any]:
        """计算学习新技能的薪资 ROI。

        参数:
          current_skills: 当前已掌握的技能列表
          city: 限定城市（None=全国）
          top_n: 返回TOP N推荐
          min_overlap: 目标技能至少与当前技能共现 min_overlap 次才纳入计算
          exclude_current: 是否排除用户已有技能

        返回:
          {
            "current_skills": [...],
            "baseline_salary": 当前技能组合的均薪,
            "recommendations": [
              {
                "skill": "目标技能",
                "salary_with": 掌握后均薪,
                "salary_gain": 薪资提升额,
                "gain_pct": 提升百分比,
                "job_count": 含此技能的岗位数,
                "overlap_count": 与当前技能共现数,
                "roi_score": 综合ROI分,
                "difficulty": "低/中/高",
                "co_skills": ["经常同时出现的技能"],
              }
            ]
          }
        """
        current_set = {s.strip().lower() for s in current_skills}
        data = self._load_skill_data(city)

        # 统计：全局技能频率 & 薪资
        global_counts: Counter = Counter()
        global_sals: dict[str, list[float]] = defaultdict(list)
        # 与当前技能共现
        cooccur_counts: Counter = Counter()
        cooccur_sals: dict[str, list[float]] = defaultdict(list)
        # 仅当前技能（无目标技能）的薪资
        baseline_sals: list[float] = []

        for skills_set, sal, *_ in data:
            # 全局统计
            for sk in skills_set:
                global_counts[sk] += 1
                global_sals[sk].append(sal)

            # 检查是否包含当前技能
            has_any_current = bool(skills_set & current_set)
            if has_any_current:
                baseline_sals.append(sal)

                # 共现统计
                other_skills = skills_set - current_set
                for sk in other_skills:
                    cooccur_counts[sk] += 1
                    cooccur_sals[sk].append(sal)

        # baseline
        baseline = np.mean(baseline_sals) if baseline_sals else 0
        total_with_skills = len(baseline_sals)

        # 计算每个候选技能的 ROI
        candidates: list[dict] = []
        for target_skill in sorted(cooccur_counts.keys()):
            if exclude_current and target_skill in current_set:
                continue

            overlap_cnt = cooccur_counts[target_skill]
            if overlap_cnt < min_overlap:
                continue

            # 掌握后的薪资 = 共现岗位的均薪
            salary_with = np.mean(cooccur_sals[target_skill])
            salary_gain = salary_with - baseline
            gain_pct = (salary_gain / baseline * 100) if baseline > 0 else 0

            # 目标技能全局频次
            global_cnt = global_counts.get(target_skill, 0)

            # 难度评分: 出现越少越稀有 = 难度高
            max_freq = max(global_counts.values()) if global_counts else 1
            rarity = 1 - (global_cnt / max_freq)  # 0=超常见, 1=极稀有
            if rarity < 0.25:
                difficulty = "低"
            elif rarity < 0.5:
                difficulty = "中"
            else:
                difficulty = "高"

            # 共现技能 TOP 3（在目标技能的岗位中，除当前技能外最频繁出现的）
            co_skill_counter: Counter = Counter()
            for skills_set, sal, *_ in data:
                if target_skill in skills_set:
                    for sk in (skills_set - current_set - {target_skill}):
                        co_skill_counter[sk] += 1
            top_co = [sk for sk, _ in co_skill_counter.most_common(5)]

            # 综合 ROI 分
            # = salary_gain * (overlap_cnt^0.5) * (1 + gain_pct/200) / (1 + rarity*0.5)
            mass_factor = overlap_cnt ** 0.3  # 样本量权重（对数化）
            gain_factor = 1 + gain_pct / 200  # 涨幅奖励
            difficulty_factor = 1 + rarity * 0.3  # 稀缺技能有小幅加分
            roi_score = abs(salary_gain) * mass_factor * gain_factor * difficulty_factor

            candidates.append({
                "skill": target_skill,
                "salary_with": round(salary_with),
                "salary_gain": round(salary_gain),
                "gain_pct": round(gain_pct, 1),
                "global_count": global_cnt,
                "overlap_count": overlap_cnt,
                "roi_score": round(roi_score, 2),
                "difficulty": difficulty,
                "co_skills": top_co,
            })

        # 按 ROI 分排序
        candidates.sort(key=lambda x: -x["roi_score"])
        top = candidates[:top_n]

        return {
            "current_skills": sorted(current_set),
            "city": city or "全国",
            "total_jobs_with_skills": total_with_skills,
            "baseline_salary": round(baseline),
            "recommendations": top,
            "total_candidates": len(candidates),
        }

    # ── 技能投资组合分析 ──

    def portfolio_analysis(
        self,
        current_skills: list[str],
        city: str | None = None,
    ) -> dict[str, Any]:
        """多维度技能投资组合分析 — 按领域分组推荐。

        将技能分为: 基础增强 / 高薪突破 / 趋势风口 / 互补扩展
        """
        result = self.calculate(current_skills, city=city, top_n=50)

        if not result["recommendations"]:
            return result

        recs = result["recommendations"]

        # 按 ROI 类型分类
        high_gain = [r for r in recs if r["gain_pct"] > 15]  # 涨幅 > 15%
        stable_gain = [r for r in recs if 0 < r["gain_pct"] <= 15]  # 稳健增长
        volume_growth = [r for r in recs if r["overlap_count"] >= 30]  # 岗位覆盖广

        # 按技能属性分组
        infra_skills = {"docker", "kubernetes", "linux", "nginx", "git", "jenkins",
                        "ansible", "terraform", "prometheus", "grafana"}
        data_skills = {"spark", "hadoop", "flink", "hive", "kafka", "airflow",
                       "elasticsearch", "tableau", "powerbi"}
        ai_skills = {"tensorflow", "pytorch", "openai", "transformer", "llm",
                     "langchain", "nlp", "cv", "deep learning", "machine learning"}
        lang_skills = {"go", "rust", "c++", "c#", "typescript", "kotlin", "scala"}
        cloud_skills = {"aws", "azure", "gcp", "aliyun", "cloud", "devops",
                        "terraform", "serverless"}

        def classify(skill_name: str) -> str:
            if skill_name in infra_skills:
                return "基础设施"
            if skill_name in data_skills:
                return "大数据/数据工程"
            if skill_name in ai_skills:
                return "AI/机器学习"
            if skill_name in lang_skills:
                return "编程语言"
            if skill_name in cloud_skills:
                return "云计算"
            return "其他"

        # 分领域聚合 TOP 3
        groups: dict[str, list] = defaultdict(list)
        for r in recs:
            group = classify(r["skill"])
            groups[group].append(r)

        portfolio = {}
        for group, items in groups.items():
            items.sort(key=lambda x: -x["roi_score"])
            portfolio[group] = {
                "top_recommendation": items[0]["skill"] if items else None,
                "avg_gain_pct": round(np.mean([r["gain_pct"] for r in items[:3]]), 1) if items else 0,
                "skills": items[:3],
            }

        result["portfolio"] = portfolio
        return result

    # ── 技能路径规划 ──

    def learning_path(
        self,
        current_skills: list[str],
        target_role: str,
        city: str | None = None,
        steps: int = 3,
    ) -> dict[str, Any]:
        """生成到目标岗位的技能学习路径。

        从当前技能出发，每一步推荐增益最大的技能，逐步逼近目标。
        """
        current_set = {s.strip().lower() for s in current_skills}
        path_steps: list[dict] = []
        acquired = set(current_set)

        for step in range(steps):
            result = self.calculate(
                list(acquired), city=city, top_n=5, exclude_current=True, min_overlap=3
            )
            if not result["recommendations"]:
                break

            best = result["recommendations"][0]
            acquired.add(best["skill"])

            path_steps.append({
                "step": step + 1,
                "skill": best["skill"],
                "new_salary": best["salary_with"],
                "gain": best["salary_gain"],
                "gain_pct": best["gain_pct"],
                "difficulty": best["difficulty"],
            })

        # 最后评估离目标还差什么
        result_final = self.calculate(
            list(acquired), city=city, top_n=20, exclude_current=False
        )

        return {
            "current_skills": sorted(current_set),
            "target_role": target_role,
            "city": city or "全国",
            "path": path_steps,
            "final_skills": sorted(acquired - current_set),
            "final_salary": result_final["baseline_salary"],
            "total_gain": sum(s["gain"] for s in path_steps),
        }
