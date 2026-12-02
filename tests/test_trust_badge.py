"""数据可信度徽章模块测试。"""
import pytest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.analytics.job_discovery import (
    assess_trust_level,
    TrustLevel,
    TRUST_META,
    trust_badge_html,
    JobDiscovery,
)


@pytest.fixture
def db_path():
    return str(ROOT / "data" / "processed" / "jobs.db")


class TestTrustLevel:
    """可信度等级评估。"""

    def test_gold_real_jd_real_salary_many_skills(self):
        """金标：真实JD(>200字) + 真实薪资 + 技能≥3。"""
        job = {
            "description": "负责Web前端开发，使用React/Vue/TypeScript进行项目开发，"
                           "需要3年以上经验，本科及以上学历。"
                           "岗位职责：1. 负责产品前端开发 2. 参与架构设计 3. 优化性能 4. 代码审查 5. 团队协作。"
                           "任职要求：1. 精通JavaScript 2. 熟悉React 3. 了解Node.js 4. 有组件库经验 5. 良好沟通能力。"
                           "我们提供有竞争力的薪资和福利，六险一金，弹性工作制，欢迎加入。",
            "salary_avg": 15000,
            "salary_predicted": False,
            "skills": '["JavaScript", "React", "Vue", "TypeScript"]',
        }
        level, detail = assess_trust_level(job)
        assert level == TrustLevel.GOLD
        assert detail["jd_quality"] == "real"
        assert detail["salary_quality"] == "real"
        assert detail["skill_count"] >= 3

    def test_silver_predicted_salary(self):
        """银标：有JD + 预测薪资 + 有技能。"""
        job = {
            "description": "负责前端开发，使用React技术栈，参与产品开发。" * 3,
            "salary_avg": 20000,
            "salary_predicted": True,
            "skills": '["React", "Vue"]',
        }
        level, detail = assess_trust_level(job)
        assert level == TrustLevel.SILVER
        assert detail["salary_quality"] == "predicted"

    def test_bronze_no_jd_has_salary(self):
        """铜标：无JD但有薪资。"""
        job = {
            "description": "",
            "salary_avg": 25000,
            "salary_predicted": False,
            "skills": "",
        }
        level, detail = assess_trust_level(job)
        assert level == TrustLevel.BRONZE
        # 空描述被 is_placeholder_jd 判为占位符
        assert detail["jd_quality"] in ("none", "placeholder")

    def test_bronze_placeholder_jd(self):
        """铜标：占位符JD。"""
        job = {
            "description": "负责 Web 前端开发，参与组件库建设和性能优化，"
                           "熟悉 React/Vue 技术栈，有 TypeScript 项目经验。",
            "salary_avg": 12000,
            "salary_predicted": False,
            "skills": '["React", "Vue"]',
        }
        level, detail = assess_trust_level(job)
        assert level == TrustLevel.BRONZE
        assert detail["is_placeholder"] is True

    def test_none_no_salary_no_jd(self):
        """无标：缺关键字段。"""
        job = {
            "description": "",
            "salary_avg": 0,
            "salary_predicted": False,
            "skills": "",
        }
        level, detail = assess_trust_level(job)
        assert level == TrustLevel.NONE

    def test_detail_structure(self):
        """返回详情结构完整。"""
        job = {"description": "test", "salary_avg": 10000, "salary_predicted": False, "skills": '["JS"]'}
        _, detail = assess_trust_level(job)
        for key in ["level", "label", "desc", "color", "bg", "score",
                     "jd_quality", "jd_len", "salary_quality", "skill_count",
                     "jd_score", "sal_score", "skill_score", "is_placeholder"]:
            assert key in detail

    def test_trust_meta_completeness(self):
        """TRUST_META 四个等级都有元数据。"""
        for level in TrustLevel:
            assert level in TRUST_META
            meta = TRUST_META[level]
            assert "label" in meta
            assert "desc" in meta
            assert "color" in meta
            assert "bg" in meta
            assert "score" in meta


class TestTrustBadgeHTML:
    """徽章 HTML 生成。"""

    def test_badge_html_contains_label(self):
        """HTML 包含标签文字。"""
        job = {"description": "x" * 250, "salary_avg": 10000, "salary_predicted": False, "skills": '["a","b","c"]'}
        _, detail = assess_trust_level(job)
        html = trust_badge_html(detail)
        assert "金标" in html or "银标" in html or "铜标" in html or "无标" in html

    def test_badge_html_has_style(self):
        """HTML 有样式。"""
        job = {"description": "", "salary_avg": 0, "salary_predicted": False, "skills": ""}
        _, detail = assess_trust_level(job)
        html = trust_badge_html(detail)
        assert "background:" in html
        assert "border-radius:" in html


class TestRealWorld:
    """真实数据验证。"""

    def test_distribution(self, db_path):
        """真实数据可信度分布。"""
        d = JobDiscovery(db_path)
        _, jobs = d.discover_jobs(keyword="前端", city="成都")
        from collections import Counter
        level_count = Counter()
        for j in jobs:
            lvl, _ = assess_trust_level(j)
            level_count[lvl] += 1
        # 至少有金标和铜标
        assert level_count[TrustLevel.GOLD] > 0
        assert level_count[TrustLevel.BRONZE] > 0
        # 总数一致
        assert sum(level_count.values()) == len(jobs)

    def test_bytedance_silver(self, db_path):
        """字节跳动岗位应为银标（有JD+预测薪资+有技能）。"""
        d = JobDiscovery(db_path)
        _, jobs = d.discover_jobs(keyword="前端", city="成都")
        byte_jobs = [j for j in jobs if j.get("company_name") == "字节跳动"]
        if byte_jobs:
            # 字节有JD的岗位应为银标（预测薪资）
            jd_jobs = [j for j in byte_jobs if len(j.get("description", "") or "") > 50]
            if jd_jobs:
                level, detail = assess_trust_level(jd_jobs[0])
                assert level in (TrustLevel.SILVER, TrustLevel.GOLD)

    def test_liepin_bronze(self, db_path):
        """猎聘无JD岗位应为铜标。"""
        d = JobDiscovery(db_path)
        _, jobs = d.discover_jobs(keyword="前端", city="成都")
        liepin_jobs = [j for j in jobs if j.get("source") == "liepin"]
        if liepin_jobs:
            level, detail = assess_trust_level(liepin_jobs[0])
            assert level == TrustLevel.BRONZE
            # 猎聘无JD，空描述被判定为 placeholder 或 none
            assert detail["jd_quality"] in ("none", "placeholder")
