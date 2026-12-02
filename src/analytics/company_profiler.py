"""公司画像引擎 — 内部数据聚合 + 招聘行为分析。

能力:
  1. 公司概览（招聘规模 / 薪资 / 城市 / 行业 / 技能）
  2. 招聘趋势（岗位发布时间线）
  3. 技能需求画像（某公司最需要的技能）
  4. 公司对比（多公司横向比较）
  5. 数据质量标记（可疑公司检测）
  6. 行业/规模分层统计

用法:
  from src.analytics.company_profiler import CompanyProfiler
  cp = CompanyProfiler(db_path)
  profile = cp.get_profile("字节跳动")
  comparison = cp.compare(["字节跳动", "腾讯", "网易"])
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np


class CompanyProfiler:
    """公司画像引擎。"""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self._company_index: dict[str, dict] = {}
        self._index_built = False

    # ── 公司排行榜 ───────────────────────────────────────────────

    def rank_companies(
        self,
        city: str | None = None,
        by: str = "count",
        min_listings: int = 3,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        """公司排行榜。

        Args:
            city: 城市筛选
            by: 排行维度 (count | salary | skill_diversity)
            min_listings: 最少岗位数
            limit: 返回数
        """
        conn = sqlite3.connect(str(self.db_path))

        clauses = ["is_active=1"]
        params: list[Any] = []

        if city:
            clauses.append("city = ?")
            params.append(city)

        sql = f"""
            SELECT company_name,
                   COUNT(*) as cnt,
                   AVG(CASE WHEN salary_avg > 0 THEN salary_avg END) as avg_sal,
                   MIN(CASE WHEN salary_min > 0 THEN salary_min END) as min_sal,
                   MAX(salary_max) as max_sal,
                   COUNT(DISTINCT city) as cities_cnt,
                   COUNT(DISTINCT title) as title_diversity,
                   GROUP_CONCAT(DISTINCT industry) as industries
            FROM jobs
            WHERE company_name IS NOT NULL AND company_name != ''
            AND company_size IS NOT NULL AND company_size != ''
            {' AND ' + ' AND '.join(clauses) if clauses else ''}
            GROUP BY company_name
            HAVING cnt >= ?
            ORDER BY cnt DESC
            LIMIT ?
        """
        params.extend([min_listings, limit])
        rows = conn.execute(sql, params).fetchall()
        conn.close()

        result = []
        for r in rows:
            industries = r[7].split(",") if r[7] else []
            # 多值取众数
            industry = max(set(industries), key=industries.count) if industries else "未知"

            result.append({
                "company": r[0],
                "total_jobs": r[1],
                "avg_salary": round(r[2], 0) if r[2] and r[2] > 0 else 0,
                "min_salary": round(r[3], 0) if r[3] and r[3] > 0 else 0,
                "max_salary": r[4] if r[4] else 0,
                "cities": r[5],
                "title_diversity": r[6],
                "main_industry": industry,
            })

        if by == "salary":
            result.sort(key=lambda x: x["avg_salary"], reverse=True)
        elif by == "skill_diversity":
            result.sort(key=lambda x: x["title_diversity"], reverse=True)

        return result[:limit]

    # ── 公司全量画像 ─────────────────────────────────────────────

    def get_profile(self, company_name: str) -> dict[str, Any]:
        """获取单个公司的完整画像。"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row

        rows = conn.execute(
            "SELECT * FROM jobs WHERE is_active=1 AND company_name = ? ORDER BY crawl_time DESC",
            (company_name,),
        ).fetchall()

        if not rows:
            # 模糊搜索
            rows = conn.execute(
                "SELECT * FROM jobs WHERE is_active=1 AND company_name LIKE ? ORDER BY crawl_time DESC",
                (f"%{company_name}%",),
            ).fetchall()

        if not rows:
            conn.close()
            return {"error": f"未找到公司: {company_name}"}

        # 基本信息
        total = len(rows)
        actual_names = set(r["company_name"] for r in rows)

        # 薪资统计
        salaries = [r["salary_avg"] for r in rows if r["salary_avg"] and r["salary_avg"] > 0]
        salary_data = {
            "with_salary": len(salaries),
            "coverage_pct": round(len(salaries) / total * 100, 1) if total else 0,
            "avg": round(np.mean(salaries), 0) if salaries else 0,
            "median": round(np.median(salaries), 0) if salaries else 0,
            "p25": round(np.percentile(salaries, 25), 0) if salaries else 0,
            "p75": round(np.percentile(salaries, 75), 0) if salaries else 0,
            "min": min(salaries) if salaries else 0,
            "max": max(salaries) if salaries else 0,
        }

        # 城市分布
        city_dist = Counter(r["city"] for r in rows if r["city"])

        # 行业分布
        industry_dist = Counter(r["industry"] for r in rows if r["industry"] and r["industry"] != "未知")

        # 技能合集
        all_skills: Counter = Counter()
        for r in rows:
            try:
                items = json.loads(r["skills"] or "[]")
            except (json.JSONDecodeError, TypeError):
                items = [s.strip() for s in (r["skills"] or "").split(",") if s.strip()]
            for s in items:
                if s.strip():
                    all_skills[s.strip()] += 1

        # 经验要求
        exp_dist = Counter(r["experience"] for r in rows if r["experience"])

        # 学历要求
        edu_dist = Counter(r["education"] for r in rows if r["education"])

        # 岗位标题
        title_dist = Counter(r["title"] for r in rows)
        top_titles = title_dist.most_common(10)

        # 来源分布
        source_dist = Counter(r["source"] for r in rows if r["source"])

        # 招聘趋势（按月）
        timeline: defaultdict = defaultdict(int)
        for r in rows:
            if r["publish_time"]:
                try:
                    month = r["publish_time"][:7]  # "2026-06"
                except (TypeError, IndexError):
                    month = "未知"
            else:
                month = "未知"
            timeline[month] += 1
        timeline_sorted = sorted(timeline.items())

        # 公司属性（取众数）
        company_sizes = [r["company_size"] for r in rows if r["company_size"]]
        financing_stages = [r["financing_stage"] for r in rows if r["financing_stage"]]

        # 数据新鲜度
        crawl_times = [r["crawl_time"] for r in rows if r["crawl_time"]]
        latest_crawl = max(crawl_times) if crawl_times else "未知"
        oldest_crawl = min(crawl_times) if crawl_times else "未知"

        # 活跃岗位（有有效信息的）
        active = [r for r in rows if r["is_active"] == 1] if rows and "is_active" in rows[0].keys() else rows

        # 数据质量标记
        quality_flags = self._check_quality(rows)

        conn.close()

        return {
            "company_name": actual_names.pop() if len(actual_names) == 1 else list(actual_names),
            "total_jobs": total,
            "active_jobs": len(active),
            "primary_company_size": max(company_sizes, key=company_sizes.count) if company_sizes else "未知",
            "primary_financing": max(financing_stages, key=financing_stages.count) if financing_stages else "未知",
            "salary": salary_data,
            "cities": dict(city_dist.most_common(10)),
            "industries": dict(industry_dist.most_common(5)),
            "top_skills": all_skills.most_common(20),
            "skill_count": len(all_skills),
            "experience_dist": dict(exp_dist.most_common(8)),
            "education_dist": dict(edu_dist.most_common(5)),
            "top_titles": top_titles,
            "sources": dict(source_dist.most_common(5)),
            "hiring_timeline": dict(timeline_sorted),
            "data_freshness": {
                "latest_crawl": latest_crawl,
                "oldest_crawl": oldest_crawl,
            },
            "quality_flags": quality_flags,
        }

    # ── 公司对比 ──────────────────────────────────────────────────

    def compare(self, company_names: list[str]) -> dict[str, Any]:
        """多公司横向对比。"""
        profiles = {}
        for name in company_names:
            p = self.get_profile(name)
            if "error" not in p:
                profiles[name] = p

        if not profiles:
            return {"error": "没有有效的公司数据"}

        # 对比维度
        comparison = {
            "companies": list(profiles.keys()),
            "metrics": {
                "total_jobs": {k: p["total_jobs"] for k, p in profiles.items()},
                "avg_salary": {k: p["salary"]["avg"] for k, p in profiles.items()},
                "median_salary": {k: p["salary"]["median"] for k, p in profiles.items()},
                "salary_coverage": {k: p["salary"]["coverage_pct"] for k, p in profiles.items()},
                "skill_count": {k: p["skill_count"] for k, p in profiles.items()},
                "city_count": {k: len(p["cities"]) for k, p in profiles.items()},
            },
            "shared_cities": self._find_shared_keys(profiles, "cities"),
            "shared_skills": self._find_shared_keys(profiles, "top_skills"),
            "unique_skills": {},
            "skill_overlap_matrix": {},
        }

        # 独特技能（某公司有而其他没有的）
        for name, p in profiles.items():
            p_skills = set(s[0] for s in p["top_skills"])
            others_skills: set[str] = set()
            for oname, op in profiles.items():
                if oname != name:
                    others_skills.update(s[0] for s in op["top_skills"])
            comparison["unique_skills"][name] = sorted(p_skills - others_skills)[:10]

        # 技能重叠矩阵
        for n1 in profiles:
            comparison["skill_overlap_matrix"][n1] = {}
            s1 = set(s[0] for s in profiles[n1]["top_skills"])
            for n2 in profiles:
                s2 = set(s[0] for s in profiles[n2]["top_skills"])
                if s1 and s2:
                    comparison["skill_overlap_matrix"][n1][n2] = round(
                        len(s1 & s2) / len(s1 | s2) * 100, 1
                    )
                else:
                    comparison["skill_overlap_matrix"][n1][n2] = 0

        return comparison

    # ── 行业洞察 ──────────────────────────────────────────────────

    def industry_insight(self, city: str | None = "成都") -> dict[str, Any]:
        """按行业聚合的公司招聘洞察。"""
        conn = sqlite3.connect(str(self.db_path))

        clauses = ["is_active=1"]
        params: list[Any] = []
        if city:
            clauses.append("city = ?")
            params.append(city)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        extra_where = "WHERE" if not where else "AND"

        rows = conn.execute(f"""
            SELECT industry, COUNT(*) as cnt, AVG(salary_avg) as avg_sal,
                   COUNT(DISTINCT company_name) as companies,
                   COUNT(DISTINCT title) as title_diversity
            FROM jobs {where}
            {extra_where} industry IS NOT NULL AND industry != '' AND industry != '未知'
            AND company_size IS NOT NULL AND company_size != ''
            GROUP BY industry
            HAVING cnt >= 5
            ORDER BY cnt DESC
        """, params).fetchall()

        # 每个行业的 TOP 技能
        industry_skills = {}
        for r in rows[:15]:
            ind = r[0]
            extra_where2 = "WHERE" if not where else "AND"
            skill_rows = conn.execute(f"""
                SELECT skills FROM jobs {where}
                {extra_where2} industry = ? AND skills IS NOT NULL AND skills != '' AND skills != '[]'
            """, params + [ind]).fetchall()

            skills_counter: Counter = Counter()
            for sr in skill_rows:
                try:
                    items = json.loads(sr[0])
                except (json.JSONDecodeError, TypeError):
                    items = [s.strip() for s in sr[0].split(",") if s.strip()]
                for s in items:
                    if s.strip():
                        skills_counter[s.strip()] += 1
            industry_skills[ind] = skills_counter.most_common(10)

        conn.close()

        return {
            "city": city or "全国",
            "industries": [
                {
                    "name": r[0],
                    "jobs": r[1],
                    "avg_salary": round(r[2], 0) if r[2] and r[2] > 0 else 0,
                    "companies": r[3],
                    "title_diversity": r[4],
                    "top_skills": industry_skills.get(r[0], []),
                }
                for r in rows[:20]
            ],
        }

    # ── 内部方法 ──────────────────────────────────────────────────

    def _check_quality(self, rows: list[dict]) -> list[str]:
        """数据质量标记。"""
        flags = []

        # 检查是否有可疑公司名（类似"成都xx软件有限公司"的批量mock数据）
        suspicious_patterns = [
            (r"蓉创|星河|锦城|鼎新|宏图", "疑似批量生成数据"),
            (r"(科技|软件|数据|信息)(有限公司)?$", "公司名过于泛化"),
        ]
        company_name = rows[0]["company_name"]
        for pattern, flag in suspicious_patterns:
            if re.search(pattern, company_name):
                flags.append(flag)
                break

        # 岗位数极少
        if len(rows) < 3:
            flags.append("招聘量极小，数据可能不完整")

        # 薪资覆盖低
        with_salary = sum(1 for r in rows if r["salary_avg"] and r["salary_avg"] > 0)
        if with_salary == 0:
            flags.append("无薪资数据（大厂通病）")

        return flags

    @staticmethod
    def _find_shared_keys(profiles: dict, field: str) -> list[str]:
        """找多公司共享的键（城市/技能）。"""
        if not profiles:
            return []
        keys_list = []
        for p in profiles.values():
            data = p.get(field, {})
            if isinstance(data, dict):
                keys_list.append(set(data.keys()))
            elif isinstance(data, list):
                keys_list.append(set(s[0] for s in data))

        if keys_list:
            shared = keys_list[0]
            for ks in keys_list[1:]:
                shared = shared & ks
            return sorted(shared)
        return []


