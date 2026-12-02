"""AI面试模拟器测试。"""
from __future__ import annotations

import pytest
from src.analytics.interview_simulator import InterviewSimulator, InterviewSession


class TestInterviewSimulator:
    """InterviewSimulator 测试。"""

    @pytest.fixture
    def sim(self):
        return InterviewSimulator()

    def test_start_session(self, sim):
        """启动会话。"""
        s = sim.start_session("Python后端", ["Python", "Django", "MySQL"])
        assert s["session_id"]
        assert s["role"] == "Python后端"
        assert s["skills"] == ["python", "django", "mysql"]
        assert s["mode"] == "technical"
        assert s["current_question"]  # 应有第一个问题
        assert s["questions_asked"] == 0

    def test_start_session_behavioral(self, sim):
        """行为模式。"""
        s = sim.start_session("项目经理", ["项目管理"], mode="behavioral")
        assert s["mode"] == "behavioral"
        assert s["current_question"]

    def test_start_session_with_jd(self, sim):
        """带 JD。"""
        jd = "熟悉Python、Django，有3年以上后端开发经验"
        s = sim.start_session("Python后端", ["Python"], jd_text=jd)
        assert s["jd_context"] == jd[:2000]

    def test_ask_and_score(self, sim):
        """回答+评分。"""
        s = sim.start_session("Python后端", ["Python", "SQL"], mode="technical")
        sid = s["session_id"]

        r1 = sim.ask(sid, "Python是一门解释型语言，我用它开发过Web应用和数据分析项目")
        assert r1["session"] is not None
        assert "score" in r1
        sc = r1["score"]
        assert "technical_depth" in sc
        assert "accuracy" in sc
        assert "completeness" in sc
        assert "clarity" in sc
        assert all(1 <= sc[d] <= 10 for d in ["technical_depth", "accuracy", "completeness", "clarity"])
        assert sc["feedback"]
        assert r1["next_question"] is not None
        assert r1["is_complete"] is False

    def test_full_interview_complete(self, sim):
        """完整面试→自动结束返回报告。"""
        s = sim.start_session("Python后端", ["Python"], max_questions=3)
        sid = s["session_id"]

        for i in range(3):
            r = sim.ask(sid, f"这是第{i+1}题的回答，涉及Python核心特性、设计模式、性能优化等方面。")

        assert r["is_complete"]
        assert "report" in r
        report = r["report"]
        assert report["questions_asked"] == 3
        assert "total_score" in report
        assert "grade" in report
        assert "dimension_scores" in report
        assert "trend" in report
        assert len(report["trend"]) >= 2  # 至少2题有趋势

    def test_short_answer_score(self, sim):
        """过短回答。"""
        s = sim.start_session("Python后端", ["Python"])
        r = sim.ask(s["session_id"], "嗯")
        sc = r["score"]
        assert sc["technical_depth"] <= 3

    def test_empty_answer(self, sim):
        """空回答。"""
        s = sim.start_session("Python后端", ["Python"])
        r = sim.ask(s["session_id"], "")
        sc = r["score"]
        assert sc["technical_depth"] == 1

    def test_get_session(self, sim):
        """获取会话状态。"""
        s = sim.start_session("数据分析师", ["Python", "Pandas"])
        info = sim.get_session(s["session_id"])
        assert info is not None
        assert info["role"] == "数据分析师"

    def test_get_nonexistent_session(self, sim):
        """不存在会话。"""
        assert sim.get_session("nonexist") is None

    def test_end_session_early(self, sim):
        """提前结束。"""
        s = sim.start_session("Python后端", ["Python"], max_questions=5)
        sim.ask(s["session_id"], "第一个问题回答")
        report = sim.end_session(s["session_id"])
        assert report is not None
        assert report["questions_asked"] == 1
        assert "grade" in report

    def test_multiple_modes(self, sim):
        """三种模式都能启动。"""
        for mode in ["technical", "behavioral", "mixed"]:
            s = sim.start_session("工程师", ["Python"], mode=mode)
            assert s["mode"] == mode

    def test_generate_question_diversity(self, sim):
        """问题应有变化。"""
        s = sim.start_session("Python后端", ["Python", "Django"], max_questions=5)
        questions = set()
        for i in range(5):
            r = sim.ask(s["session_id"], f"回答{i+1}: Python的面向对象特性使代码更易维护")
            if i < 4:  # 最后一次可能无next
                q = r.get("next_question", "")
                questions.add(q)
        # 至少2个不同问题
        assert len(questions) >= 2
