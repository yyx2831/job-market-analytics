"""智能周报引擎测试。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from src.analytics.weekly_report import WeeklyReport


@pytest.fixture
def report():
    wr = WeeklyReport()
    yield wr
    wr.close()


class TestWeeklyReport:
    """智能周报测试。"""

    def test_generate(self, report):
        """测试生成周报数据。"""
        data = report.generate(city="成都")
        assert "current" in data
        assert "new_jobs" in data
        assert "salary_trend" in data
        assert "hot_skills" in data
        assert "hot_companies" in data
        assert "snapshot_compare" in data
        assert "city_ranking" in data
        assert "top_jobs" in data

    def test_current_snapshot(self, report):
        """测试当前快照数据。"""
        data = report.generate()
        c = data["current"]
        assert c["active_jobs"] > 0
        assert c["chengdu_jobs"] > 0
        assert c["avg_salary"] > 0
        assert c["chengdu_avg_salary"] > 0
        assert len(c["sources"]) >= 5

    def test_new_jobs(self, report):
        """测试本周新增。"""
        data = report.generate()
        n = data["new_jobs"]
        assert "total" in n
        assert "since" in n
        assert n["total"] >= 0
        assert n.get("成都", 0) >= 0

    def test_salary_trend(self, report):
        """测试薪资趋势。"""
        data = report.generate()
        st = data["salary_trend"]
        assert "national_quantiles" in st
        assert "chengdu_quantiles" in st
        assert "by_experience" in st
        assert "by_education" in st
        q = st["chengdu_quantiles"]
        assert q["P10"] <= q["P50"] <= q["P90"]

    def test_hot_skills(self, report):
        """测试热门技能。"""
        data = report.generate(city="成都")
        hs = data["hot_skills"]
        assert len(hs["national_top15"]) > 0
        assert len(hs["chengdu_top15"]) > 0
        assert len(hs["chengdu_high_salary"]) > 0
        # 验证技能结构
        s = hs["chengdu_top15"][0]
        assert "skill" in s
        assert "count" in s
        assert "avg_salary" in s

    def test_hot_companies(self, report):
        """测试热招公司。"""
        data = report.generate(city="成都")
        hc = data["hot_companies"]
        assert len(hc) > 0
        c = hc[0]
        assert "company" in c
        assert "jobs" in c

    def test_city_ranking(self, report):
        """测试城市排名。"""
        data = report.generate()
        cr = data["city_ranking"]
        assert len(cr) > 0
        assert "北京" in [c["city"] for c in cr] or "成都" in [c["city"] for c in cr]

    def test_top_jobs(self, report):
        """测试精选岗位。"""
        data = report.generate(city="成都")
        tj = data["top_jobs"]
        assert len(tj) > 0
        j = tj[0]
        assert "title" in j
        assert "company" in j
        assert "salary" in j
        assert j["salary"] > 0

    def test_to_html(self, report):
        """测试 HTML 输出。"""
        report.generate(city="成都")
        html = report.to_html()
        assert len(html) > 1000
        assert "<!DOCTYPE html>" in html
        assert "岗位市场周报" in html
        assert "成都" in html
        assert "</html>" in html

    def test_to_markdown(self, report):
        """测试 Markdown 输出。"""
        report.generate(city="成都")
        md = report.to_markdown()
        assert len(md) > 200
        assert "岗位市场周报" in md
        assert "## " in md
        assert "成都" in md

    def test_generate_for_different_cities(self, report):
        """测试不同城市。"""
        for city in ["北京", "上海", "深圳"]:
            data = report.generate(city=city)
            assert data["current"]["chengdu_jobs"] > 0  # 全国
            assert data["salary_trend"]["chengdu_quantiles"]["P50"] > 0

    def test_html_has_all_sections(self, report):
        """测试 HTML 包含所有必要段落。"""
        report.generate(city="成都")
        html = report.to_html()
        sections = ["核心指标", "本周新增", "技能", "薪资分布", "热招公司", "高薪精选"]
        for s in sections:
            assert s in html, f"HTML 缺少段落: {s}"

    def test_markdown_has_all_sections(self, report):
        """测试 Markdown 包含所有必要段落。"""
        report.generate(city="成都")
        md = report.to_markdown()
        sections = ["核心指标", "本周新增", "技能", "薪资分布", "热招公司"]
        for s in sections:
            assert s in md, f"Markdown 缺少段落: {s}"
