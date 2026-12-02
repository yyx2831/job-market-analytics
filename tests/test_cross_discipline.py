"""交叉岗识别测试。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.analytics.job_discovery import identify_cross_discipline_jobs


def _make_job(**kwargs):
    defaults = {
        "id": 1,
        "title": "前端开发工程师",
        "company_name": "测试公司",
        "salary_avg": 20000,
        "skills": "JavaScript,React,Vue",
        "description": "",
    }
    defaults.update(kwargs)
    return defaults


class TestCrossDiscipline:
    def test_ai_frontend_title(self):
        job = _make_job(title="前端架构师（AI+低代码）", skills="React,Vue,TypeScript")
        result = identify_cross_discipline_jobs([job], ["Java", "Python", "深度学习"], 13000)
        assert len(result) == 1
        assert result[0].cross_type == "ai_frontend"
        assert "AI" in result[0].cross_label

    def test_ai_frontend_skills(self):
        job = _make_job(title="前端开发工程师", skills="React,机器学习,Python")
        result = identify_cross_discipline_jobs([job], ["Java", "Python", "深度学习"], 13000)
        assert len(result) >= 1
        assert result[0].cross_type == "ai_frontend"

    def test_fullstack(self):
        job = _make_job(title="全栈工程师", skills="React,Node.js,Python")
        result = identify_cross_discipline_jobs([job], ["Java", "Python", "深度学习"], 13000)
        assert len(result) == 1
        assert result[0].cross_type == "fullstack"

    def test_python_frontend(self):
        job = _make_job(title="Web前端开发", skills="React,Python,Vue")
        result = identify_cross_discipline_jobs([job], ["Java", "Python", "深度学习"], 13000)
        assert len(result) == 1
        assert result[0].cross_type == "python_frontend"

    def test_data_viz(self):
        job = _make_job(title="数据可视化工程师", skills="React,ECharts,JavaScript")
        result = identify_cross_discipline_jobs([job], ["Java", "Python", "深度学习"], 13000)
        assert len(result) == 1
        assert result[0].cross_type == "data_viz"

    def test_pure_frontend_not_cross(self):
        """纯前端岗不应被识别为交叉岗。"""
        job = _make_job(title="前端开发工程师", skills="JavaScript,React,Vue,HTML/CSS")
        result = identify_cross_discipline_jobs([job], ["Java", "Python", "深度学习"], 13000)
        assert len(result) == 0

    def test_no_fe_skill_excluded(self):
        """没有前端技能的岗位不识别。"""
        job = _make_job(title="AI算法工程师", skills="Python,TensorFlow,PyTorch")
        result = identify_cross_discipline_jobs([job], ["Java", "Python", "深度学习"], 13000)
        assert len(result) == 0

    def test_salary_uplift(self):
        job = _make_job(title="AI前端", salary_avg=26000, skills="React,Python")
        result = identify_cross_discipline_jobs([job], ["Java", "Python", "深度学习"], 13000)
        assert len(result) == 1
        assert result[0].salary_uplift > 0
        assert abs(result[0].salary_uplift - 1.0) < 0.01  # (26000-13000)/13000 = 100% = 1.0

    def test_sorted_by_salary(self):
        jobs = [
            _make_job(id=1, title="AI前端", salary_avg=15000, skills="React,Python"),
            _make_job(id=2, title="AI前端", salary_avg=30000, skills="React,Python"),
            _make_job(id=3, title="AI前端", salary_avg=20000, skills="React,Python"),
        ]
        result = identify_cross_discipline_jobs(jobs, ["Java", "Python", "深度学习"], 13000)
        assert len(result) == 3
        assert result[0].salary_avg >= result[1].salary_avg >= result[2].salary_avg

    def test_user_advantage_text(self):
        job = _make_job(title="AI前端架构师", skills="React,深度学习")
        result = identify_cross_discipline_jobs([job], ["Java", "Python", "深度学习"], 13000)
        assert len(result) == 1
        assert "深度学习" in result[0].user_advantage
