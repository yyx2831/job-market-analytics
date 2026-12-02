"""投递追踪 2.0 持久化测试。"""
import sys
import tempfile
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.analytics.application_tracker import (
    init_tracking_table, add_to_tracking, update_status,
    remove_from_tracking, get_tracking_list, get_tracking_stats,
    get_job_status, STATUS_FLOW, STATUS_ORDER,
)


def _temp_db():
    """创建临时 SQLite 数据库。"""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    init_tracking_table(path)
    return path


class TestTrackingV2:
    def test_add_and_query(self):
        db = _temp_db()
        try:
            add_to_tracking(db, 1001, "interested", "测试")
            status = get_job_status(db, 1001)
            assert status is not None
            assert status["status"] == "interested"
            assert status["notes"] == "测试"
        finally:
            os.unlink(db)

    def test_status_flow(self):
        db = _temp_db()
        try:
            add_to_tracking(db, 1002, "interested")
            assert get_job_status(db, 1002)["status"] == "interested"

            update_status(db, 1002, "applied")
            assert get_job_status(db, 1002)["status"] == "applied"
            assert get_job_status(db, 1002)["applied_date"] is not None

            update_status(db, 1002, "interviewing")
            assert get_job_status(db, 1002)["status"] == "interviewing"

            update_status(db, 1002, "offered", offer_salary=25000)
            status = get_job_status(db, 1002)
            assert status["status"] == "offered"
            assert status["offer_salary"] == 25000
            assert status["offer_date"] is not None
        finally:
            os.unlink(db)

    def test_stats_funnel(self):
        db = _temp_db()
        try:
            add_to_tracking(db, 1, "interested")
            add_to_tracking(db, 2, "interested")
            add_to_tracking(db, 3, "applied")
            add_to_tracking(db, 4, "interviewing")
            add_to_tracking(db, 5, "offered", )

            stats = get_tracking_stats(db)
            assert stats["total"] == 5
            assert stats["by_status"]["interested"] == 2
            assert stats["by_status"]["applied"] == 1
            assert stats["by_status"]["interviewing"] == 1
            assert stats["by_status"]["offered"] == 1
        finally:
            os.unlink(db)

    def test_remove(self):
        db = _temp_db()
        try:
            add_to_tracking(db, 1003, "interested")
            assert get_job_status(db, 1003) is not None
            remove_from_tracking(db, 1003)
            assert get_job_status(db, 1003) is None
        finally:
            os.unlink(db)

    def test_update_notes(self):
        db = _temp_db()
        try:
            add_to_tracking(db, 1004, "interested", "初始备注")
            update_status(db, 1004, "interested", notes="更新备注")
            assert get_job_status(db, 1004)["notes"] == "更新备注"
        finally:
            os.unlink(db)

    def test_duplicate_job_id(self):
        """同一 job_id 重复添加应更新而非报错。"""
        db = _temp_db()
        try:
            add_to_tracking(db, 1005, "interested", "第一次")
            add_to_tracking(db, 1005, "applied", "第二次")
            status = get_job_status(db, 1005)
            assert status["status"] == "applied"
        finally:
            os.unlink(db)

    def test_tracking_list_join(self):
        """追踪列表应关联岗位详情。"""
        db = str(ROOT / "data" / "processed" / "jobs.db")
        init_tracking_table(db)
        try:
            add_to_tracking(db, 6738, "interested", "测试-字节")
            df = get_tracking_list(db)
            assert not df.empty
            row = df[df["job_id"] == 6738].iloc[0]
            assert "title" in row
            assert row["title"]  # 应有关联的岗位标题
        finally:
            remove_from_tracking(db, 6738)

    def test_all_statuses_in_funnel(self):
        """漏斗应包含所有状态。"""
        db = _temp_db()
        try:
            stats = get_tracking_stats(db)
            assert len(stats["funnel"]) == len(STATUS_FLOW)
            labels = [f["label"] for f in stats["funnel"]]
            for _, label, _ in STATUS_FLOW:
                assert label in labels
        finally:
            os.unlink(db)
