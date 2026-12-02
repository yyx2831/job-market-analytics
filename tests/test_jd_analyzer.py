"""JD 分析引擎测试。"""

import sqlite3
import tempfile
from pathlib import Path

import pytest

from src.analytics.jd_analyzer import JDAnalyzer, EXTENDED_SKILLS, SOFT_SKILLS, JOB_ACTIVITIES


@pytest.fixture
def sample_db():
    """创建临时测试数据库。"""
    tmp = Path(tempfile.mkdtemp()) / "test_jd.db"
    conn = sqlite3.connect(str(tmp))
    conn.executescript("""
        CREATE TABLE jobs (
            id INTEGER PRIMARY KEY,
            source TEXT, title TEXT, company_name TEXT,
            city TEXT, district TEXT,
            salary_text TEXT, salary_avg REAL, salary_min REAL, salary_max REAL,
            salary_months INTEGER, experience TEXT, education TEXT,
            industry TEXT, company_size TEXT, skills TEXT, description TEXT,
            source_url TEXT, publish_time TEXT, crawl_time TEXT, is_active INTEGER DEFAULT 1
        );
    """)

    jobs = [
        (1, "job51", "Python后端工程师", "腾讯", "成都", "高新区",
         "15-25K/月", 20000, 15000, 25000, 13, "3-5年", "本科",
         "互联网", "10000人以上", '["Python","Docker","MySQL"]',
         "负责后端系统设计和开发，使用Python/Django框架。要求熟悉Linux、Docker、Kubernetes。需要良好的沟通能力和责任心，能跨团队协作。",
         "https://example.com/1", "2026-07-02", "2026-07-02 12:00:00"),
        (2, "job51", "数据分析师", "字节跳动", "成都", "武侯区",
         "20-30K/月", 25000, 20000, 30000, 15, "3-5年", "本科",
         "互联网", "10000人以上", '["SQL","Python","Pandas"]',
         "负责数据分析和数据可视化，使用Pandas、NumPy处理数据。需要了解数据仓库、ETL流程。要求学习能力强，有创新思维。",
         "https://example.com/2", "2026-07-02", "2026-07-02 12:00:00"),
        (3, "job51", "前端开发工程师", "美团", "北京", "朝阳区",
         "18-28K/月", 23000, 18000, 28000, 14, "1-3年", "本科",
         "互联网", "10000人以上", '["React","JavaScript"]',
         "负责前端开发，使用React、Vue、TypeScript。熟悉Webpack、Vite构建工具。需要抗压能力和逻辑思维。",
         "https://example.com/3", "2026-07-02", "2026-07-02 12:00:00"),
    ]
    conn.executemany(
        "INSERT INTO jobs (id, source, title, company_name, city, district, salary_text, salary_avg, salary_min, salary_max, salary_months, experience, education, industry, company_size, skills, description, source_url, publish_time, crawl_time) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        jobs,
    )
    conn.commit()
    conn.close()
    return tmp


class TestJDAnalyzer:
    def test_analyze_single_jd(self, sample_db):
        """测试单条 JD 分析。"""
        analyzer = JDAnalyzer(sample_db)
        result = analyzer.analyze_jd(job_id=1)

        assert result["title"] == "Python后端工程师"
        assert result["company"] == "腾讯"
        assert "Python" in result["existing_skills"]
        assert "Docker" in result["existing_skills"]

        # JD 应该能发现额外技能
        assert "Django" in result["jd_extracted_skills"]
        assert "Kubernetes" in result["jd_extracted_skills"]
        assert "Linux" in result["jd_extracted_skills"]

        # 软技能
        assert "沟通能力" in result["soft_skills"]
        assert "责任心" in result["soft_skills"]

        # 工作内容
        assert "编码开发" in result["activities"]
        assert "系统设计" in result["activities"]

    def test_batch_analyze(self, sample_db):
        """测试批量分析。"""
        analyzer = JDAnalyzer(sample_db)
        result = analyzer.batch_analyze(city="成都", limit=10)

        assert result["total_analyzed"] == 2  # 成都 2 条
        assert len(result["skill_frequency"]) > 0

        # Python 应该出现
        skills = [s[0] for s in result["skill_frequency"]]
        assert "Python" in skills

        # 应该有工作内容
        assert len(result["top_activities"]) > 0

        # 应该有软技能
        assert len(result["top_soft_skills"]) > 0

    def test_career_path(self, sample_db):
        """测试职业路径规划。"""
        analyzer = JDAnalyzer(sample_db)
        analyzer.batch_analyze(city="成都", limit=10)

        path = analyzer.career_path("Python", current_skills=["Python"])

        assert path["direction"] == "Python"
        assert "Python" in path["current_skills"]
        assert len(path["skills_to_learn"]) > 0 or len(path["skills_you_have"]) > 0
        assert path["coverage_pct"] >= 0

    def test_career_path_with_many_skills(self, sample_db):
        """测试有很多技能时的路径规划。"""
        analyzer = JDAnalyzer(sample_db)
        analyzer.batch_analyze(city=None, limit=10)

        path = analyzer.career_path("Python", current_skills=["Python", "MySQL", "Docker", "Linux"])

        assert path["coverage_pct"] > 0
        # 应该有已有技能
        have_skills = [s["skill"] for s in path["skills_you_have"]]
        assert "Python" in have_skills

    def test_skill_extraction_from_text(self, sample_db):
        """测试技能提取。"""
        analyzer = JDAnalyzer(sample_db)
        text = "需要熟悉 React、Vue、TypeScript 和 Node.js"
        skills = analyzer._extract_skills_from_text(text)

        assert "React" in skills
        assert "Vue" in skills
        assert "TypeScript" in skills
        assert "Node.js" in skills

    def test_soft_skills_extraction(self, sample_db):
        """测试软技能识别。"""
        analyzer = JDAnalyzer(sample_db)
        text = "要求良好的沟通能力和团队协作精神，具备较强的学习能力和问题解决能力"
        skills = analyzer._extract_soft_skills(text)

        assert "沟通能力" in skills
        assert "学习能力" in skills
        assert "问题解决" in skills

    def test_activities_extraction(self, sample_db):
        """测试工作内容识别。"""
        analyzer = JDAnalyzer(sample_db)
        text = "负责系统设计和编码开发，参与需求评审和代码审查，定期做技术分享"
        activities = analyzer._extract_activities(text)

        assert "系统设计" in activities
        assert "编码开发" in activities
        assert "需求评审" in activities
        assert "代码审查" in activities
        assert "技术分享" in activities

    def test_jd_summary(self, sample_db):
        """测试 JD 摘要。"""
        analyzer = JDAnalyzer(sample_db)
        desc = "负责后端系统设计和开发。使用Python框架。需要沟通能力。"
        summary = analyzer._summarize_jd(desc, max_sentences=2)

        assert len(summary) > 0
        assert "系统设计" in summary

    def test_extended_skills_coverage(self):
        """测试扩展技能词典覆盖面。"""
        assert len(EXTENDED_SKILLS) >= 50
        assert "Python" in EXTENDED_SKILLS
        assert "Docker" in EXTENDED_SKILLS
        assert "LLM" in EXTENDED_SKILLS

    def test_soft_skills_dict(self):
        """测试软技能词典。"""
        assert len(SOFT_SKILLS) >= 8
        assert "沟通能力" in SOFT_SKILLS
        assert "学习能力" in SOFT_SKILLS

    def test_activities_dict(self):
        """测试工作内容词典。"""
        assert len(JOB_ACTIVITIES) >= 10
        assert "编码开发" in JOB_ACTIVITIES
        assert "系统设计" in JOB_ACTIVITIES
