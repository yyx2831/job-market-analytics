"""求职全流程看板测试。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import sqlite3
import tempfile
import os
from src.analytics.job_pipeline import JobPipeline, JobPipelineItem, PipelineSummary


def _create_test_db():
    """创建测试数据库。"""
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    conn = sqlite3.connect(db_path)
    conn.executescript("""
        CREATE TABLE jobs (
            id INTEGER PRIMARY KEY,
            title TEXT, company_name TEXT, salary_avg REAL,
            city TEXT, source TEXT, skills TEXT, description TEXT,
            publish_time TEXT
        );
        CREATE TABLE application_tracking (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id INTEGER, status TEXT,
            applied_date TEXT, interview_dates TEXT,
            offer_date TEXT, offer_salary REAL,
            notes TEXT, created_at TEXT, updated_at TEXT
        );
        CREATE TABLE interview_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id INTEGER, review_date TEXT,
            rating REAL, difficulty TEXT,
            interview_type TEXT, questions TEXT,
            good_points TEXT, improvements TEXT,
            experience_summary TEXT, next_steps TEXT
        );
    """)
    # 插入测试数据
    conn.execute("INSERT INTO jobs VALUES (1, '前端工程师', '字节跳动', 20000, '成都', 'bytedance', '[]', 'JD', '2026-08-01')")
    conn.execute("INSERT INTO jobs VALUES (2, '高级前端', '阿里', 25000, '成都', 'alibaba', '[]', 'JD2', '2026-08-02')")
    conn.execute("INSERT INTO jobs VALUES (3, 'Web前端', '腾讯', 18000, '成都', 'tencent_api', '[]', 'JD3', '2026-07-15')")

    # 投递追踪
    conn.execute("INSERT INTO application_tracking (job_id, status, created_at, updated_at) VALUES (1, 'interested', '2026-08-01', '2026-08-01')")
    conn.execute("INSERT INTO application_tracking (job_id, status, applied_date, created_at, updated_at) VALUES (2, 'applied', '2026-08-05', '2026-08-05', '2026-08-05')")
    conn.execute("INSERT INTO application_tracking (job_id, status, offer_salary, offer_date, created_at, updated_at) VALUES (3, 'offered', 22000, '2026-08-08', '2026-07-15', '2026-08-08')")

    # 面试复盘
    conn.execute("INSERT INTO interview_reviews (job_id, review_date, rating, difficulty) VALUES (3, '2026-08-07', 4.0, '中等')")

    conn.commit()
    conn.close()
    return db_path


class TestJobPipeline:

    def test_get_pipeline(self):
        db_path = _create_test_db()
        try:
            pipeline = JobPipeline(db_path)
            result = pipeline.get_pipeline()
            assert isinstance(result, PipelineSummary)
            assert result.total_tracked == 3
        finally:
            os.unlink(db_path)

    def test_funnel_stages(self):
        db_path = _create_test_db()
        try:
            pipeline = JobPipeline(db_path)
            result = pipeline.get_pipeline()
            assert len(result.stages) == 6  # 6个阶段

            # interested=1, applied=1, offered=1
            interested = result.stages[0]
            applied = result.stages[1]
            offered = result.stages[3]
            assert interested.count == 1
            assert applied.count == 1
            assert offered.count == 1
        finally:
            os.unlink(db_path)

    def test_offers(self):
        db_path = _create_test_db()
        try:
            pipeline = JobPipeline(db_path)
            result = pipeline.get_pipeline()
            assert len(result.recent_offers) == 1
            assert result.recent_offers[0]["offer_salary"] == 22000
            assert result.avg_offer_salary == 22000
            assert result.highest_offer == 22000
        finally:
            os.unlink(db_path)

    def test_review_linked(self):
        db_path = _create_test_db()
        try:
            pipeline = JobPipeline(db_path)
            result = pipeline.get_pipeline()
            # job_id=3 has review
            offered_jobs = result.stages[3].jobs
            assert len(offered_jobs) == 1
            assert offered_jobs[0]["has_review"] is True
            assert offered_jobs[0]["review_rating"] == 4.0
        finally:
            os.unlink(db_path)

    def test_suggestions(self):
        db_path = _create_test_db()
        try:
            pipeline = JobPipeline(db_path)
            result = pipeline.get_pipeline()
            assert len(result.suggestions) > 0
        finally:
            os.unlink(db_path)

    def test_empty_pipeline(self):
        fd, db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        conn = sqlite3.connect(db_path)
        conn.executescript("""
            CREATE TABLE jobs (id INTEGER PRIMARY KEY, title TEXT, company_name TEXT, salary_avg REAL, city TEXT, source TEXT, skills TEXT, description TEXT, publish_time TEXT);
            CREATE TABLE application_tracking (id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER, status TEXT, applied_date TEXT, interview_dates TEXT, offer_date TEXT, offer_salary REAL, notes TEXT, created_at TEXT, updated_at TEXT);
        """)
        conn.commit()
        conn.close()
        try:
            pipeline = JobPipeline(db_path)
            result = pipeline.get_pipeline()
            assert result.total_tracked == 0
            assert len(result.suggestions) > 0
        finally:
            os.unlink(db_path)

    def test_conversion_rate(self):
        db_path = _create_test_db()
        try:
            pipeline = JobPipeline(db_path)
            result = pipeline.get_pipeline()
            # 3 total -> interested=1, so interested conv = 1/3 = 33%
            assert result.stages[0].conversion_rate > 0
        finally:
            os.unlink(db_path)

    def test_weekly_activity(self):
        db_path = _create_test_db()
        try:
            pipeline = JobPipeline(db_path)
            result = pipeline.get_pipeline()
            assert len(result.weekly_activity) == 7
        finally:
            os.unlink(db_path)
