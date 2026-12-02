"""岗位质量评分模块测试。"""

from datetime import datetime, timedelta

import pandas as pd
import pytest

from src.analytics.job_quality import (
    JobQualityScorer,
    add_freshness_label,
    add_salary_confidence,
    enrich_job_quality,
)


@pytest.fixture
def sample_df() -> pd.DataFrame:
    now = datetime.now()
    return pd.DataFrame([
        {
            "id": 1,
            "title": "Python 后端",
            "source": "liepin",
            "company_name": "测试科技",
            "company_size": "1000-5000人",
            "financing_stage": "C轮",
            "salary_avg": 25000.0,
            "salary_predicted": 0,
            "description": "岗位职责：负责后端开发。任职要求：熟悉 Python、Docker、Kubernetes。",
            "skills": '["Python", "Docker", "Kubernetes", "Go"]',
            "crawl_time": now - timedelta(days=3),
        },
        {
            "id": 2,
            "title": "大厂算法",
            "source": "wangyi",
            "company_name": "网易",
            "company_size": "10000人以上",
            "financing_stage": "已上市",
            "salary_avg": 30000.0,
            "salary_predicted": 1,
            "description": "负责推荐算法。",
            "skills": '["Python", "机器学习", "深度学习"]',
            "crawl_time": now - timedelta(days=45),
        },
        {
            "id": 3,
            "title": "未知岗位",
            "source": "job51_mobile",
            "company_name": "小公司",
            "company_size": None,
            "financing_stage": None,
            "salary_avg": 0.0,
            "salary_predicted": 0,
            "description": None,
            "skills": None,
            "crawl_time": None,
        },
    ])


def test_salary_confidence(sample_df):
    df = add_salary_confidence(sample_df)
    assert df.loc[0, "salary_confidence"] == "real"
    assert df.loc[0, "salary_confidence_label"] == "真实薪资"
    assert df.loc[1, "salary_confidence"] == "predicted"
    assert df.loc[2, "salary_confidence"] == "unknown"


def test_freshness_label(sample_df):
    df = add_freshness_label(sample_df)
    assert df.loc[0, "freshness_label"] == "hot"
    assert df.loc[1, "freshness_label"] == "warm"
    assert df.loc[2, "freshness_label"] == "unknown"


def test_job_quality_scorer(sample_df):
    scorer = JobQualityScorer()
    row = sample_df.iloc[0]
    scores = scorer.score(row)
    assert scores["total"] > 50
    assert scores["grade"] in ("A", "B", "C")


def test_enrich_job_quality(sample_df):
    df = enrich_job_quality(sample_df)
    assert "quality_score" in df.columns
    assert "salary_confidence" in df.columns
    assert "freshness_label" in df.columns
    assert df.loc[0, "quality_score"] > df.loc[2, "quality_score"]


def test_empty_df():
    df = pd.DataFrame()
    df = enrich_job_quality(df)
    assert "quality_score" in df.columns
    assert "salary_confidence" in df.columns
