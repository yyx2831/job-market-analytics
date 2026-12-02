"""岗位发现引擎测试。"""

import pytest
import sqlite3
import tempfile
import os
from pathlib import Path

from src.analytics.job_discovery import (
    is_web_frontend,
    rank_jobs_for_user,
    salary_transparency,
    job_profile_card,
    JobDiscovery,
    JobScore,
    _parse_skills,
    _infer_skills_from_text,
)


# ══════════════════════════════════════════════════════════════
# 1. 岗位清洗器测试
# ══════════════════════════════════════════════════════════════

class TestIsWebFrontend:
    """测试 Web 前端识别。"""

    def test_basic_frontend(self):
        assert is_web_frontend("前端开发工程师", "React Vue") is True

    def test_web_frontend(self):
        assert is_web_frontend("Web前端开发", "HTML CSS JavaScript") is True

    def test_frontend_english(self):
        assert is_web_frontend("Frontend Engineer", "React TypeScript") is True

    def test_ic_chip_excluded(self):
        assert is_web_frontend("数字IC前端设计工程师", "Verilog RTL 芯片设计") is False

    def test_ic_frontend_excluded(self):
        assert is_web_frontend("IC前端综合工程师", "半导体 FPGA") is False

    def test_backend_excluded(self):
        assert is_web_frontend("Java后端开发工程师", "Spring MySQL") is False

    def test_web3_backend_excluded(self):
        assert is_web_frontend("Web3后端开发工程师", "区块链") is False

    def test_intern_excluded(self):
        assert is_web_frontend("实习-前端开发", "React") is False

    def test_parttime_excluded(self):
        assert is_web_frontend("兼职前端", "Vue") is False

    def test_empty_title(self):
        assert is_web_frontend("", "React") is False

    def test_none_title(self):
        assert is_web_frontend(None, "React") is False

    def test_react_in_title(self):
        assert is_web_frontend("React开发工程师", "React Hooks") is True

    def test_vue_in_title(self):
        assert is_web_frontend("Vue前端", "Vue3") is True

    def test_chip_with_web_desc_kept(self):
        """描述中大量 Web 技术词时，即使标题含 IC 也保留。"""
        desc = "React Vue JavaScript CSS HTML webpack 前端工程化"
        assert is_web_frontend("前端设计工程师", desc) is True

    def test_pure_chip_excluded(self):
        """纯芯片岗，描述无 Web 技术。"""
        assert is_web_frontend("前端设计工程师", "Verilog RTL 验证 综合 芯片") is False


# ══════════════════════════════════════════════════════════════
# 2. 智能推荐排序测试
# ══════════════════════════════════════════════════════════════

