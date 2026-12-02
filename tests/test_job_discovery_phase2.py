"""Phase 2 功能测试：清洗器补漏、占位符JD、投/不投建议、稀缺优势、变化追踪。"""

import sqlite3
import tempfile
import os
from pathlib import Path

import pytest

from src.analytics.job_discovery import (
    is_web_frontend,
    is_placeholder_jd,
    generate_recommendation,
    identify_scarce_skills,
    track_job_changes,
    JobScore,
    JobRecommendation,
    SkillScarcity,
    JobChange,
)


# ══════════════════════════════════════════════════════════════
# 2.1 清洗器补漏
# ══════════════════════════════════════════════════════════════

class TestCleanerPhase2:
    """Phase 2 清洗器补漏测试。"""

    def test_ic_digital_frontend_excluded(self):
        """IC 数字前端设计应被排除。"""
        assert not is_web_frontend("数字前端设计", "")
        assert not is_web_frontend("数字IC前端设计工程师", "")
        assert not is_web_frontend("ic数字前端设计（PMIC-AUTO)", "")
        assert not is_web_frontend("资深数字前端设计&IC验证", "")

    def test_damoin_ic_excluded(self):
        """达摩院 AI 硬件方向是 IC 不是 Web 前端。"""
        assert not is_web_frontend(
            "达摩院-数字前端设计工程师 (AI硬件方向）-计算技术",
            "RTL 设计实现，集成等工作"
        )

    def test_intern_excluded(self):
        """实习/兼职应被排除。"""
        assert not is_web_frontend("初级web前端/实习", "")
        assert not is_web_frontend("前端开发实习生", "")
        assert not is_web_frontend("web前端开发实习生", "")
        assert not is_web_frontend("Web中高级工程师（兼职）", "")

    def test_backend_excluded(self):
        """后端岗位应被排除。"""
        assert not is_web_frontend("asp.net(.net core)C# WEB高级开发工程师", "")
        assert not is_web_frontend("Web3后端开发工程师-行情数据（远程）", "")

    def test_web_research_excluded(self):
        """WEB研发工程师（全栈）应被排除。"""
        assert not is_web_frontend(
            "WEB研发工程师",
            "负责公司产品Web部分的全栈开发，涵盖后端接口设计"
        )

    def test_web_fullstack_excluded_no_fe_keyword(self):
        """Web全栈开发工程师无'前端'白名单词，应被排除。"""
        assert not is_web_frontend("Web全栈开发工程师", "")

    def test_pure_frontend_kept(self):
        """纯前端岗位应保留。"""
        assert is_web_frontend("前端开发工程师", "")
        assert is_web_frontend("高级前端开发工程师-客服平台", "")
        assert is_web_frontend("前端开发工程师-豆包", "")
        assert is_web_frontend("WEB前端开发", "")

    def test_frontend_fullstack_kept(self):
        """前端全栈应保留（前端在前，全栈是加分）。"""
        assert is_web_frontend("前端全栈开发工程师", "")
        assert is_web_frontend("高级前端/全栈研发工程师|AI教育出海方向", "")
        assert is_web_frontend("全栈Lead(前端+Python+英文流利)", "")


# ══════════════════════════════════════════════════════════════
# 2.2 占位符 JD 识别
# ══════════════════════════════════════════════════════════════

class TestPlaceholderJD:
    """占位符 JD 识别测试。"""

    def test_known_placeholder_1(self):
        """51job 标准占位符。"""
        assert is_placeholder_jd(
            "负责 Web 前端开发，参与组件库建设和性能优化，熟悉 React/Vue 技术栈，有 TypeScript 项目经验。"
        )

    def test_known_placeholder_2(self):
        """51job 第二种占位符。"""
        assert is_placeholder_jd(
            "计算机软件相关专业本科以上学历，熟悉web前端开发技术，了解qt界面开发，工作规范积极，学习能力强。"
        )

    def test_generic_placeholder_pattern(self):
        """通用占位符模式（50-80字 + 精确匹配 React/Vue + TypeScript）。"""
        # 精确匹配占位符模板
        assert is_placeholder_jd(
            "负责 Web 前端开发，参与组件库建设和性能优化，熟悉 React/Vue 技术栈，有 TypeScript 项目经验。"
        )
        # 不应误判有细节的真实短JD
        assert not is_placeholder_jd(
            "负责前端开发，使用React/Vue技术栈，有TypeScript经验，参与组件开发。"
        )

    def test_real_jd_not_placeholder(self):
        """真实 JD 不应被识别为占位符。"""
        real_jd = """
        岗位职责：
        1. 负责客服平台前端开发，使用 React + TypeScript
        2. 参与组件库建设和性能优化
        3. 与产品、设计紧密合作，交付高质量产品
        任职要求：
        1. 本科及以上学历，3年以上前端开发经验
        2. 精通 React/Vue，熟悉 TypeScript
        3. 有大型项目经验者优先
        """
        assert not is_placeholder_jd(real_jd)

    def test_empty_description(self):
        """空描述应被识别为占位符（Phase 3 更新）。"""
        assert is_placeholder_jd("")
        assert is_placeholder_jd(None)

    def test_short_description(self):
        """短描述不是占位符。"""
        assert not is_placeholder_jd("前端开发")


