"""Schema 验证测试。"""

import sqlite3
import pandas as pd
import pytest
from src.schema import validate_jobs_df, EXPERIENCE_VALUES, EDUCATION_VALUES, INDUSTRY_VALUES


@pytest.fixture
def sample_valid_df():
    """构造一个有效的 DataFrame。"""
    return pd.DataFrame([
        {
            "id": 1, "source": "51job", "title": "Python开发", "company_name": "测试公司",
            "city": "成都", "salary_avg": 15000.0, "salary_min": 12000.0, "salary_max": 18000.0,
            "experience": "3-5年", "education": "本科", "industry": "互联网",
            "company_size": "150-500人", "financing_stage": "A轮", "is_active": 1,
        },
        {
            "id": 2, "source": "alibaba", "title": "Java工程师", "company_name": "阿里",
            "city": "杭州", "salary_avg": 25000.0, "salary_min": 20000.0, "salary_max": 30000.0,
            "experience": "5-10年", "education": "硕士", "industry": "互联网",
            "company_size": "10000人以上", "financing_stage": "已上市", "is_active": 1,
        },
    ])


class TestSchema:
    def test_valid_df(self, sample_valid_df):
        """有效数据应通过验证。"""
        assert validate_jobs_df(sample_valid_df) is True

    def test_null_salary_ok(self, sample_valid_df):
        """salary_avg 为 None 应通过。"""
        df = sample_valid_df.copy()
        df.loc[0, "salary_avg"] = None
        assert validate_jobs_df(df) is True

    def test_salary_out_of_range(self, sample_valid_df):
        """薪资超出范围应失败。"""
        df = sample_valid_df.copy()
        df.loc[0, "salary_avg"] = 50.0  # < 1000
        with pytest.raises(Exception):
            validate_jobs_df(df)

    def test_salary_too_high(self, sample_valid_df):
        """薪资过高应失败。"""
        df = sample_valid_df.copy()
        df.loc[0, "salary_avg"] = 999999.0
        with pytest.raises(Exception):
            validate_jobs_df(df)

    def test_invalid_experience(self, sample_valid_df):
        """无效 experience 枚举应失败。"""
        df = sample_valid_df.copy()
        df.loc[0, "experience"] = "2-4年"  # 已标准化为 "1-3年"
        with pytest.raises(Exception):
            validate_jobs_df(df)

    def test_invalid_education(self, sample_valid_df):
        """无效 education 枚举应失败。"""
        df = sample_valid_df.copy()
        df.loc[0, "education"] = "博士以上"  # 不在枚举中
        with pytest.raises(Exception):
            validate_jobs_df(df)

    def test_invalid_industry(self, sample_valid_df):
        """无效 industry 枚举应失败。"""
        df = sample_valid_df.copy()
        df.loc[0, "industry"] = "游戏"  # 已合并到 "互联网"
        with pytest.raises(Exception):
            validate_jobs_df(df)

    def test_invalid_is_active(self, sample_valid_df):
        """is_active 非 0/1 应失败。"""
        df = sample_valid_df.copy()
        df.loc[0, "is_active"] = 2
        with pytest.raises(Exception):
            validate_jobs_df(df)

    def test_empty_city(self, sample_valid_df):
        """city 为空应失败。"""
        df = sample_valid_df.copy()
        df.loc[0, "city"] = ""
        with pytest.raises(Exception):
            validate_jobs_df(df)

    def test_enum_completeness(self):
        """枚举列表完整性检查。"""
        assert "3-5年" in EXPERIENCE_VALUES
        assert "本科" in EDUCATION_VALUES
        assert "互联网" in INDUSTRY_VALUES
        assert len(EXPERIENCE_VALUES) == 13
        assert len(EDUCATION_VALUES) == 7
        assert len(INDUSTRY_VALUES) == 19
