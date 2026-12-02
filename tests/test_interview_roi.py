"""面试 ROI 评估模块测试。"""
import pytest
from src.analytics.job_discovery import (
    JobScore,
    estimate_interview_roi,
    InterviewROI,
)


def make_score(**kwargs):
    """构造测试用 JobScore。"""
    defaults = dict(
        job_id=1, title="前端开发工程师", company_name="测试公司",
        salary_avg=18000, salary_source="real",
        skill_match=0.7, salary_uplift=0.38, growth_potential=0.8,
        accessibility=0.9, data_quality=0.7,
        total_score=75.0,
        matched_skills=["JavaScript", "React", "Vue", "TypeScript"],
        missing_skills=["Node.js"],
        is_big_tech=False, has_ai_component=False,
        jd_completeness=0.6,
    )
    defaults.update(kwargs)
    return JobScore(**defaults)


def make_job(**kwargs):
    defaults = dict(
        id=1, title="前端开发工程师", company_name="测试公司",
        salary_avg=18000, salary_text="15-20K·14薪",
        experience="3-5年", education="本科",
        description="负责前端开发，使用 React/Vue 技术栈" + "x" * 200,
    )
    defaults.update(kwargs)
    return defaults


class TestInterviewROI:
    def test_basic_roi(self):
        score = make_score()
        job = make_job()
        roi = estimate_interview_roi(
            score, job, ["JavaScript", "React", "Vue", "TypeScript"],
            ["Java", "Python"], 13000, "成都"
        )
        assert roi.job_id == 1
        assert roi.salary_uplift > 0
        assert 0 < roi.offer_probability < 1
        assert roi.roi_ratio > 0
        assert roi.roi_label in ["🟢 高 ROI", "🔵 中等 ROI", "🟡 低 ROI", "🔴 负 ROI"]

    def test_high_roi_low_gap(self):
        """技能差距小+高薪 = 高 ROI。"""
        score = make_score(
            salary_avg=25000, salary_uplift=0.92,
            skill_match=0.9, missing_skills=[],
            total_score=90,
        )
        job = make_job(salary_avg=25000)
        roi = estimate_interview_roi(
            score, job, ["JavaScript", "React", "Vue", "TypeScript", "Node.js"],
            [], 13000, "成都"
        )
        assert roi.skill_gap_hours == 0
        assert roi.roi_ratio > 10
        assert "高" in roi.roi_label or "中等" in roi.roi_label

    def test_negative_roi_big_gap(self):
        """技能差距大+低薪 = 负 ROI。"""
        score = make_score(
            salary_avg=14000, salary_uplift=0.08,
            skill_match=0.2,
            missing_skills=["React", "Vue", "TypeScript", "Node.js", "Webpack", "Docker", "Kubernetes"],
            total_score=30,
        )
        job = make_job(salary_avg=14000)
        roi = estimate_interview_roi(
            score, job, ["JavaScript"],
            [], 13000, "成都"
        )
        assert roi.skill_gap_hours > 50
        assert roi.roi_label in ["🟡 低 ROI", "🔴 负 ROI"]

    def test_offer_probability_bounds(self):
        """Offer 概率在 0.05-0.8 之间。"""
        for match in [0.0, 0.3, 0.6, 0.9, 1.0]:
            score = make_score(skill_match=match, missing_skills=[])
            job = make_job()
            roi = estimate_interview_roi(
                score, job, ["JavaScript", "React", "Vue", "TypeScript"],
                [], 13000, "成都"
            )
            assert 0.05 <= roi.offer_probability <= 0.8

    def test_senior_needs_more_prep(self):
        """资深岗位需要更多准备时间。"""
        # 普通岗位
        score1 = make_score()
        job1 = make_job(title="前端开发工程师")
        roi1 = estimate_interview_roi(
            score1, job1, ["JavaScript", "React"], [], 13000
        )

        # 资深岗位
        score2 = make_score(title="资深前端架构师")
        job2 = make_job(title="资深前端架构师")
        roi2 = estimate_interview_roi(
            score2, job2, ["JavaScript", "React"], [], 13000
        )

        assert roi2.prep_hours > roi1.prep_hours

    def test_skill_gap_detail(self):
        """技能差距详情包含优先级。"""
        score = make_score(
            missing_skills=["React", "Node.js", "Docker", "ECharts"],
        )
        job = make_job()
        roi = estimate_interview_roi(
            score, job, ["JavaScript"], [], 13000
        )
        assert len(roi.skill_gap_detail) == 4
        # React 和 Node.js 是关键
        critical_skills = [d["skill"] for d in roi.skill_gap_detail if "关键" in d["priority"]]
        assert "React" in critical_skills
        assert "Node.js" in critical_skills

    def test_expected_value_calculation(self):
        """期望收益 = 年薪涨幅 * Offer 概率。"""
        score = make_score(salary_avg=20000, salary_uplift=0.54)
        job = make_job(salary_avg=20000)
        roi = estimate_interview_roi(
            score, job, ["JavaScript", "React", "Vue", "TypeScript"],
            [], 13000, "成都"
        )
        expected = roi.salary_uplift * roi.offer_probability
        assert abs(roi.expected_value - expected) < 0.01

    def test_roi_label_thresholds(self):
        """ROI 标签阈值正确。"""
        # 高 ROI：无技能差距 + 高薪
        score = make_score(salary_avg=30000, skill_match=1.0, missing_skills=[])
        job = make_job(salary_avg=30000)
        roi = estimate_interview_roi(
            score, job, ["JavaScript", "React", "Vue", "TypeScript", "Node.js"],
            [], 13000
        )
        assert roi.roi_ratio > 20
        assert "高" in roi.roi_label