# ══════════════════════════════════════════════════════════════
# 2.4 投/不投建议引擎
# ══════════════════════════════════════════════════════════════

class TestRecommendationEngine:
    """投/不投建议引擎测试。"""

    def _make_score(self, **kwargs):
        """构造测试用 JobScore。"""
        defaults = dict(
            job_id=1, title="前端开发", company_name="测试公司",
            salary_avg=20000, skill_match=0.8, salary_uplift=0.54,
            growth_potential=0.8, accessibility=0.8, data_quality=0.7,
            total_score=75, matched_skills=["React", "Vue"],
            missing_skills=["Node.js"], salary_source="real",
            jd_completeness=0.8, is_big_tech=True, has_ai_component=False,
        )
        defaults.update(kwargs)
        return JobScore(**defaults)

    def _make_job(self, **kwargs):
        """构造测试用岗位 dict。"""
        defaults = dict(
            id=1, title="前端开发", company_name="测试公司",
            salary_avg=20000, description="a" * 200, skills="React Vue",
        )
        defaults.update(kwargs)
        return defaults

    def test_strong_recommendation(self):
        """高分 + 高匹配 + 大厂 + 薪资提升 → 强烈推荐。"""
        score = self._make_score()
        job = self._make_job()
        rec = generate_recommendation(score, job, ["React", "Vue"], ["Python"], 13000)
        assert rec.level == "strong"
        assert "强烈推荐" in rec.label
        assert len(rec.reasons) >= 2

    def test_worth_trying(self):
        """中等分数 + 部分匹配 → 值得尝试。"""
        score = self._make_score(
            total_score=62, skill_match=0.5, salary_uplift=0.1,
            is_big_tech=False, salary_source="real"
        )
        job = self._make_job()
        rec = generate_recommendation(score, job, ["React"], [], 13000)
        assert rec.level in ("worth", "strong")
        assert "值得" in rec.label or "强烈" in rec.label

    def test_watch(self):
        """低分或无JD → 可以关注。"""
        score = self._make_score(
            total_score=48, skill_match=0.3, salary_uplift=0.1,
            is_big_tech=False, salary_source="unknown"
        )
        job = self._make_job(description="")
        rec = generate_recommendation(score, job, ["React"], [], 13000)
        assert rec.level == "watch"
        assert "关注" in rec.label

    def test_skip(self):
        """低匹配 + 薪资低于当前 → 不建议。"""
        score = self._make_score(
            total_score=35, skill_match=0.15, salary_uplift=-0.1,
            salary_avg=10000, is_big_tech=False, salary_source="real"
        )
        job = self._make_job(salary_avg=10000)
        rec = generate_recommendation(score, job, [], [], 13000)
        assert rec.level == "skip"
        assert "不建议" in rec.label

    def test_predicted_salary_risk(self):
        """预测薪资应标注风险。"""
        score = self._make_score(salary_source="predicted")
        job = self._make_job()
        rec = generate_recommendation(score, job, ["React"], [], 13000)
        assert any("预测" in r for r in rec.risks)

    def test_no_jd_risk(self):
        """无JD应标注风险。"""
        score = self._make_score()
        job = self._make_job(description="")
        rec = generate_recommendation(score, job, ["React"], [], 13000)
        assert any("JD" in r or "推断" in r for r in rec.risks)

    def test_bonus_skill_in_jd(self):
        """用户加分技能在JD中出现应作为理由。"""
        score = self._make_score()
        job = self._make_job(description="需要Python和深度学习经验")
        rec = generate_recommendation(score, job, ["React"], ["Python", "深度学习"], 13000)
        assert any("Python" in r or "稀缺" in r for r in rec.reasons)

    def test_none_description_handled(self):
        """description 为 None 不应崩溃。"""
        score = self._make_score()
        job = self._make_job(description=None, skills=None, title=None)
        rec = generate_recommendation(score, job, ["React"], [], 13000)
        assert rec.level in ("strong", "worth", "watch", "skip")


# ══════════════════════════════════════════════════════════════
# 2.5 稀缺优势识别
# ══════════════════════════════════════════════════════════════

