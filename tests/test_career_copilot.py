"""求职助手 (CareerCopilot) 测试。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from src.analytics.career_copilot import CareerCopilot


@pytest.fixture
def copilot():
    c = CareerCopilot()
    yield c
    c.close()


SAMPLE_JD = """
岗位：Python 高级开发工程师
要求：
1. 3-5年 Python 开发经验，精通 FastAPI/Django
2. 熟悉 Docker、Kubernetes 容器化技术
3. 熟悉 MySQL、Redis，有性能优化经验
4. 本科及以上学历
5. 有微服务架构经验，熟悉高并发场景
加分项：有机器学习、大模型相关经验优先
薪资：20-35K
"""

SAMPLE_RESUME = """
张三，5年Python开发经验
技能：Python, FastAPI, MySQL, Docker, Linux, Git
项目：电商后台API系统，使用FastAPI+MySQL+Redis，Docker部署
学历：本科
"""


class TestJDAnalysis:
    """JD 智能解读测试。"""

    def test_basic_analysis(self, copilot):
        result = copilot.analyze_jd(SAMPLE_JD)
        assert "Python" in result["core_skills"]
        assert "Docker" in result["core_skills"]
        assert len(result["core_skills"]) >= 5

    def test_bonus_skills(self, copilot):
        result = copilot.analyze_jd(SAMPLE_JD)
        assert "大语言模型" in result["bonus_skills"]

    def test_education_extraction(self, copilot):
        result = copilot.analyze_jd(SAMPLE_JD)
        assert result["education"] == "本科"

    def test_experience_extraction(self, copilot):
        result = copilot.analyze_jd(SAMPLE_JD)
        assert "3-5" in result["experience"]

    def test_salary_extraction(self, copilot):
        result = copilot.analyze_jd(SAMPLE_JD)
        assert result["salary_range"] is not None
        assert result["salary_range"]["min"] == 20000
        assert result["salary_range"]["max"] == 35000

    def test_soft_skills(self, copilot):
        result = copilot.analyze_jd(SAMPLE_JD)
        assert len(result["soft_skills"]) > 0

    def test_interview_directions(self, copilot):
        result = copilot.analyze_jd(SAMPLE_JD)
        assert len(result["interview_directions"]) >= 2

    def test_quality_score(self, copilot):
        result = copilot.analyze_jd(SAMPLE_JD)
        assert result["quality"]["score"] >= 60

    def test_empty_jd(self, copilot):
        result = copilot.analyze_jd("")
        assert "error" in result

    def test_short_jd(self, copilot):
        result = copilot.analyze_jd("招Python开发")
        assert result["quality"]["score"] < 50


class TestResumeOptimize:
    """简历定制建议测试。"""

    def test_basic_optimize(self, copilot):
        result = copilot.optimize_resume(SAMPLE_RESUME, SAMPLE_JD)
        assert "match_score" in result
        assert "matched_skills" in result
        assert "missing_skills" in result

    def test_matched_skills(self, copilot):
        result = copilot.optimize_resume(SAMPLE_RESUME, SAMPLE_JD)
        assert "Python" in result["matched_skills"]
        assert "Docker" in result["matched_skills"]

    def test_missing_skills(self, copilot):
        result = copilot.optimize_resume(SAMPLE_RESUME, SAMPLE_JD)
        assert "Kubernetes" in result["missing_skills"]

    def test_match_score_positive(self, copilot):
        result = copilot.optimize_resume(SAMPLE_RESUME, SAMPLE_JD)
        assert result["match_score"] > 0

    def test_suggestions_generated(self, copilot):
        result = copilot.optimize_resume(SAMPLE_RESUME, SAMPLE_JD)
        assert len(result["suggestions"]) >= 2

    def test_keyword_density(self, copilot):
        result = copilot.optimize_resume(SAMPLE_RESUME, SAMPLE_JD)
        # keyword_density 是 dict，至少应包含一个技能
        assert isinstance(result["keyword_density"], dict)
        assert len(result["keyword_density"]) > 0

    def test_highlight_directions(self, copilot):
        result = copilot.optimize_resume(SAMPLE_RESUME, SAMPLE_JD)
        assert len(result["highlight_directions"]) > 0

    def test_empty_resume(self, copilot):
        result = copilot.optimize_resume("", SAMPLE_JD)
        assert "error" in result

    def test_empty_jd(self, copilot):
        result = copilot.optimize_resume(SAMPLE_RESUME, "")
        assert "error" in result

    def test_perfect_match(self, copilot):
        """简历包含 JD 所有技能时匹配度应为 100%。"""
        perfect_resume = "Python FastAPI Django Docker Kubernetes MySQL Redis 微服务架构 高并发"
        result = copilot.optimize_resume(perfect_resume, SAMPLE_JD)
        assert result["match_score"] == 100.0


class TestInterviewQuestions:
    """面试题生成测试。"""

    def test_from_jd(self, copilot):
        result = copilot.generate_interview_questions(jd_text=SAMPLE_JD)
        assert result["total_questions"] > 0
        assert len(result["technical_questions"]) > 0

    def test_from_skills(self, copilot):
        result = copilot.generate_interview_questions(skills=["Python", "Docker"])
        assert result["total_questions"] > 0

    def test_by_skill_grouping(self, copilot):
        result = copilot.generate_interview_questions(skills=["Python", "Docker"])
        assert "Python" in result["by_skill"]
        assert "Docker" in result["by_skill"]

    def test_behavioral_questions(self, copilot):
        result = copilot.generate_interview_questions(skills=["Python"])
        assert len(result["behavioral_questions"]) >= 5

    def test_level_filter(self, copilot):
        result = copilot.generate_interview_questions(
            skills=["Python"], focus_level="高级"
        )
        for q in result["technical_questions"]:
            assert q["level"] == "高级"

    def test_unknown_skill(self, copilot):
        result = copilot.generate_interview_questions(skills=["UnknownSkill"])
        assert result["total_questions"] == 0

    def test_mixed_level(self, copilot):
        result = copilot.generate_interview_questions(
            skills=["Python"], focus_level="mixed"
        )
        levels = {q["level"] for q in result["technical_questions"]}
        assert len(levels) > 1

    def test_empty_input(self, copilot):
        result = copilot.generate_interview_questions()
        assert result["total_questions"] == 0


class TestSkillGap:
    """技能差距分析测试。"""

    def test_basic_gap(self, copilot):
        result = copilot.analyze_skill_gap(SAMPLE_RESUME, SAMPLE_JD, city="成都")
        assert "missing_skills" in result
        assert "match_score" in result

    def test_market_info(self, copilot):
        result = copilot.analyze_skill_gap(SAMPLE_RESUME, SAMPLE_JD, city="成都")
        for m in result.get("market_info", []):
            assert "skill" in m
            assert "market_demand" in m
            assert "priority" in m

    def test_learning_suggestions(self, copilot):
        result = copilot.analyze_skill_gap(SAMPLE_RESUME, SAMPLE_JD, city="成都")
        for s in result.get("learn_suggestions", []):
            assert "skill" in s
            assert "path" in s

    def test_no_gap(self, copilot):
        perfect_resume = "Python FastAPI Django Docker Kubernetes MySQL Redis 微服务架构 高并发"
        result = copilot.analyze_skill_gap(perfect_resume, SAMPLE_JD, city="成都")
        assert len(result["missing_skills"]) == 0
        assert "无技能差距" in result["gap_analysis"]

    def test_summary_generated(self, copilot):
        result = copilot.analyze_skill_gap(SAMPLE_RESUME, SAMPLE_JD, city="成都")
        assert "匹配度" in result["summary"]
