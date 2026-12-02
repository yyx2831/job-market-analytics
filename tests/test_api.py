"""测试 FastAPI 接口。"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class TestAPI:
    """FastAPI 接口测试。"""

    def test_app_import(self):
        """测试 app 可导入。"""
        from src.api.main import app
        assert app is not None, "app 导入失败"

    def test_health_endpoint(self):
        """测试健康检查端点。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/health")
        assert response.status_code == 200, f"健康检查失败: {response.status_code}"

    def test_search_endpoint(self):
        """测试搜索端点。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/search", params={"keyword": "Python", "limit": 5})
        assert response.status_code == 200, f"搜索端点失败: {response.status_code}"

    def test_stats_endpoint(self):
        """测试统计端点。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/stats/chengdu")
        assert response.status_code == 200, f"统计端点失败: {response.status_code}"

    def test_heatmap_endpoint(self):
        """测试热力图端点。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/heatmap")
        assert response.status_code == 200, f"热力图端点失败: {response.status_code}"

    def test_predict_endpoint(self):
        """测试薪资预测端点。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.post("/api/predict", json={
            "city": "成都",
            "experience": "3-5年",
            "education": "本科",
            "skills": ["Python", "Docker"],
        })
        assert response.status_code == 200, f"预测端点失败: {response.status_code}"

    def test_overview_endpoint(self):
        """测试市场总览端点。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/overview")
        assert response.status_code == 200, f"总览端点失败: {response.status_code}"
        data = response.json()
        assert data["total_jobs"] > 0, "总岗位数应大于 0"
        assert data["total_cities"] > 0, "城市数应大于 0"
        assert len(data["top_sources"]) > 0, "来源列表不应为空"
        assert len(data["top_cities"]) > 0, "城市列表不应为空"

    def test_skills_endpoint(self):
        """测试技能排行端点。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/skills", params={"city": "成都", "limit": 10})
        assert response.status_code == 200, f"技能端点失败: {response.status_code}"
        data = response.json()
        assert data["city"] == "成都"
        assert len(data["skills"]) > 0, "技能列表不应为空"
        assert data["skills"][0]["count"] >= data["skills"][-1]["count"], "应按频次降序"

    # ── 新增端点测试 ──

    def test_jobs_endpoint(self):
        """测试岗位列表端点。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/jobs", params={"page": 1, "page_size": 5})
        assert response.status_code == 200, f"岗位列表失败: {response.status_code}"
        data = response.json()
        assert data["total"] > 0, "岗位总数应大于 0"
        assert len(data["jobs"]) <= 5, "返回岗位数应不超过 page_size"
        assert "total_pages" in data, "应包含总页数"

    def test_jobs_filter_city(self):
        """测试岗位列表城市筛选。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/jobs", params={"city": "成都", "page_size": 3})
        assert response.status_code == 200
        data = response.json()
        for job in data["jobs"]:
            assert job["city"] == "成都", f"城市筛选失败: {job['city']}"

    def test_jobs_filter_salary(self):
        """测试岗位列表薪资筛选。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/jobs", params={"min_salary": 20000, "max_salary": 50000, "page_size": 3})
        assert response.status_code == 200
        data = response.json()
        for job in data["jobs"]:
            if job.get("salary_avg"):
                assert 20000 <= job["salary_avg"] <= 50000, f"薪资筛选失败: {job['salary_avg']}"

    def test_jobs_keyword_search(self):
        """测试岗位列表关键词搜索。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/jobs", params={"keyword": "python", "page_size": 3})
        assert response.status_code == 200
        data = response.json()
        assert data["total"] > 0, "Python 关键词应匹配到岗位"

    def test_cities_endpoint(self):
        """测试城市列表端点。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/cities", params={"min_jobs": 10})
        assert response.status_code == 200
        data = response.json()
        assert data["total"] > 0, "城市列表不应为空"
        assert "cities" in data
        # 验证按岗位数降序
        cities = data["cities"]
        assert cities[0]["jobs"] >= cities[-1]["jobs"], "应按岗位数降序"

    def test_sources_endpoint(self):
        """测试来源分布端点。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/sources")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] > 0, "来源不应为空"
        assert "sources" in data

    def test_sources_with_city(self):
        """测试来源分布(按城市)。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/sources", params={"city": "成都"})
        assert response.status_code == 200
        data = response.json()
        assert data["total"] > 0

    def test_trends_endpoint(self):
        """测试趋势端点。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/trends", params={"metric": "active_jobs", "days": 90})
        assert response.status_code == 200
        data = response.json()
        assert "data_points" in data
        assert "data" in data

    def test_weekly_endpoint(self):
        """测试周报摘要端点。"""
        from fastapi.testclient import TestClient
        from src.api.main import app
        client = TestClient(app)
        response = client.get("/api/weekly", params={"city": "成都"})
        assert response.status_code == 200
        data = response.json()
        assert "current" in data, "应包含当前快照"
        assert "new_jobs" in data, "应包含新增岗位"
        assert "hot_skills" in data, "应包含热门技能"
        assert data["current"]["active_jobs"] > 0, "活跃岗位应大于 0"
