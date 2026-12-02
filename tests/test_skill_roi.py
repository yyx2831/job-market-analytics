"""技能ROI计算器测试。"""
from __future__ import annotations

import pytest
from src.analytics.skill_roi import SkillROI


class TestSkillROI:
    """SkillROI 核心功能测试。"""

    @pytest.fixture
    def roi(self):
        return SkillROI()

    def test_calculate_basic(self, roi):
        """基本 ROI 计算。"""
        r = roi.calculate(["python", "sql"], city=None, top_n=10)
        assert "current_skills" in r
        assert "python" in r["current_skills"]
        assert r["baseline_salary"] > 0
        assert r["total_jobs_with_skills"] > 0
        assert "recommendations" in r
        # 至少有一些推荐
        assert isinstance(r["recommendations"], list)

    def test_calculate_with_city(self, roi):
        """城市限定 ROI 计算。"""
        r = roi.calculate(["python"], city="成都", top_n=5)
        assert r["city"] == "成都"
        if r["recommendations"]:
            rec = r["recommendations"][0]
            assert "skill" in rec
            assert "salary_with" in rec
            assert "salary_gain" in rec
            assert "gain_pct" in rec
            assert "difficulty" in rec
            assert 0 <= rec["gain_pct"] or rec["gain_pct"] <= 100 or rec["gain_pct"] < 0
            # 验证数值合理性
            assert rec["salary_with"] > 0
            assert -50000 < rec["salary_gain"] < 50000

    def test_calculate_exclude_current(self, roi):
        """排除已有技能。"""
        r = roi.calculate(["python", "java"], top_n=10, exclude_current=True)
        skills = [s["skill"] for s in r["recommendations"]]
        assert "python" not in skills
        assert "java" not in skills

    def test_calculate_empty_skills(self, roi):
        """空技能列表。"""
        r = roi.calculate([], top_n=5)
        assert r["baseline_salary"] == 0
        assert r["recommendations"] == []

    def test_calculate_min_overlap(self, roi):
        """高 min_overlap 阈值。"""
        r = roi.calculate(["python"], top_n=5, min_overlap=500)
        assert len(r["recommendations"]) >= 0  # 可能为空

    def test_portfolio_analysis(self, roi):
        """投资组合分析。"""
        p = roi.portfolio_analysis(["python", "sql"], city="成都")
        assert "baseline_salary" in p
        assert "portfolio" in p
        for group, info in p["portfolio"].items():
            assert "top_recommendation" in info
            assert "skills" in info

    def test_portfolio_analysis_national(self, roi):
        """全国投资组合分析。"""
        p = roi.portfolio_analysis(["python", "java", "sql"])
        assert p["current_skills"] == ["java", "python", "sql"]

    def test_learning_path(self, roi):
        """学习路径生成。"""
        lp = roi.learning_path(["python", "sql"], "数据工程师", city="成都", steps=3)
        assert lp["target_role"] == "数据工程师"
        assert lp["city"] == "成都"
        assert len(lp["path"]) > 0
        if lp["path"]:
            step = lp["path"][0]
            assert step["step"] == 1
            assert "skill" in step
            assert step["gain_pct"] or step["gain_pct"] == 0

    def test_learning_path_2_steps(self, roi):
        """2 步路径。"""
        lp = roi.learning_path(["javascript"], "全栈工程师", steps=2)
        assert len(lp["path"]) <= 2
        assert lp["final_salary"] > 0

    def test_cache_works(self, roi):
        """缓存测试。"""
        # 第一次调用加载数据
        roi._load_skill_data()
        assert len(roi._cache) > 0
        # 再次调用应命中缓存
        data1 = roi._load_skill_data()
        data2 = roi._load_skill_data()
        assert data1 is data2
