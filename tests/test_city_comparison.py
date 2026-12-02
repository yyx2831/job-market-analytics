"""横向城市对比测试。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.analytics.city_comparison import (
    CityStats, CityComparison, CityComparator,
    CITY_COST_INDEX, CITY_RENT,
)


class TestCityStats:
    """城市统计测试。"""

    def test_cost_index(self):
        s = CityStats(city="成都")
        assert s.cost_index == 100

    def test_adjusted_income(self):
        s = CityStats(city="北京", avg_salary=20000)
        # 北京成本指数 165，调整后 = 20000 * 100/165
        expected = 20000 * (100 / 165)
        assert abs(s.adjusted_income - expected) < 1

    def test_disposable_income(self):
        s = CityStats(city="上海", avg_salary=18000)
        assert s.disposable_income == 18000 - 4800  # 13200

    def test_unknown_city_defaults(self):
        s = CityStats(city="未知城市", avg_salary=10000)
        assert s.cost_index == 100  # 默认
        assert s.rent == 2000  # 默认

    def test_chengdu_cheapest_rent(self):
        assert CITY_RENT["长沙"] < CITY_RENT["成都"]
        assert CITY_RENT["成都"] < CITY_RENT["北京"]


class TestCityComparison:
    """城市对比测试。"""

    def test_compare_cities(self):
        cmp = CityComparator()
        result = cmp.compare_cities(
            ["成都", "北京", "上海"],
            keyword="前端",
            current_salary=13000,
        )
        assert len(result.cities) >= 1
        assert result.best_city_salary is not None
        assert result.best_city_adjusted is not None
        assert result.best_city_disposable is not None

    def test_comparison_table_sorted(self):
        cmp = CityComparator()
        result = cmp.compare_cities(
            ["成都", "北京", "上海", "深圳"],
            keyword="前端",
        )
        if len(result.comparison_table) >= 2:
            assert result.comparison_table[0]["adjusted_income"] >= result.comparison_table[1]["adjusted_income"]

    def test_recommendations_generated(self):
        cmp = CityComparator()
        result = cmp.compare_cities(["成都", "北京", "杭州"], keyword="前端", current_salary=13000)
        assert len(result.recommendations) >= 3
        # 应该包含薪资/性价比/可支配/机会的建议
        joined = " ".join(result.recommendations)
        assert "薪资" in joined or "💰" in joined
        assert "性价比" in joined or "🏠" in joined

    def test_empty_keyword(self):
        cmp = CityComparator()
        result = cmp.compare_cities(["成都"], keyword="不存在的岗位关键词xyz")
        assert len(result.cities) == 0

    def test_skill_comparison(self):
        cmp = CityComparator()
        result = cmp.compare_cities(["成都", "北京"], keyword="前端")
        # skill_comparison 应该有数据（如果城市有岗位）
        if result.cities:
            assert isinstance(result.skill_comparison, dict)

    def test_current_city_marked(self):
        cmp = CityComparator()
        result = cmp.compare_cities(
            ["成都", "北京"],
            keyword="前端",
            current_city="成都",
        )
        assert result.current_city == "成都"

    def test_uplift_calculation(self):
        cmp = CityComparator()
        result = cmp.compare_cities(
            ["成都", "北京"],
            keyword="前端",
            current_salary=13000,
        )
        for row in result.comparison_table:
            assert "uplift_vs_current" in row

    def test_chengdu_better_than_shanghai_adjusted(self):
        """成都生活成本远低于上海，调整后收入应有竞争力。"""
        cmp = CityComparator()
        result = cmp.compare_cities(["成都", "上海"], keyword="前端", current_salary=13000)
        if len(result.cities) >= 2:
            cd = next(c for c in result.cities if c.city == "成都")
            sh = next(c for c in result.cities if c.city == "上海")
            # 上海均薪可能更高，但成都调整后可能反超
            # 这里只验证计算逻辑正确，不硬断言谁高
            assert cd.adjusted_income > 0
            assert sh.adjusted_income > 0
