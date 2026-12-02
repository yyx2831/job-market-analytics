"""Offer 对比器测试。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.analytics.offer_comparator import (
    OfferPackage, OfferComparator, OfferComparison,
)


class TestOfferPackage:
    """Offer 包计算测试。"""

    def test_basic_package(self):
        o = OfferPackage(
            company_name="字节跳动",
            job_title="前端工程师",
            base_monthly=20000,
            salary_months=16,
        )
        assert o.annual_cash == 320000  # 20K × 16
        assert o.annual_total == 320000  # 无股票/签字费
        assert o.monthly_equiv == 320000 / 12

    def test_full_package(self):
        o = OfferPackage(
            company_name="阿里",
            job_title="高级前端",
            base_monthly=25000,
            salary_months=15,
            sign_on_bonus=50000,
            stock_annual=100000,
            bonus_estimate=30000,
            benefits_value=12000,
        )
        assert o.annual_cash == 25000 * 15 + 30000  # 405000
        assert o.annual_total == 405000 + 100000 + 25000 + 12000  # 542000
        assert o.monthly_equiv == 542000 / 12

    def test_zero_months(self):
        o = OfferPackage(
            company_name="测试",
            job_title="测试",
            base_monthly=10000,
            salary_months=0,
        )
        assert o.annual_cash == 0

    def test_sign_on_spread(self):
        """签字费按 2 年分摊。"""
        o = OfferPackage(
            company_name="测试",
            job_title="测试",
            base_monthly=10000,
            salary_months=12,
            sign_on_bonus=24000,
        )
        assert o.annual_total == 120000 + 12000  # 120000 + 24000/2


class TestOfferComparison:
    """多 Offer 对比测试。"""

    def test_compare_two_offers(self):
        cmp = OfferComparator()
        offers = [
            OfferPackage("字节", "前端", 20000, 16),
            OfferPackage("阿里", "前端", 22000, 15),
        ]
        result = cmp.compare_offers(offers, current_salary=13000)
        assert len(result.offers) == 2
        assert result.best_offer is not None
        # 字节 320K > 阿里 330K? No: 22000*15=330000 > 20000*16=320000
        assert result.best_offer.company_name == "阿里"

    def test_best_by_total(self):
        cmp = OfferComparator()
        offers = [
            OfferPackage("A公司", "前端", 15000, 14, stock_annual=50000),
            OfferPackage("B公司", "前端", 20000, 16),
        ]
        result = cmp.compare_offers(offers, current_salary=13000)
        # A: 15000*14 + 50000 = 260000
        # B: 20000*16 = 320000
        assert result.best_offer.company_name == "B公司"

    def test_stock_makes_difference(self):
        cmp = OfferComparator()
        offers = [
            OfferPackage("A公司", "前端", 18000, 15, stock_annual=80000),
            OfferPackage("B公司", "前端", 20000, 15),
        ]
        result = cmp.compare_offers(offers, current_salary=13000)
        # A: 270000 + 80000 = 350000
        # B: 300000
        assert result.best_offer.company_name == "A公司"

    def test_uplift_calculation(self):
        cmp = OfferComparator()
        offers = [
            OfferPackage("A公司", "前端", 20000, 14),
        ]
        result = cmp.compare_offers(offers, current_salary=10000)
        assert len(result.comparison_table) == 1
        uplift = result.comparison_table[0]["uplift_pct"]
        # 年包 280000 vs 当前 120000 → +133%
        assert 100 < uplift < 200

    def test_comparison_table_sorted(self):
        cmp = OfferComparator()
        offers = [
            OfferPackage("低薪", "前端", 10000, 12),
            OfferPackage("高薪", "前端", 25000, 16),
            OfferPackage("中薪", "前端", 15000, 14),
        ]
        result = cmp.compare_offers(offers, current_salary=13000)
        assert result.comparison_table[0]["annual_total"] >= result.comparison_table[1]["annual_total"]
        assert result.comparison_table[1]["annual_total"] >= result.comparison_table[2]["annual_total"]

    def test_negotiation_scripts(self):
        cmp = OfferComparator()
        offers = [
            OfferPackage("字节", "前端", 15000, 14),
            OfferPackage("阿里", "前端", 25000, 15),
        ]
        result = cmp.compare_offers(offers, current_salary=13000)
        assert "字节" in result.negotiation_scripts
        assert "阿里" in result.negotiation_scripts
        assert "感谢" in result.negotiation_scripts["字节"]

    def test_winner_analysis(self):
        cmp = OfferComparator()
        offers = [
            OfferPackage("A", "前端", 20000, 16),
            OfferPackage("B", "前端", 18000, 14),
        ]
        result = cmp.compare_offers(offers, current_salary=13000)
        assert "最优" in result.winner_analysis
        assert "涨幅" in result.winner_analysis

    def test_empty_offers(self):
        cmp = OfferComparator()
        result = cmp.compare_offers([], current_salary=13000)
        assert result.best_offer is None
        assert len(result.offers) == 0

    def test_market_benchmark(self):
        cmp = OfferComparator()
        offers = [OfferPackage("测试", "前端", 20000, 14, city="成都")]
        result = cmp.compare_offers(offers, current_salary=13000)
        assert "city" in result.market_benchmark
        assert result.market_benchmark["city"] == "成都"

    def test_create_offer_from_job(self):
        cmp = OfferComparator()
        offer = cmp.create_offer_from_job(job_id=6892, sign_on_bonus=10000)
        if offer:  # 数据库存在
            assert offer.company_name == "字节跳动"
            assert "存储ToB" in offer.job_title or "前端" in offer.job_title
            assert offer.sign_on_bonus == 10000
