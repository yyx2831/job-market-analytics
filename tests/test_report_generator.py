"""报告生成器测试。"""

import sqlite3
import tempfile
from pathlib import Path

import pytest

from src.analytics.report_generator import ReportGenerator


@pytest.fixture
def sample_db():
    """创建临时测试数据库。"""
    tmp = Path(tempfile.mkdtemp()) / "test_report.db"
    conn = sqlite3.connect(str(tmp))
    conn.executescript("""
        CREATE TABLE jobs (
            id INTEGER PRIMARY KEY,
            source TEXT, source_job_id TEXT, title TEXT, company_name TEXT,
            city TEXT, district TEXT,
            salary_text TEXT, salary_min INTEGER, salary_max INTEGER,
            salary_avg INTEGER, salary_months INTEGER, salary_unit TEXT,
            experience TEXT, education TEXT,
            industry TEXT, company_size TEXT, financing_stage TEXT,
            skills TEXT, description TEXT,
            source_url TEXT, publish_time TEXT, crawl_time TEXT,
            created_at TEXT, updated_at TEXT,
            dedupe_key TEXT, collection_batch TEXT,
            is_active INTEGER DEFAULT 1
        );
    """)

    jobs = []
    for i, (src, title, comp, city, stext, smin, smax, savg, smon,
            exp, edu, ind, csize, fstage, skills, desc) in enumerate([
        ("job51", "Python开发", "字节跳动", "成都", "20-30K/月", 20000, 30000, 25000, 13,
         "3-5年", "本科", "互联网", "10000人以上", "已上市",
         '["Python","Docker","MySQL"]', "负责后端开发，需要Python和Docker经验"),
        ("job51", "数据分析师", "腾讯", "成都", "25-35K/月", 25000, 35000, 30000, 15,
         "3-5年", "硕士", "互联网", "10000人以上", "已上市",
         '["SQL","Python","Pandas"]', "负责数据分析和报表"),
        ("job51", "前端工程师", "网易", "杭州", "18-25K/月", 18000, 25000, 21500, 14,
         "1-3年", "本科", "互联网", "10000人以上", "已上市",
         '["React","JavaScript"]', "负责前端开发"),
        ("job51", "Java开发", "美团", "北京", "15-25K/月", 15000, 25000, 20000, 13,
         "1-3年", "本科", "互联网", "10000人以上", "已上市",
         '["Java","Spring","MySQL"]', "负责Java后端"),
        ("job51", "测试工程师", "本地公司", "成都", "8-12K/月", 8000, 12000, 10000, 12,
         "1-3年", "大专", "计算机软件", "50-150人", "A轮",
         '["测试","Linux"]', "负责测试工作"),
    ], start=1):
        jobs.append((
            i, src, None, title, comp, city, None,
            stext, smin, smax, savg, smon, "month",
            exp, edu, ind, csize, fstage,
            skills, desc, f"url{i}", "2026-07-01", "2026-07-01",
            "2026-07-01", "2026-07-01", f"dedup{i}", "batch1", 1,
        ))

    conn.executemany(
        "INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        jobs,
    )
    conn.commit()
    conn.close()
    return tmp


class TestReportGenerator:
    def test_markdown_generation(self, sample_db):
        """测试 Markdown 报告生成。"""
        rg = ReportGenerator(sample_db)
        md = rg.generate(focus_city="成都", output_format="markdown", days=30)

        assert "📊 岗位市场分析周报" in md
        assert "成都" in md
        assert "市场概览" in md
        assert "城市对比" in md
        assert "薪资分析" in md
        assert "技能需求" in md
        assert len(md) > 500

    def test_html_generation(self, sample_db):
        """测试 HTML 报告生成。"""
        rg = ReportGenerator(sample_db)
        html = rg.generate(focus_city="成都", output_format="html", days=30)

        assert "<html" in html
        assert "成都" in html

    def test_overview_data(self, sample_db):
        """测试概览数据。"""
        rg = ReportGenerator(sample_db)
        ov = rg._build_overview(
            __import__("datetime").datetime(2026, 6, 1),
            __import__("datetime").datetime(2026, 7, 1),
        )

        assert ov["total_jobs"] == 5
        assert ov["cities"] >= 3
        assert ov["avg_salary"] > 0

    def test_city_compare(self, sample_db):
        """测试城市对比。"""
        rg = ReportGenerator(sample_db)
        cc = rg._build_city_compare("成都")

        # 测试数据量小，检查返回结构而非数据量
        assert "top_cities" in cc

    def test_salary_analysis(self, sample_db):
        """测试薪资分析。"""
        rg = ReportGenerator(sample_db)
        sa = rg._build_salary_analysis("成都")

        assert "salary_ranges" in sa
        assert len(sa["salary_ranges"]) > 0

    def test_skill_trends(self, sample_db):
        """测试技能趋势。"""
        rg = ReportGenerator(sample_db)
        sk = rg._build_skill_trends("成都")

        assert len(sk["all_top"]) > 0
        assert len(sk["focus_top"]) > 0
        assert "Python" in [s[0] for s in sk["all_top"]]

    def test_quality_report(self, sample_db):
        """测试数据质量报告。"""
        rg = ReportGenerator(sample_db)
        q = rg._build_quality_report()

        assert q["total"] == 5
        assert "score" in q
        assert "nulls" in q

    def test_save_report(self, sample_db, tmp_path):
        """测试保存报告。"""
        rg = ReportGenerator(sample_db)
        md = "# Test Report\n\nHello"
        path = rg.save_report(md, "test_report.md")

        assert path.exists()
        assert path.read_text(encoding="utf-8") == md

    def test_different_time_windows(self, sample_db):
        """测试不同时间窗口。"""
        rg = ReportGenerator(sample_db)
        md7 = rg.generate(focus_city="成都", days=7)
        md30 = rg.generate(focus_city="成都", days=30)

        assert "7 日新增" in md7
        assert "30 日新增" in md30
