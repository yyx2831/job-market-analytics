"""薪资谈判助手测试。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from src.analytics.salary_advisor import SalaryAdvisor


@pytest.fixture
def advisor():
    """薪资谈判助手实例。"""
    a = SalaryAdvisor()
    yield a
    a.close()


class TestSalaryAdvisor:
    """薪资谈判助手核心功能测试。"""

    def test_basic_advise(self, advisor):
        """测试基本谈判建议生成。"""
        result = advisor.advise(
            city="成都",
            experience="3-5年",
            education="本科",
            skills=["Python", "Docker"],
        )
        assert "prediction" in result
        assert "market_data" in result
        assert "negotiation_advice" in result
        assert "competitiveness" in result
        assert result["prediction"]["prediction"] > 0

    def test_offer_evaluation_high(self, advisor):
        """测试高 offer 评估。"""
        result = advisor.advise(
            city="成都",
            experience="3-5年",
            education="本科",
            skills=["Python"],
            current_offer=30000,
        )
        oe = result["offer_evaluation"]
        assert oe["percentile"] >= 75
        assert "A" in oe["grade"]

    def test_offer_evaluation_low(self, advisor):
        """测试低 offer 评估。"""
        result = advisor.advise(
            city="成都",
            experience="3-5年",
            education="本科",
            skills=["Python"],
            current_offer=5000,
        )
        oe = result["offer_evaluation"]
        assert oe["percentile"] <= 25
        assert oe["grade"] in ("D", "C-")

    def test_raise_analysis(self, advisor):
        """测试涨幅分析。"""
        result = advisor.advise(
            city="成都",
            experience="3-5年",
            education="本科",
            skills=["Python"],
            current_salary=10000,
        )
        ra = result["negotiation_advice"]["raise_analysis"]
        assert ra is not None
        assert ra["current_salary"] == 10000
        assert ra["target_min_raise_pct"] > 0

    def test_company_benchmark(self, advisor):
        """测试公司薪资基准。"""
        result = advisor.advise(
            city="成都",
            experience="3-5年",
            education="本科",
            skills=["Python"],
            target_company="字节跳动",
        )
        cb = result["company_benchmark"]
        assert cb is not None
        assert cb["sample_size"] > 0
        assert cb["avg"] > 0

    def test_competitiveness_skills(self, advisor):
        """测试竞争力技能分析。"""
        result = advisor.advise(
            city="成都",
            experience="3-5年",
            education="本科",
            skills=["Python", "Docker", "Kubernetes"],
        )
        comp = result["competitiveness"]
        assert len(comp["skills"]) == 3
        for s in comp["skills"]:
            assert s["demand_count"] > 0
            assert s["level"] in ("高频", "中频", "稀缺", "极稀缺")

    def test_market_data_sample_size(self, advisor):
        """测试市场数据样本量。"""
        result = advisor.advise(
            city="成都",
            experience="3-5年",
            education="本科",
            skills=["Python"],
        )
        md = result["market_data"]
        assert md["sample_size"] > 0
        assert md["avg"] > 0
        assert md["median"] > 0

    def test_negotiation_target_range(self, advisor):
        """测试谈判目标区间。"""
        result = advisor.advise(
            city="成都",
            experience="3-5年",
            education="本科",
            skills=["Python"],
        )
        target = result["negotiation_advice"]["target_range"]
        assert target["floor"] < target["reasonable"]
        assert target["reasonable"] <= target["ideal"]
        assert target["ideal"] <= target["stretch"]

    def test_leverage_points(self, advisor):
        """测试谈判筹码生成。"""
        result = advisor.advise(
            city="成都",
            experience="3-5年",
            education="本科",
            skills=["Python", "Docker", "Kubernetes", "FastAPI"],
        )
        leverage = result["negotiation_advice"]["leverage_points"]
        assert len(leverage) > 0

    def test_risk_warnings(self, advisor):
        """测试风险提示。"""
        # 用稀有技能+小城市触发风险提示
        result = advisor.advise(
            city="拉萨",
            experience="3-5年",
            education="本科",
            skills=["Python"],
        )
        risks = result["negotiation_advice"]["risks"]
        # 样本量小应该有风险提示
        assert len(risks) > 0

    def test_no_skills(self, advisor):
        """测试无技能输入。"""
        result = advisor.advise(
            city="成都",
            experience="3-5年",
            education="本科",
            skills=[],
        )
        assert result["prediction"]["prediction"] > 0
        assert result["competitiveness"]["skills"] == []

    def test_different_cities(self, advisor):
        """测试不同城市预测差异。"""
        cd_result = advisor.advise(city="成都", skills=["Python"])
        bj_result = advisor.advise(city="北京", skills=["Python"])
        assert cd_result["prediction"]["prediction"] != bj_result["prediction"]["prediction"]
