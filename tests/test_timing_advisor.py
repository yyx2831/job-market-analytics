"""投递时机建议模块测试。"""
import pytest
import sys
from pathlib import Path
from datetime import datetime, timedelta

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.analytics.job_discovery import (
    job_timing_advisor,
    TimingAdvice,
    JobDiscovery,
)


@pytest.fixture
def db_path():
    return str(ROOT / "data" / "processed" / "jobs.db")


@pytest.fixture
def sample_job():
    """构造一个测试岗位。"""
    return {
        "id": 999,
        "title": "前端开发工程师",
        "company_name": "字节跳动",
        "city": "成都",
        "publish_time": datetime.now().strftime("%Y-%m-%d"),
        "salary_avg": 20000,
    }


@pytest.fixture
def old_job():
    """构造一个老岗位。"""
    return {
        "id": 998,
        "title": "前端开发",
        "company_name": "测试公司",
        "city": "成都",
        "publish_time": (datetime.now() - timedelta(days=45)).strftime("%Y-%m-%d"),
        "salary_avg": 15000,
    }


class TestTimingAdvisor:
    """投递时机顾问。"""

    def test_fresh_job_urgent(self, sample_job, db_path):
        """新发布岗位标记为尽快投递。"""
        result = job_timing_advisor(sample_job, db_path)
        assert result.urgency in ("urgent", "normal")
        assert result.days_since_publish <= 1
        assert result.freshness_score >= 0.9

    def test_old_job_expiring(self, old_job, db_path):
        """超过30天的岗位标记为即将截止。"""
        result = job_timing_advisor(old_job, db_path)
        assert result.urgency == "expiring"
        assert result.freshness_score <= 0.2
        assert "⏰" in result.urgency_label

    def test_timing_advice_dataclass(self, sample_job, db_path):
        """返回数据结构完整。"""
        result = job_timing_advisor(sample_job, db_path)
        assert isinstance(result, TimingAdvice)
        assert result.urgency_label  # non-empty
        assert result.recommendation  # non-empty
        assert result.best_time  # non-empty
        assert len(result.reasons) > 0
        assert len(result.tips) > 0

    def test_competition_level(self, sample_job, db_path):
        """竞争度评估。"""
        result = job_timing_advisor(sample_job, db_path)
        assert result.competition_level in ("低", "中", "高")

    def test_best_time_weekday_morning(self, sample_job, db_path):
        """最佳投递时间包含上午。"""
        result = job_timing_advisor(sample_job, db_path)
        assert "上午" in result.best_time or "现在" in result.best_time

    def test_no_publish_time(self, db_path):
        """无 publish_time 的岗位。"""
        job = {
            "id": 1,
            "title": "前端",
            "company_name": "测试",
            "city": "成都",
            "publish_time": "",
        }
        result = job_timing_advisor(job, db_path)
        assert result.days_since_publish == 0
        assert result.urgency_label  # still returns something

    def test_real_world_byte(self, db_path):
        """真实字节岗位。"""
        d = JobDiscovery(db_path)
        _, jobs = d.discover_jobs(keyword="前端", city="成都")
        byte_job = next(j for j in jobs if j.get("company_name") == "字节跳动")
        result = job_timing_advisor(byte_job, db_path)
        assert result.days_since_publish > 0
        assert len(result.reasons) >= 2
        assert len(result.tips) >= 2

    def test_tips_content(self, sample_job, db_path):
        """投递技巧有内容。"""
        result = job_timing_advisor(sample_job, db_path)
        for tip in result.tips:
            assert isinstance(tip, str)
            assert len(tip) > 5
