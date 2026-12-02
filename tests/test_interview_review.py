"""面试复盘测试。"""
import sys
import tempfile
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.analytics.application_tracker import (
    init_interview_review_table, add_review, get_reviews,
    get_review_stats, delete_review,
)


def _temp_db():
    """使用真实数据库（有 jobs 表）。"""
    return str(ROOT / "data" / "processed" / "jobs.db")


def _cleanup(db, job_ids):
    """清理测试数据。"""
    from src.analytics.application_tracker import delete_review, get_reviews
    for jid in job_ids:
        df = get_reviews(db, jid)
        for _, r in df.iterrows():
            delete_review(db, int(r["id"]))


class TestInterviewReview:
    def test_add_and_query(self):
        db = _temp_db()
        try:
            add_review(db, 6738, "2026-08-05", round=1, interview_type="技术",
                       difficulty="中等", self_rating=4)
            df = get_reviews(db, 6738)
            assert len(df) >= 1
            row = df[df["review_date"] == "2026-08-05"].iloc[0]
            assert row["self_rating"] == 4
        finally:
            _cleanup(db, [6738])

    def test_multiple_rounds(self):
        db = _temp_db()
        try:
            add_review(db, 6738, "2026-08-05", round=1, interview_type="技术")
            add_review(db, 6738, "2026-08-07", round=2, interview_type="综合")
            add_review(db, 6738, "2026-08-10", round=3, interview_type="HR")
            df = get_reviews(db, 6738)
            assert len(df) >= 3
        finally:
            _cleanup(db, [6738])

    def test_stats(self):
        db = _temp_db()
        try:
            add_review(db, 6738, "2026-08-05", interview_type="技术", difficulty="中等", self_rating=4)
            add_review(db, 6738, "2026-08-06", interview_type="行为", difficulty="简单", self_rating=5)
            add_review(db, 6738, "2026-08-07", interview_type="技术", difficulty="困难", self_rating=2)
            stats = get_review_stats(db)
            assert stats["total"] >= 3
            assert stats["by_type"]["技术"] >= 2
            assert stats["by_type"]["行为"] >= 1
        finally:
            _cleanup(db, [6738])

    def test_delete(self):
        db = _temp_db()
        try:
            add_review(db, 6738, "2026-08-05")
            df = get_reviews(db, 6738)
            rid = int(df.iloc[0]["id"])
            delete_review(db, rid)
            df = get_reviews(db, 6738)
            assert df.empty or len(df) == 0
        finally:
            _cleanup(db, [6738])

    def test_empty_stats(self):
        db = _temp_db()
        stats = get_review_stats(db)
        assert stats["total"] >= 0
        assert "avg_rating" in stats

    def test_all_fields(self):
        db = _temp_db()
        try:
            add_review(db, 6738, "2026-08-05",
                       round=2, interview_type="综合", difficulty="困难",
                       questions="Vue3原理、性能优化",
                       self_rating=3, went_well="Vue基础",
                       needs_improvement="性能优化不熟",
                       lessons_learned="需要深入理解虚拟DOM",
                       next_action="看Vue3源码")
            df = get_reviews(db, 6738)
            row = df[df["review_date"] == "2026-08-05"].iloc[0]
            assert row["round"] == 2
            assert row["interview_type"] == "综合"
            assert row["difficulty"] == "困难"
            assert "Vue3" in row["questions"]
            assert row["went_well"] == "Vue基础"
            assert row["next_action"] == "看Vue3源码"
        finally:
            _cleanup(db, [6738])