class TestSkillScarcity:
    """稀缺优势识别测试。"""

    def test_scarce_skill_identified(self):
        """市场少见的技能应标记为稀缺。"""
        jobs = [
            {"title": "前端", "skills": '["React", "Vue"]', "description": ""},
            {"title": "前端", "skills": '["React", "JavaScript"]', "description": ""},
            {"title": "前端", "skills": '["Vue"]', "description": ""},
        ]
        results = identify_scarce_skills(jobs, ["React", "深度学习"], [], "成都")
        # 深度学习在3个岗位中0个要求 → 极稀缺
        dl = next(r for r in results if r.skill == "深度学习")
        assert dl.value.startswith("🌟")
        assert dl.scarcity == 1.0

    def test_common_skill_identified(self):
        """常见技能应标记为常规。"""
        jobs = [
            {"title": "前端", "skills": '["React"]', "description": ""},
            {"title": "前端", "skills": '["React"]', "description": ""},
            {"title": "前端", "skills": '["React"]', "description": ""},
        ]
        results = identify_scarce_skills(jobs, ["React"], [], "成都")
        react = next(r for r in results if r.skill == "react")
        assert "常规" in react.value
        assert react.scarcity == 0.0  # 3/3 → scarcity = 0

    def test_empty_jobs(self):
        """空岗位列表不崩溃。"""
        results = identify_scarce_skills([], ["React"], [], "成都")
        assert results == []

    def test_sorted_by_scarcity(self):
        """结果应按稀缺度降序。"""
        jobs = [
            {"title": "前端", "skills": '["React", "Vue"]', "description": ""},
            {"title": "前端", "skills": '["React"]', "description": ""},
        ]
        results = identify_scarce_skills(jobs, ["React", "Vue", "Python"], [], "成都")
        scarcities = [r.scarcity for r in results]
        assert scarcities == sorted(scarcities, reverse=True)

    def test_bonus_skill_high_scarcity(self):
        """加分技能（Python）在前端市场应高稀缺。"""
        jobs = [
            {"title": "前端", "skills": '["React"]', "description": "需要React"},
            {"title": "前端", "skills": '["Vue"]', "description": "需要Vue"},
        ]
        results = identify_scarce_skills(jobs, ["React"], ["Python"], "成都")
        python = next(r for r in results if r.skill == "python")
        assert python.scarcity > 0.5


# ══════════════════════════════════════════════════════════════
# 2.6 岗位变化追踪
# ══════════════════════════════════════════════════════════════

class TestJobChangeTracking:
    """岗位变化追踪测试。"""

    @pytest.fixture
    def temp_db(self, tmp_path):
        """创建临时测试数据库。"""
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(str(db_path))
        c = conn.cursor()
        c.execute("""CREATE TABLE jobs (
            id INTEGER PRIMARY KEY, title TEXT, company_name TEXT,
            city TEXT, salary_avg REAL, source TEXT,
            description TEXT, skills TEXT, is_active INTEGER,
            crawl_time TEXT, publish_time TEXT
        )""")
        # 新增岗位（7天内）
        c.execute("""INSERT INTO jobs VALUES (
            1, '前端开发工程师', '测试公司', '成都', 15000, '51job',
            'test', '["React"]', 1, '2026-08-02', '2026-08-02'
        )""")
        # 过期岗位（30天前发布）
        c.execute("""INSERT INTO jobs VALUES (
            2, '高级前端', '旧公司', '成都', 20000, 'liepin',
            'test', '["Vue"]', 1, '2026-07-01', '2026-06-15'
        )""")
        conn.commit()
        conn.close()
        return db_path

    def test_new_jobs_detected(self, temp_db):
        """检测7天内新增岗位。"""
        changes = track_job_changes(str(temp_db), "成都", 7)
        new_changes = [c for c in changes if c.change_type == "new"]
        assert len(new_changes) >= 1
        assert new_changes[0].change_label == "🆕 新增"

    def test_expiring_jobs_detected(self, temp_db):
        """检测即将过期岗位。"""
        changes = track_job_changes(str(temp_db), "成都", 7)
        expiring = [c for c in changes if c.change_type == "expiring"]
        assert len(expiring) >= 1
        assert expiring[0].change_label == "⏰ 即将过期"

    def test_empty_db_handled(self, tmp_path):
        """空数据库不崩溃。"""
        db_path = tmp_path / "empty.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE jobs (id INTEGER, title TEXT, company_name TEXT, city TEXT, salary_avg REAL, source TEXT, description TEXT, skills TEXT, is_active INTEGER, crawl_time TEXT, publish_time TEXT)")
        conn.commit()
        conn.close()
        changes = track_job_changes(str(db_path), "成都", 7)
        assert changes == []

    def test_change_has_all_fields(self, temp_db):
        """变化记录包含所有字段。"""
        changes = track_job_changes(str(temp_db), "成都", 7)
        for ch in changes:
            assert ch.job_id > 0
            assert ch.title
            assert ch.company_name
            assert ch.change_type in ("new", "expiring")
            assert ch.change_label
            assert ch.detail
            assert ch.salary_avg >= 0
