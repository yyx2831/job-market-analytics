"""市场智能分析测试。"""
from __future__ import annotations

import pytest
from src.analytics.market_intelligence import MarketIntelligence


class TestMarketIntelligence:
    """MarketIntelligence 核心功能测试。"""

    @pytest.fixture
    def mi(self):
        return MarketIntelligence()

    def test_skill_rca_chengdu(self, mi):
        """成都技能 RCA 计算。"""
        rca = mi.skill_rca("成都", top_n=10)
        assert rca["city"] == "成都"
        assert rca["city_jobs"] > 0
        assert rca["national_jobs"] > rca["city_jobs"]
        assert len(rca["top_specializations"]) > 0
        assert "rca" in rca["top_specializations"][0]
        assert rca["top_specializations"][0]["rca"] > 0
        assert "rca_threshold_1" in rca

    def test_skill_rca_nonexistent_city(self, mi):
        """不存在的城市。"""
        rca = mi.skill_rca("火星", top_n=10)
        assert rca["city"] == "火星"
        assert rca["city_jobs"] == 0
        assert rca["top_specializations"] == []

    def test_skill_rca_shenzhen(self, mi):
        """深圳技能 RCA。"""
        rca = mi.skill_rca("深圳", top_n=15)
        assert rca["city"] == "深圳"
        assert len(rca["top_specializations"]) >= 0

    def test_industry_salary_matrix(self, mi):
        """行业×城市薪资矩阵。"""
        matrix = mi.industry_salary_matrix(top_cities=5, top_industries=5)
        assert "cities" in matrix
        assert "industries" in matrix
        assert "matrix" in matrix
        assert len(matrix["matrix"]) > 0
        # 检查矩阵结构
        for row in matrix["matrix"]:
            assert "city" in row
            assert "total_jobs" in row

    def test_emerging_skills_chengdu(self, mi):
        """成都新兴技能检测。"""
        em = mi.emerging_skills("成都", days_recent=30, top_n=10)
        if "warning" in em:
            assert em["recent_total"] < 5
        else:
            assert em["city"] == "成都"
            assert em["days_window"] == 30
            assert "emerging" in em

    def test_emerging_skills_national(self, mi):
        """全国新兴技能。"""
        em = mi.emerging_skills(days_recent=90, top_n=10)
        if "warning" in em:
            assert "recent_total" in em
        else:
            assert em["city"] == "全国"

    def test_city_tags_chengdu(self, mi):
        """成都城市标签。"""
        tags = mi.city_tags("成都")
        assert tags["city"] == "成都"
        assert tags["avg_salary"] > 0
        assert tags["salary_vs_national"] > 0
        assert len(tags["tags"]) > 0

        # 标签有 category 和 tags 字段
        for t in tags["tags"]:
            assert "category" in t
            assert "tags" in t

    def test_city_tags_guangzhou(self, mi):
        """广州城市标签。"""
        tags = mi.city_tags("广州")
        assert tags["city"] == "广州"

    def test_job_quality_score(self, mi):
        """岗位质量评分。"""
        q = mi.job_quality_score(1)
        assert "job_id" in q
        assert "total_score" in q
        assert "grade" in q
        assert q["grade"] in ("A+", "A", "B", "C", "D")
        assert "dimensions" in q

    def test_job_quality_score_nonexistent(self, mi):
        """不存在的岗位。"""
        q = mi.job_quality_score(9999999)
        assert "error" in q

    def test_grade_method(self, mi):
        """评分分级。"""
        assert mi._grade(90) == "A+"
        assert mi._grade(80) == "A"
        assert mi._grade(70) == "B"
        assert mi._grade(55) == "C"
        assert mi._grade(30) == "D"
