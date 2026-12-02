"""横向城市对比 — P2-3 模块。

功能：
1. 多城市前端岗对比（岗位数/薪资分位/JD覆盖/真实薪资率）
2. 生活成本调整后实际收入（房租/物价指数）
3. 同岗位不同城市需求量与薪资
4. "是否值得去异地"决策建议

用法：
    from src.analytics.city_comparison import CityComparator
    cmp = CityComparator("data/processed/jobs.db")
    result = cmp.compare_cities(["成都", "北京", "上海", "深圳", "杭州"], "前端", 13000)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import sqlite3


# 城市生活成本指数（以成都=100为基准，数据来源：Numbeo 2024 估算）
CITY_COST_INDEX = {
    "成都": 100,
    "北京": 165,
    "上海": 170,
    "深圳": 160,
    "杭州": 145,
    "广州": 135,
    "南京": 130,
    "苏州": 125,
    "武汉": 95,
    "西安": 90,
    "重庆": 88,
    "长沙": 85,
    "合肥": 95,
    "郑州": 85,
    "天津": 120,
    "青岛": 110,
}

# 单身青年月均房租估算（元/月，整租一居或合租单间中位数）
CITY_RENT = {
    "成都": 2200,
    "北京": 4500,
    "上海": 4800,
    "深圳": 4200,
    "杭州": 3500,
    "广州": 3000,
    "南京": 2800,
    "苏州": 2500,
    "武汉": 1800,
    "西安": 1700,
    "重庆": 1600,
    "长沙": 1500,
}


@dataclass
class CityStats:
    """单个城市的岗位统计。"""

    city: str
    total_jobs: int = 0
    avg_salary: float = 0
    median_salary: float = 0
    p10_salary: float = 0
    p25_salary: float = 0
    p75_salary: float = 0
    p90_salary: float = 0
    min_salary: float = 0
    max_salary: float = 0
    has_jd_count: int = 0
    has_jd_pct: float = 0
    real_salary_count: int = 0
    real_salary_pct: float = 0
    top_companies: List[str] = field(default_factory=list)
    top_skills: List[tuple] = field(default_factory=list)  # (skill, count)

    @property
    def cost_index(self) -> float:
        return CITY_COST_INDEX.get(self.city, 100)

    @property
    def rent(self) -> float:
        return CITY_RENT.get(self.city, 2000)

    @property
    def adjusted_income(self) -> float:
        """生活成本调整后实际收入 = 均薪 × (100 / 成本指数)。"""
        if self.cost_index == 0:
            return self.avg_salary
        return self.avg_salary * (100 / self.cost_index)

    @property
    def disposable_income(self) -> float:
        """可支配收入 ≈ 均薪 - 房租。"""
        return max(0, self.avg_salary - self.rent)


@dataclass
class CityComparison:
    """多城市对比结果。"""

    cities: List[CityStats]
    keyword: str
    current_salary: float
    current_city: str = "成都"
    comparison_table: List[Dict[str, Any]] = field(default_factory=list)
    best_city_salary: Optional[CityStats] = None
    best_city_adjusted: Optional[CityStats] = None
    best_city_disposable: Optional[CityStats] = None
    recommendations: List[str] = field(default_factory=list)
    skill_comparison: Dict[str, Dict[str, int]] = field(default_factory=dict)


class CityComparator:
    """城市对比器。"""

    def __init__(self, db_path: str = "data/processed/jobs.db"):
        self.db_path = db_path

    def compare_cities(
        self,
        cities: List[str],
        keyword: str = "前端",
        current_salary: float = 13000,
        current_city: str = "成都",
    ) -> CityComparison:
        """对比多个城市的岗位情况。"""
        city_stats = []
        for city in cities:
            stats = self._get_city_stats(city, keyword)
            if stats.total_jobs > 0:
                city_stats.append(stats)

        if not city_stats:
            return CityComparison(cities=[], keyword=keyword, current_salary=current_salary)

        # 各维度最优
        best_salary = max(city_stats, key=lambda c: c.avg_salary)
        best_adjusted = max(city_stats, key=lambda c: c.adjusted_income)
        best_disposable = max(city_stats, key=lambda c: c.disposable_income)

        # 对比表
        table = []
        for cs in city_stats:
            uplift = (cs.avg_salary - current_salary) / current_salary * 100 if current_salary > 0 else 0
            adj_uplift = (cs.adjusted_income - city_stats[0].adjusted_income) / city_stats[0].adjusted_income * 100 if city_stats else 0
            
            table.append({
                "city": cs.city,
                "total_jobs": cs.total_jobs,
                "avg_salary": cs.avg_salary,
                "median_salary": cs.median_salary,
                "p90_salary": cs.p90_salary,
                "has_jd_pct": cs.has_jd_pct,
                "real_salary_pct": cs.real_salary_pct,
                "cost_index": cs.cost_index,
                "rent": cs.rent,
                "adjusted_income": cs.adjusted_income,
                "disposable_income": cs.disposable_income,
                "uplift_vs_current": uplift,
            })
        table.sort(key=lambda x: x["adjusted_income"], reverse=True)

        # 推荐
        recs = self._generate_recommendations(
            city_stats, best_salary, best_adjusted, best_disposable,
            current_salary, current_city
        )

        # 技能对比
        skill_cmp = self._compare_skills(cities, keyword)

        return CityComparison(
            cities=city_stats,
            keyword=keyword,
            current_salary=current_salary,
            current_city=current_city,
            comparison_table=table,
            best_city_salary=best_salary,
            best_city_adjusted=best_adjusted,
            best_city_disposable=best_disposable,
            recommendations=recs,
            skill_comparison=skill_cmp,
        )

    def _get_city_stats(self, city: str, keyword: str) -> CityStats:
        """获取单个城市的岗位统计。"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row

        like_pattern = f"%{keyword}%"
        rows = conn.execute("""
            SELECT id, title, company_name, salary_avg, salary_predicted,
                   skills, description, source
            FROM jobs WHERE is_active=1 AND city=?
            AND (title LIKE ? OR company_name LIKE ?)
        """, (city, like_pattern, like_pattern)).fetchall()

        stats = CityStats(city=city, total_jobs=len(rows))

        if not rows:
            conn.close()
            return stats

        sals = sorted([r["salary_avg"] for r in rows if r["salary_avg"] and r["salary_avg"] > 0])
        if sals:
            n = len(sals)
            stats.avg_salary = sum(sals) / n
            stats.median_salary = sals[n // 2]
            stats.p10_salary = sals[n // 10]
            stats.p25_salary = sals[n // 4]
            stats.p75_salary = sals[n * 3 // 4]
            stats.p90_salary = sals[n * 9 // 10]
            stats.min_salary = sals[0]
            stats.max_salary = sals[-1]

        has_jd = [r for r in rows if r["description"] and len(r["description"]) > 50]
        real_sal = [r for r in rows if r["salary_avg"] and r["salary_avg"] > 0 and not r["salary_predicted"]]
        stats.has_jd_count = len(has_jd)
        stats.has_jd_pct = len(has_jd) / len(rows) * 100 if rows else 0
        stats.real_salary_count = len(real_sal)
        stats.real_salary_pct = len(real_sal) / len(rows) * 100 if rows else 0

        # TOP 公司
        from collections import Counter
        co_counter = Counter(r["company_name"] for r in rows if r["company_name"])
        stats.top_companies = [c for c, _ in co_counter.most_common(5)]

        # TOP 技能
        skill_counter: Counter = Counter()
        import json
        for r in rows:
            skills_str = r["skills"] or ""
            if skills_str:
                try:
                    skills_list = json.loads(skills_str)
                    for s in skills_list:
                        skill_counter[s.strip()] += 1
                except (json.JSONDecodeError, TypeError):
                    for s in skills_str.split(","):
                        if s.strip():
                            skill_counter[s.strip()] += 1
        stats.top_skills = skill_counter.most_common(10)

        conn.close()
        return stats

    def _generate_recommendations(
        self,
        cities: List[CityStats],
        best_salary: CityStats,
        best_adjusted: CityStats,
        best_disposable: CityStats,
        current_salary: float,
        current_city: str,
    ) -> List[str]:
        """生成决策建议。"""
        recs = []

        # 薪资最优
        if best_salary.city != current_city:
            diff = best_salary.avg_salary - current_salary
            pct = diff / current_salary * 100 if current_salary > 0 else 0
            recs.append(
                f"💰 薪资最高：{best_salary.city}（均薪 ¥{best_salary.avg_salary:,.0f}，"
                f"比当前高 ¥{diff:,.0f}/月，+{pct:.0f}%）"
            )
        else:
            recs.append(f"💰 薪资最高：{best_salary.city}（均薪 ¥{best_salary.avg_salary:,.0f}）就是当前城市")

        # 生活成本调整后最优
        if best_adjusted.city != current_city:
            curr = next((c for c in cities if c.city == current_city), None)
            curr_adj = curr.adjusted_income if curr else current_salary
            diff = best_adjusted.adjusted_income - curr_adj
            recs.append(
                f"🏠 性价比最高：{best_adjusted.city}（调整后等效 ¥{best_adjusted.adjusted_income:,.0f}，"
                f"比当前高 ¥{diff:,.0f}/月）"
            )
        else:
            recs.append(f"🏠 性价比最高：{best_adjusted.city}（调整后 ¥{best_adjusted.adjusted_income:,.0f}）就是当前城市")

        # 可支配收入最优
        recs.append(
            f"💳 可支配收入最高：{best_disposable.city}（均薪 ¥{best_disposable.avg_salary:,.0f} - 房租 ¥{best_disposable.rent:,.0f}"
            f" = ¥{best_disposable.disposable_income:,.0f}/月）"
        )

        # 机会数量
        most_jobs = max(cities, key=lambda c: c.total_jobs)
        recs.append(
            f"📊 机会最多：{most_jobs.city}（{most_jobs.total_jobs} 个岗位），"
            f"当前城市 {current_city} 有 {next((c.total_jobs for c in cities if c.city == current_city), 0)} 个"
        )

        # 异地建议
        if best_adjusted.city != current_city and best_adjusted.adjusted_income > current_salary * 1.15:
            recs.append(
                f"✈️ 建议：{best_adjusted.city} 调整后收入比当前高 15%+，"
                f"如果愿意搬迁，值得考虑。但需权衡：离家距离/社交圈重建/气候适应。"
            )
        elif best_adjusted.city == current_city:
            recs.append("✅ 当前城市性价比已最优，不建议盲目搬迁。")

        return recs

    def _compare_skills(self, cities: List[str], keyword: str) -> Dict[str, Dict[str, int]]:
        """对比不同城市的技能需求。"""
        result = {}
        for city in cities:
            stats = self._get_city_stats(city, keyword)
            result[city] = dict(stats.top_skills[:8])
        return result
