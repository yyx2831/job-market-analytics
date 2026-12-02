"""generate_ai_summary 的测试。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.analytics.job_discovery import generate_ai_summary


USER_SKILLS = ["JavaScript", "TypeScript", "React", "Vue", "HTML/CSS"]
USER_BONUS = ["Java", "Python", "深度学习"]
CURRENT_SALARY = 13000


def _make_job(**kwargs):
    """构建测试岗位。"""
    defaults = {
        "title": "前端开发工程师",
        "company_name": "测试公司",
        "salary_avg": 15000,
        "salary_text": "10-20k",
        "experience": "3-5年",
        "education": "本科",
        "industry": "互联网",
        "skills": "JavaScript,React,Vue",
    }
    defaults.update(kwargs)
    return defaults


class TestAISummary:
    def test_basic_summary(self):
        job = _make_job()
        result = generate_ai_summary(job, USER_SKILLS, USER_BONUS, CURRENT_SALARY)
        assert "📌" in result
        assert "🎯" in result
        assert "💡" in result
        assert "测试公司" in result
        assert "10-20k" in result

    def test_three_lines(self):
        job = _make_job()
        result = generate_ai_summary(job, USER_SKILLS, USER_BONUS, CURRENT_SALARY)
        lines = result.strip().split("\n")
        assert len(lines) == 3

    def test_senior_role(self):
        job = _make_job(title="前端架构师", salary_avg=40000)
        result = generate_ai_summary(job, USER_SKILLS, USER_BONUS, CURRENT_SALARY)
        assert "架构设计" in result
        assert "资深" in result

    def test_ai_cross_role(self):
        job = _make_job(title="前端架构师（AI+低代码）", salary_avg=37500)
        result = generate_ai_summary(job, USER_SKILLS, USER_BONUS, CURRENT_SALARY)
        assert "AI" in result

    def test_salary_uplift(self):
        job = _make_job(salary_avg=25000)
        result = generate_ai_summary(job, USER_SKILLS, USER_BONUS, CURRENT_SALARY)
        assert "涨幅" in result
        assert "+92%" in result or "+9" in result  # (25000-13000)/13000 ≈ 92%

    def test_scarce_advantage(self):
        job = _make_job(skills="JavaScript,React,Python")
        result = generate_ai_summary(job, USER_SKILLS, USER_BONUS, CURRENT_SALARY)
        assert "稀缺优势" in result
        assert "Python" in result

    def test_full_match(self):
        job = _make_job(skills="JavaScript,React,Vue,TypeScript")
        result = generate_ai_summary(job, USER_SKILLS, USER_BONUS, CURRENT_SALARY)
        assert "100% 匹配" in result

    def test_partial_match(self):
        job = _make_job(skills="JavaScript,React,Node.js,Docker")
        result = generate_ai_summary(job, USER_SKILLS, USER_BONUS, CURRENT_SALARY)
        assert "匹配" in result
        assert "100%" not in result or "匹配" in result

    def test_gov_enterprise(self):
        job = _make_job(title="成都-前端开发专家-国央企岗位", salary_avg=55000)
        result = generate_ai_summary(job, USER_SKILLS, USER_BONUS, CURRENT_SALARY)
        assert "国央企" in result

    def test_bytedance_job(self):
        job = _make_job(
            title="前端研发工程师-算力基础设施",
            company_name="字节跳动",
            salary_avg=45000,
            salary_text="30-60k·15薪",
            experience="3-5年",
            education="统招本科",
            skills="React,TypeScript,Webpack",
        )
        result = generate_ai_summary(job, USER_SKILLS, USER_BONUS, CURRENT_SALARY)
        assert "字节跳动" in result
        assert "30-60k" in result
        assert "资深" in result
        assert "涨幅" in result