class TestRankJobs:
    """测试岗位评分排序。"""

    def test_empty_jobs(self):
        scores = rank_jobs_for_user([], ["React"], ["Java"])
        assert scores == []

    def test_perfect_match(self):
        """技能完全匹配的岗位应高分。"""
        jobs = [{
            "id": 1, "title": "前端开发", "company_name": "某公司",
            "salary_avg": 20000, "salary_text": "20K", "experience": "3-5年",
            "education": "本科", "description": "React Vue TypeScript",
            "skills": '["React", "Vue", "TypeScript"]', "source": "51job",
            "company_size": "100-499人", "financing_stage": "A轮",
        }]
        scores = rank_jobs_for_user(
            jobs, ["React", "Vue", "TypeScript"], ["Java"],
            current_salary=13000
        )
        assert len(scores) == 1
        assert scores[0].skill_match == 1.0
        assert scores[0].total_score > 50

    def test_no_skill_match(self):
        """技能完全不匹配应低分。"""
        jobs = [{
            "id": 1, "title": "前端开发", "company_name": "某公司",
            "salary_avg": 20000, "salary_text": "20K", "experience": "3-5年",
            "education": "本科", "description": "Angular Svelte Solid",
            "skills": '["Angular", "Svelte", "Solid"]', "source": "51job",
        }]
        scores = rank_jobs_for_user(
            jobs, ["React", "Vue"], ["Java"]
        )
        assert scores[0].skill_match == 0.0

    def test_salary_uplift(self):
        """薪资提升大的应高分。"""
        high = {"id": 1, "title": "前端", "company_name": "A",
                "salary_avg": 30000, "experience": "3-5年", "education": "本科",
                "description": "React", "skills": '["React"]', "source": "s"}
        low = {"id": 2, "title": "前端", "company_name": "B",
               "salary_avg": 14000, "experience": "3-5年", "education": "本科",
               "description": "React", "skills": '["React"]', "source": "s"}
        scores = rank_jobs_for_user([high, low], ["React"], [], current_salary=13000)
        assert scores[0].job_id == 1  # 高薪排前面

    def test_big_tech_bonus(self):
        """大厂应有成长加分。"""
        big_tech = {"id": 1, "title": "前端", "company_name": "字节跳动",
                    "salary_avg": 20000, "experience": "3-5年", "education": "本科",
                    "description": "React", "skills": '["React"]', "source": "bytedance"}
        normal = {"id": 2, "title": "前端", "company_name": "小公司",
                  "salary_avg": 20000, "experience": "3-5年", "education": "本科",
                  "description": "React", "skills": '["React"]', "source": "51job"}
        scores = rank_jobs_for_user([big_tech, normal], ["React"], [], current_salary=13000)
        big_tech_score = [s for s in scores if s.job_id == 1][0]
        normal_score = [s for s in scores if s.job_id == 2][0]
        assert big_tech_score.growth_potential > normal_score.growth_potential
        assert big_tech_score.is_big_tech is True
        assert normal_score.is_big_tech is False

    def test_ai_bonus(self):
        """AI 方向应有成长加分。"""
        ai_job = {"id": 1, "title": "前端开发", "company_name": "A",
                  "salary_avg": 20000, "experience": "3-5年", "education": "本科",
                  "description": "React AI 大模型 智能化", "skills": '["React"]', "source": "s"}
        normal = {"id": 2, "title": "前端开发", "company_name": "B",
                  "salary_avg": 20000, "experience": "3-5年", "education": "本科",
                  "description": "React 表单 列表", "skills": '["React"]', "source": "s"}
        scores = rank_jobs_for_user([ai_job, normal], ["React"], [], current_salary=13000)
        ai_score = [s for s in scores if s.job_id == 1][0]
        assert ai_score.has_ai_component is True
        assert ai_score.growth_potential > 0.2

    def test_sorted_descending(self):
        """结果应按总分降序。"""
        jobs = [
            {"id": 1, "title": "前端", "company_name": "A", "salary_avg": 15000,
             "experience": "3-5年", "education": "本科", "description": "React",
             "skills": '["React"]', "source": "s"},
            {"id": 2, "title": "前端", "company_name": "字节跳动", "salary_avg": 25000,
             "experience": "3-5年", "education": "本科", "description": "React AI",
             "skills": '["React"]', "source": "bytedance"},
            {"id": 3, "title": "前端", "company_name": "C", "salary_avg": 10000,
             "experience": "1-3年", "education": "本科", "description": "Vue",
             "skills": '["Vue"]', "source": "s"},
        ]
        scores = rank_jobs_for_user(jobs, ["React", "Vue"], [], current_salary=13000)
        for i in range(len(scores) - 1):
            assert scores[i].total_score >= scores[i + 1].total_score

    def test_data_quality_real_vs_predicted(self):
        """真实薪资数据质量应高于预测。"""
        real = {"id": 1, "title": "前端", "company_name": "A", "salary_avg": 20000,
                "salary_predicted": 0, "experience": "3-5年", "education": "本科",
                "description": "React Vue TypeScript JavaScript CSS HTML Webpack",
                "skills": '["React"]', "source": "51job", "company_size": "100-499人",
                "financing_stage": "A轮"}
        predicted = {"id": 2, "title": "前端", "company_name": "B", "salary_avg": 20000,
                     "salary_predicted": 1, "experience": "3-5年", "education": "本科",
                     "description": "React", "skills": '["React"]', "source": "bytedance"}
        scores = rank_jobs_for_user([real, predicted], ["React"], [], current_salary=13000)
        real_score = [s for s in scores if s.job_id == 1][0]
        pred_score = [s for s in scores if s.job_id == 2][0]
        assert real_score.salary_source == "real"
        assert pred_score.salary_source == "predicted"
        assert real_score.data_quality > pred_score.data_quality

    def test_no_jd_penalized(self):
        """无 JD 的岗位应被数据质量维度惩罚。"""
        with_jd = {"id": 1, "title": "前端", "company_name": "A", "salary_avg": 20000,
                   "salary_predicted": 0, "experience": "3-5年", "education": "本科",
                   "description": "React Vue TypeScript JavaScript CSS HTML Webpack" + "x" * 500,
                   "skills": '["React"]', "source": "liepin", "company_size": "100-499人",
                   "financing_stage": "A轮"}
        no_jd = {"id": 2, "title": "前端架构师", "company_name": "B", "salary_avg": 30000,
                 "salary_predicted": 0, "experience": "3-5年", "education": "本科",
                 "description": "", "skills": '["React"]', "source": "liepin"}
        scores = rank_jobs_for_user([with_jd, no_jd], ["React"], [], current_salary=13000)
        with_jd_score = [s for s in scores if s.job_id == 1][0]
        no_jd_score = [s for s in scores if s.job_id == 2][0]
        assert with_jd_score.data_quality > no_jd_score.data_quality
        assert with_jd_score.jd_completeness > no_jd_score.jd_completeness


