"""投递追踪系统测试。"""

import sqlite3
import tempfile
from pathlib import Path

import pandas as pd
import pytest

from src.analytics.application_tracker import (
    STATUS_FLOW, STATUS_MAP, VALID_STATUSES,
    init_tracking_table, add_to_tracking, update_status,
    remove_from_tracking, get_tracking_list, get_tracking_stats,
    get_job_status, add_interview_date,
)


@pytest.fixture
def temp_db(tmp_path):
    """创建临时数据库 + 测试岗位数据。"""
    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("""
        CREATE TABLE jobs (
            id INTEGER PRIMARY KEY,
            title TEXT,
            company_name TEXT,
            city TEXT,
            salary_avg REAL,
            salary_text TEXT,
            experience TEXT,
            education TEXT,
            skills TEXT,
            source TEXT
        )
    """)
    # 插入测试岗位
    test_jobs = [
        (1, "Python开发", "字节跳动", "成都", 20000, "20-30K", "3-5年", "本科", "Python,Docker", "liepin"),
        (2, "数据分析师", "美团", "成都", 15000, "15-20K", "1-3年", "本科", "SQL,Python", "51job"),
        (3, "前端开发", "网易", "杭州", 18000, "18-25K", "3-5年", "本科", "React,Vue", "wangyi"),
    ]
    for job in test_jobs:
        conn.execute(
            "INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?)",
            job
        )
    conn.commit()
    conn.close()
    return str(db_path)


class TestApplicationTracker:

    def test_init_table(self, temp_db):
        """测试表初始化。"""
        init_tracking_table(temp_db)
        conn = sqlite3.connect(temp_db)
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()]
        assert "application_tracking" in tables
        conn.close()

    def test_add_to_tracking(self, temp_db):
        """测试添加追踪。"""
        add_to_tracking(temp_db, job_id=1, status="interested")
        status = get_job_status(temp_db, 1)
        assert status is not None
        assert status["status"] == "interested"
        assert status["job_id"] == 1

    def test_add_duplicate(self, temp_db):
        """测试重复添加（应更新状态）。"""
        add_to_tracking(temp_db, job_id=1, status="interested")
        add_to_tracking(temp_db, job_id=1, status="applied")
        status = get_job_status(temp_db, 1)
        assert status["status"] == "applied"

    def test_update_status(self, temp_db):
        """测试状态更新。"""
        add_to_tracking(temp_db, job_id=1, status="interested")
        update_status(temp_db, 1, "applied")
        status = get_job_status(temp_db, 1)
        assert status["status"] == "applied"
        assert status["applied_date"] is not None

    def test_update_to_offered(self, temp_db):
        """测试更新到 offer 状态。"""
        add_to_tracking(temp_db, job_id=1, status="interested")
        update_status(temp_db, 1, "offered", offer_salary=22000)
        status = get_job_status(temp_db, 1)
        assert status["status"] == "offered"
        assert status["offer_date"] is not None
        assert status["offer_salary"] == 22000

    def test_remove_from_tracking(self, temp_db):
        """测试移除追踪。"""
        add_to_tracking(temp_db, job_id=2, status="interested")
        assert remove_from_tracking(temp_db, 2) is True
        assert get_job_status(temp_db, 2) is None

    def test_remove_nonexistent(self, temp_db):
        """测试移除不存在的记录。"""
        assert remove_from_tracking(temp_db, 999) is False

    def test_get_tracking_list(self, temp_db):
        """测试获取追踪列表。"""
        add_to_tracking(temp_db, 1, "interested")
        add_to_tracking(temp_db, 2, "applied")
        add_to_tracking(temp_db, 3, "interviewing")

        df = get_tracking_list(temp_db)
        assert len(df) == 3
        assert "title" in df.columns
        assert "company_name" in df.columns

    def test_get_tracking_list_filtered(self, temp_db):
        """测试按状态筛选追踪列表。"""
        add_to_tracking(temp_db, 1, "interested")
        add_to_tracking(temp_db, 2, "applied")

        df = get_tracking_list(temp_db, status="applied")
        assert len(df) == 1
        assert df.iloc[0]["status"] == "applied"

    def test_get_tracking_stats(self, temp_db):
        """测试获取统计数据。"""
        add_to_tracking(temp_db, 1, "interested")
        add_to_tracking(temp_db, 2, "applied")
        add_to_tracking(temp_db, 3, "applied")

        stats = get_tracking_stats(temp_db)
        assert stats["total"] == 3
        assert stats["by_status"]["interested"] == 1
        assert stats["by_status"]["applied"] == 2
        assert len(stats["funnel"]) == len(STATUS_FLOW)

    def test_add_interview_date(self, temp_db):
        """测试添加面试日期。"""
        add_to_tracking(temp_db, 1, "interviewing")
        add_interview_date(temp_db, 1, "2026-08-05")
        add_interview_date(temp_db, 1, "2026-08-10")

        status = get_job_status(temp_db, 1)
        import json
        dates = json.loads(status["interview_dates"])
        assert len(dates) == 2
        assert "2026-08-05" in dates
        assert "2026-08-10" in dates

    def test_invalid_status(self, temp_db):
        """测试无效状态。"""
        with pytest.raises(ValueError):
            add_to_tracking(temp_db, 1, status="invalid_status")

    def test_empty_stats(self, temp_db):
        """测试空追踪的统计。"""
        stats = get_tracking_stats(temp_db)
        assert stats["total"] == 0
        assert all(f["count"] == 0 for f in stats["funnel"])
