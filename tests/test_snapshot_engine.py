"""时序快照引擎测试。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from src.analytics.snapshot_engine import SnapshotEngine


@pytest.fixture
def engine():
    e = SnapshotEngine()
    yield e
    e.close()


class TestSnapshotEngine:
    """时序快照引擎测试。"""

    def test_create_snapshot(self, engine):
        """测试创建快照。"""
        result = engine.create_snapshot(trigger_type="test", notes="unit test")
        assert "snapshot_id" in result
        assert result["snapshot_id"] > 0
        assert result["active_jobs"] > 0
        assert result["avg_salary"] > 0
        assert result["chengdu_jobs"] > 0
        assert result["salary_coverage"] > 0

    def test_list_snapshots(self, engine):
        """测试快照列表。"""
        snaps = engine.list_snapshots(limit=10)
        assert len(snaps) > 0
        first = snaps[0]
        assert "id" in first
        assert "snapshot_time" in first
        assert "active_jobs" in first

    def test_get_snapshot(self, engine):
        """测试获取快照详情。"""
        snaps = engine.list_snapshots(limit=1)
        assert len(snaps) > 0

        detail = engine.get_snapshot(snaps[0]["id"])
        assert "id" in detail
        assert detail["id"] == snaps[0]["id"]
        assert "source_distribution" in detail
        assert isinstance(detail["source_distribution"], dict)
        assert "city_distribution" in detail
        assert isinstance(detail["city_distribution"], dict)
        assert "chengdu_top_skills" in detail
        assert isinstance(detail["chengdu_top_skills"], list)
        assert "salary_quantiles" in detail

    def test_get_snapshot_not_found(self, engine):
        """测试获取不存在的快照。"""
        result = engine.get_snapshot(99999)
        assert "error" in result

    def test_compare_snapshots(self, engine):
        """测试快照对比（和自己对比）。"""
        snaps = engine.list_snapshots(limit=1)
        assert len(snaps) > 0
        snap_id = snaps[0]["id"]

        result = engine.compare_snapshots(snap_id, snap_id)
        assert "metrics" in result
        assert "source_changes" in result
        # 自己和自己比，变化应该为 0
        assert result["metrics"]["active_jobs"]["diff"] == 0

    def test_get_trend(self, engine):
        """测试趋势查询。"""
        trend = engine.get_trend(metric="active_jobs", days=365)
        assert len(trend) > 0
        first = trend[0]
        assert "snapshot_time" in first
        assert "value" in first
        assert first["value"] > 0

    def test_get_trend_invalid_metric(self, engine):
        """测试无效指标。"""
        trend = engine.get_trend(metric="invalid_metric")
        assert len(trend) > 0
        assert "error" in trend[0]

    def test_get_skill_trend(self, engine):
        """测试技能趋势。"""
        trend = engine.get_skill_trend("Python", days=365)
        assert len(trend) > 0
        first = trend[0]
        assert "snapshot_time" in first
        assert "chengdu_count" in first
        assert "national_count" in first
        assert first["chengdu_count"] > 0

    def test_snapshot_has_quantiles(self, engine):
        """测试快照包含分位数。"""
        snaps = engine.list_snapshots(limit=1)
        detail = engine.get_snapshot(snaps[0]["id"])
        q = detail["salary_quantiles"]
        assert "P10" in q
        assert "P25" in q
        assert "P50" in q
        assert "P75" in q
        assert "P90" in q
        assert q["P10"] < q["P50"] < q["P90"]

    def test_snapshot_has_skills(self, engine):
        """测试快照包含技能数据。"""
        snaps = engine.list_snapshots(limit=1)
        detail = engine.get_snapshot(snaps[0]["id"])
        skills = detail["chengdu_top_skills"]
        assert len(skills) > 0
        first_skill = skills[0]
        assert "skill" in first_skill
        assert "count" in first_skill
        assert "avg_salary" in first_skill
        assert first_skill["count"] > 0

    def test_snapshot_has_source_dist(self, engine):
        """测试快照包含来源分布。"""
        snaps = engine.list_snapshots(limit=1)
        detail = engine.get_snapshot(snaps[0]["id"])
        src = detail["source_distribution"]
        assert "51job" in src or "wangyi" in src
        total = sum(src.values())
        assert total > 0

    def test_create_multiple_and_compare(self, engine):
        """测试创建多个快照并对比。"""
        s1 = engine.create_snapshot(trigger_type="test", notes="first")
        s2 = engine.create_snapshot(trigger_type="test", notes="second")

        result = engine.compare_snapshots(s1["snapshot_id"], s2["snapshot_id"])
        assert "metrics" in result
        assert "snap1" in result
        assert "snap2" in result