# ══════════════════════════════════════════════════════════════
# 3. 薪资透视测试
# ══════════════════════════════════════════════════════════════

class TestSalaryTransparency:
    """测试薪资透视。"""

    def test_real_salary(self):
        job = {"salary_avg": 20000, "salary_text": "20K", "salary_predicted": 0, "company_name": "A"}
        all_jobs = [{"salary_avg": s, "company_name": "X"} for s in [10000, 15000, 20000, 25000, 30000]]
        insight = salary_transparency(job, all_jobs)
        assert insight.source == "real"
        assert "真实" in insight.source_label
        assert insight.percentile is not None

    def test_predicted_salary(self):
        job = {"salary_avg": 20000, "salary_text": "20K", "salary_predicted": 1, "company_name": "A"}
        all_jobs = [{"salary_avg": s, "company_name": "X"} for s in [10000, 15000, 20000, 25000, 30000]]
        insight = salary_transparency(job, all_jobs)
        assert insight.source == "predicted"
        assert "预测" in insight.source_label

    def test_unknown_salary(self):
        job = {"salary_avg": 0, "salary_text": "", "salary_predicted": 0, "company_name": "A"}
        all_jobs = [{"salary_avg": s, "company_name": "X"} for s in [10000, 15000, 20000]]
        insight = salary_transparency(job, all_jobs)
        assert insight.source == "unknown"

    def test_market_percentile(self):
        job = {"salary_avg": 25000, "salary_text": "25K", "salary_predicted": 0, "company_name": "A"}
        all_jobs = [{"salary_avg": s, "company_name": "X"} for s in range(5000, 35000, 5000)]
        insight = salary_transparency(job, all_jobs)
        assert insight.percentile is not None
        assert insight.market_p50 is not None

    def test_company_history(self):
        job = {"salary_avg": 20000, "salary_text": "20K", "salary_predicted": 0, "company_name": "字节跳动"}
        all_jobs = [
            {"salary_avg": 18000, "company_name": "字节跳动"},
            {"salary_avg": 22000, "company_name": "字节跳动"},
            {"salary_avg": 15000, "company_name": "其他公司"},
        ]
        insight = salary_transparency(job, all_jobs)
        assert insight.company_history_avg is not None
        assert insight.company_history_avg == 20000  # (18000+22000)/2

    def test_advice_generation(self):
        job = {"salary_avg": 30000, "salary_text": "30K", "salary_predicted": 0, "company_name": "A"}
        all_jobs = [{"salary_avg": s, "company_name": "X"} for s in [10000, 12000, 15000, 18000, 20000]]
        insight = salary_transparency(job, all_jobs)
        assert len(insight.advice) > 0


# ══════════════════════════════════════════════════════════════
# 4. 岗位画像卡测试
# ══════════════════════════════════════════════════════════════

class TestJobProfileCard:
    """测试岗位画像卡。"""

    def test_basic_card(self):
        job = {
            "title": "前端开发工程师", "company_name": "字节跳动",
            "salary_text": "20-35K", "salary_avg": 25000,
            "experience": "3-5年", "education": "本科",
            "district": "天府新区", "source": "bytedance",
            "description": "React Vue TypeScript Node.js" + "x" * 500,
            "skills": '["React", "Vue", "TypeScript", "Node.js"]',
            "company_size": "10000人以上", "financing_stage": "已上市",
            "industry": "互联网",
        }
        card = job_profile_card(job)
        assert card["title"] == "前端开发工程师"
        assert card["company"] == "字节跳动"
        assert card["is_big_tech"] is True
        assert "大厂" in card["company_tags"]
        assert len(card["core_skills"]) > 0
        assert "详细" in card["jd_label"] or "深度" in card["jd_label"]

    def test_no_jd_card(self):
        job = {
            "title": "前端", "company_name": "小公司",
            "salary_text": "10K", "salary_avg": 10000,
            "experience": "1-3年", "education": "本科",
            "district": "", "source": "51job",
            "description": "", "skills": "",
        }
        card = job_profile_card(job)
        assert card["jd_label"] == "无JD"
        assert card["is_big_tech"] is False

    def test_with_score(self):
        job = {
            "title": "前端", "company_name": "字节跳动",
            "salary_text": "25K", "salary_avg": 25000,
            "experience": "3-5年", "education": "本科",
            "description": "React", "skills": '["React"]',
        }
        score = JobScore(
            job_id=1, title="前端", company_name="字节跳动", salary_avg=25000,
            skill_match=1.0, salary_uplift=0.9, growth_potential=0.7,
            accessibility=0.9, data_quality=0.8, total_score=85.0,
            matched_skills=["React"], missing_skills=[],
            salary_source="real", jd_completeness=0.8,
            is_big_tech=True, has_ai_component=False,
        )
        card = job_profile_card(job, score=score)
        assert card["match_score"] == 85.0
        assert card["matched_skills"] == ["React"]

    def test_ai_detection(self):
        job = {
            "title": "前端开发工程师", "company_name": "A",
            "salary_text": "20K", "salary_avg": 20000,
            "experience": "3-5年", "education": "本科",
            "description": "React AI 大模型 智能化平台",
            "skills": '["React"]',
        }
        card = job_profile_card(job)
        assert card["has_ai"] is True