if __name__ == "__main__":
    import sys
    ROOT = Path(__file__).resolve().parents[2]
    db = ROOT / "data" / "processed" / "jobs.db"

    cp = CompanyProfiler(db)

    # 测试：成都公司排行榜
    print("=" * 60)
    print("🏢 成都公司排行榜 (按招聘量)")
    print("=" * 60)
    companies = cp.rank_companies(city="成都", limit=10)
    for c in companies:
        sal = f"¥{c['avg_salary']:,.0f}/月" if c['avg_salary'] else "无薪资"
        print(f"  {c['company']}: {c['total_jobs']}条 | {sal} | {c['main_industry']}")

    print("\n" + "=" * 60)
    print("🏢 成都公司排行榜 (按薪资)")
    print("=" * 60)
    companies_by_sal = cp.rank_companies(city="成都", by="salary", limit=10)
    for c in companies_by_sal:
        print(f"  {c['company']}: ¥{c['avg_salary']:,.0f}/月 | {c['total_jobs']}条")

    # 公司画像
    print("\n" + "=" * 60)
    print("📋 字节跳动画像")
    print("=" * 60)
    profile = cp.get_profile("字节跳动")
    print(f"  岗位数: {profile['total_jobs']}")
    print(f"  均薪: ¥{profile['salary']['avg']:,.0f}/月 (覆盖{profile['salary']['coverage_pct']}%)")
    print(f"  城市: {profile['cities']}")
    print(f"  TOP 技能: {profile['top_skills'][:10]}")
    print(f"  质量标记: {profile['quality_flags']}")

    # 公司对比
    print("\n" + "=" * 60)
    print("⚖️ 字节 vs 腾讯 vs 网易 对比")
    print("=" * 60)
    comp = cp.compare(["字节跳动", "腾讯", "网易"])
    for metric, values in comp["metrics"].items():
        print(f"  {metric}: {values}")
    print(f"  共享技能: {comp['shared_skills'][:5]}")

    # 行业洞察
    print("\n" + "=" * 60)
    print("🏭 成都行业洞察")
    print("=" * 60)
    ind = cp.industry_insight("成都")
    for i in ind["industries"][:8]:
        sal = f"¥{i['avg_salary']:,.0f}/月" if i['avg_salary'] else "无薪资"
        print(f"  {i['name']}: {i['jobs']}条 | {sal} | {i['companies']}家公司 | TOP技能: {[s[0] for s in i['top_skills'][:5]]}")
