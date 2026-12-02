"""岗位推送引擎测试。"""

import json
import sqlite3
import tempfile
from pathlib import Path

import pytest

from src.analytics.job_pusher import JobPusher, Subscription, PRESET_SUBSCRIPTIONS, run_push_scan


@pytest.fixture
def sample_db():
    """创建临时测试数据库。"""
    tmp = Path(tempfile.mkdtemp()) / "test_jobs.db"
    conn = sqlite3.connect(str(tmp))
    conn.executescript("""
        CREATE TABLE jobs (
            id INTEGER PRIMARY KEY,
            source TEXT, title TEXT, company_name TEXT,
            city TEXT, district TEXT,
            salary_text TEXT, salary_avg REAL, salary_min REAL, salary_max REAL,
            salary_months INTEGER, experience TEXT, education TEXT,
            industry TEXT, company_size TEXT, skills TEXT,
            source_url TEXT, publish_time TEXT, crawl_time TEXT, is_active INTEGER DEFAULT 1
        );
    """)

    from datetime import datetime, timedelta
    now = (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
    today = datetime.now().strftime("%Y-%m-%d")
    jobs = [
        (1, "job51", "Python后端工程师", "腾讯", "成都", "高新区",
         "15-25K/月", 20000, 15000, 25000, 13, "3-5年", "本科",
         "互联网", "10000人以上", '["Python","Docker","MySQL"]',
         "https://example.com/1", today, now),
        (2, "job51", "数据分析经理", "海思科", "成都", "温江区",
         "36-54万/年", 37500, 30000, 45000, 12, "5-10年", "本科",
         "医药", "50-150人", '[]',
         "https://example.com/2", today, now),
        (3, "job51", "前端开发", "字节跳动", "北京", "朝阳区",
         "20-35K/月", 27500, 20000, 35000, 15, "3-5年", "本科",
         "互联网", "10000人以上", '["Vue","React","JavaScript"]',
         "https://example.com/3", today, now),
        (4, "job51", "Python初级", "创业公司", "成都", "锦江区",
         "8-12K/月", 10000, 8000, 12000, 13, "1年及以上", "大专",
         "互联网", "15-50人", '["Python"]',
         "https://example.com/4", today, now),
    ]
    conn.executemany(
        "INSERT INTO jobs (id, source, title, company_name, city, district, salary_text, salary_avg, salary_min, salary_max, salary_months, experience, education, industry, company_size, skills, source_url, publish_time, crawl_time) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        jobs,
    )
    conn.commit()
    conn.close()
    return tmp


class TestJobPusher:
    def test_scan_new_jobs(self, sample_db):
        """测试扫描新岗位。"""
        sub = Subscription(name="成都", cities=["成都"], top_n=10)
        pusher = JobPusher(sample_db)
        jobs = pusher.scan_new_jobs(sub, hours=48)

        assert len(jobs) == 3  # 成都 3 条
        assert all(j["city"] == "成都" for j in jobs)
        # 按薪资降序
        assert jobs[0]["salary_avg"] >= jobs[-1]["salary_avg"]

    def test_keyword_filter(self, sample_db):
        """测试关键词过滤。"""
        sub = Subscription(
            name="Python", cities=["成都"],
            keywords=["Python"], top_n=10,
        )
        pusher = JobPusher(sample_db)
        jobs = pusher.scan_new_jobs(sub, hours=48)

        assert len(jobs) == 2  # Python后端 + Python初级
        assert all("python" in j["title"].lower() for j in jobs)

    def test_salary_filter(self, sample_db):
        """测试薪资过滤。"""
        sub = Subscription(
            name="高薪", cities=["成都"],
            min_salary=15000, top_n=10,
        )
        pusher = JobPusher(sample_db)
        jobs = pusher.scan_new_jobs(sub, hours=48)

        # salary_avg >= 15000 OR salary_avg IS NULL
        assert len(jobs) >= 2  # 20000 和 37500

    def test_dedup(self, sample_db):
        """测试去重：第二次扫描不应返回已推送的岗位。"""
        sub = Subscription(name="成都", cities=["成都"], top_n=10)
        pusher = JobPusher(sample_db)

        first = pusher.scan_new_jobs(sub, hours=48)
        assert len(first) == 3

        # 模拟推送
        for j in first:
            pusher._pushed.add(j["id"])
        pusher._save_state()

        # 重新加载
        pusher2 = JobPusher(sample_db)
        second = pusher2.scan_new_jobs(sub, hours=48)
        assert len(second) == 0  # 全部已推送

    def test_format_push(self, sample_db):
        """测试推送内容格式化。"""
        sub = Subscription(name="测试", cities=["成都"], top_n=5)
        pusher = JobPusher(sample_db)
        jobs = pusher.scan_new_jobs(sub, hours=48)

        content = JobPusher.format_push(sub, jobs)
        assert "测试" in content
        assert "Python后端工程师" in content
        assert "腾讯" in content

    def test_empty_result(self, sample_db):
        """测试无匹配结果。"""
        sub = Subscription(name="上海", cities=["上海"], top_n=5)
        pusher = JobPusher(sample_db)
        jobs = pusher.scan_new_jobs(sub, hours=48)

        content = JobPusher.format_push(sub, jobs)
        assert "暂无" in content

    def test_exclude_keywords(self, sample_db):
        """测试排除关键词。"""
        sub = Subscription(
            name="排除测试", cities=["成都"],
            exclude_keywords=["经理"], top_n=10,
        )
        pusher = JobPusher(sample_db)
        jobs = pusher.scan_new_jobs(sub, hours=48)

        # 排除"经理"后，应剩 2 条（Python后端 + Python初级）
        assert len(jobs) == 2
        assert all("经理" not in j["title"] for j in jobs)

    def test_scan_and_push(self, sample_db):
        """测试完整扫描+推送流程。"""
        subs = [Subscription(name="成都全量", cities=["成都"], top_n=5)]
        result = run_push_scan(sample_db, hours=48, custom_subs=subs)

        assert result["total_new"] == 3
        assert len(result["pushed_ids"]) == 3
        assert result["subscriptions"][0]["new_count"] == 3

    def test_preset_subscriptions(self):
        """测试预设订阅存在。"""
        assert len(PRESET_SUBSCRIPTIONS) == 3
        names = [s.name for s in PRESET_SUBSCRIPTIONS]
        assert "成都高薪岗位" in names
        assert "成都 Python/数据方向" in names