# ══════════════════════════════════════════════════════════════
# 5. 辅助函数测试
# ══════════════════════════════════════════════════════════════

class TestHelpers:
    """测试辅助函数。"""

    def test_parse_skills_json(self):
        result = _parse_skills('["React", "Vue", "TypeScript"]')
        assert result == ["React", "Vue", "TypeScript"]

    def test_parse_skills_csv(self):
        result = _parse_skills("React, Vue, TypeScript")
        assert result == ["React", "Vue", "TypeScript"]

    def test_parse_skills_empty(self):
        assert _parse_skills("") == []
        assert _parse_skills(None) == []

    def test_infer_skills(self):
        text = "需要 React TypeScript Node.js Webpack 开发经验"
        skills = _infer_skills_from_text(text)
        assert "React" in skills
        assert "TypeScript" in skills
        assert "Node.js" in skills
        assert "Webpack" in skills

    def test_infer_skills_default(self):
        skills = _infer_skills_from_text("负责产品开发")
        assert len(skills) > 0  # 有默认值

    def test_generate_inferred_jd_basic(self):
        """测试 JD 增强器基本功能。"""
        from src.analytics.job_discovery import generate_inferred_jd
        job = {
            "title": "高级前端开发工程师",
            "company_name": "字节跳动",
            "salary_text": "20-35K",
            "experience": "3-5年",
            "education": "本科",
            "skills": '["React", "TypeScript", "Node.js"]',
            "company_size": "10000人以上",
            "financing_stage": "已上市",
        }
        jd = generate_inferred_jd(job)
        assert "高级前端开发工程师" in jd
        assert "字节跳动" in jd
        assert "React" in jd
        assert "AI 推断" in jd
        assert len(jd) > 200

    def test_generate_inferred_jd_no_skills(self):
        """无技能字段时也应生成合理推断。"""
        from src.analytics.job_discovery import generate_inferred_jd
        job = {
            "title": "前端开发",
            "company_name": "小公司",
            "salary_text": "10K",
        }
        jd = generate_inferred_jd(job)
        assert "前端开发" in jd
        assert len(jd) > 100

    def test_generate_inferred_jd_ai_title(self):
        """AI 相关岗位应包含 AI 考点。"""
        from src.analytics.job_discovery import generate_inferred_jd
        job = {
            "title": "前端开发工程师（AI平台）",
            "company_name": "A公司",
            "skills": '["React", "Python"]',
        }
        jd = generate_inferred_jd(job)
        assert "AI" in jd or "智能化" in jd


# ══════════════════════════════════════════════════════════════
# 6. 集成测试（使用真实数据库）
# ══════════════════════════════════════════════════════════════

class TestJobDiscoveryIntegration:
    """集成测试 — 使用真实数据库。"""

    @pytest.fixture
    def discovery(self):
        db_path = Path(__file__).parent.parent / "data" / "processed" / "jobs.db"
        if not db_path.exists():
            pytest.skip("数据库不存在")
        return JobDiscovery(db_path)

    def test_discover_frontend_jobs(self, discovery):
        """测试发现前端岗位。"""
        scores, jobs_raw = discovery.discover_jobs(keyword="前端", city="成都")
        assert len(jobs_raw) > 0
        assert len(scores) > 0
        # 清洗后不应包含 IC/芯片岗
        for job in jobs_raw:
            assert "IC" not in job["title"]
            assert "芯片" not in job["title"]
            assert "后端" not in job["title"]

    def test_scores_sorted(self, discovery):
        """评分应降序排列。"""
        scores, _ = discovery.discover_jobs(keyword="前端", city="成都")
        for i in range(len(scores) - 1):
            assert scores[i].total_score >= scores[i + 1].total_score

    def test_market_overview(self, discovery):
        """市场概览应返回有效数据。"""
        overview = discovery.market_overview("成都")
        assert overview["total"] > 0
        assert overview["p50"] > 0
        assert overview["p10"] <= overview["p50"] <= overview["p90"]

    def test_get_job_detail(self, discovery):
        """测试获取岗位详情。"""
        scores, _ = discovery.discover_jobs(keyword="前端", city="成都")
        if scores:
            job = discovery.get_job_detail(scores[0].job_id)
            assert job is not None
            assert job["title"] == scores[0].title
