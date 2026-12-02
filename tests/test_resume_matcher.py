"""测试简历匹配器 — ResumeMatcher。"""

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture
def sample_jobs_df():
    """构造岗位测试数据。"""
    rows = [
        {"id": 1, "title": "Python后端", "company_name": "A公司", "city": "成都",
         "skills": json.dumps(["Python", "Docker", "Redis"]), "salary_avg": 15000,
         "experience": "3-5年", "education": "本科", "salary_text": "¥15-20K/月",
         "description": "", "industry": "互联网", "company_size": "500-1000人"},
        {"id": 2, "title": "数据分析师", "company_name": "B公司", "city": "成都",
         "skills": json.dumps(["Python", "SQL", "Pandas"]), "salary_avg": 12000,
         "experience": "1-3年", "education": "本科", "salary_text": "¥10-15K/月",
         "description": "", "industry": "互联网", "company_size": "50-150人"},
        {"id": 3, "title": "前端工程师", "company_name": "C公司", "city": "北京",
         "skills": json.dumps(["JavaScript", "Vue", "React"]), "salary_avg": 18000,
         "experience": "3-5年", "education": "本科", "salary_text": "¥15-22K/月",
         "description": "", "industry": "互联网", "company_size": "1000-5000人"},
        {"id": 4, "title": "全栈工程师", "company_name": "D公司", "city": "成都",
         "skills": json.dumps(["Python", "JavaScript", "Docker", "SQL"]), "salary_avg": 16000,
         "experience": "3-5年", "education": "本科", "salary_text": "¥13-20K/月",
         "description": "", "industry": "互联网", "company_size": "500-1000人"},
    ]
    return pd.DataFrame(rows)


class TestResumeMatcher:
    """ResumeMatcher 测试。"""

    def test_load_and_match(self, sample_jobs_df):
        """测试加载岗位 + 匹配。"""
        from src.analytics.resume_matcher import ResumeMatcher
        matcher = ResumeMatcher()
        matcher.load_jobs(sample_jobs_df)
        
        result = matcher.match_resume(
            "Python Docker Redis SQL", city="成都", top_k=5, use_semantic=False
        )
        
        assert isinstance(result, dict), "返回类型应为 dict"
        assert "recommendations" in result, "缺少 recommendations"
        assert "resume_skills" in result, "缺少 resume_skills"
        assert result["matched_count"] > 0, "匹配数应 > 0"

    def test_skill_gap_analysis(self, sample_jobs_df):
        """测试技能差距分析。"""
        from src.analytics.resume_matcher import ResumeMatcher
        matcher = ResumeMatcher()
        matcher.load_jobs(sample_jobs_df)
        
        result = matcher.analyze_skill_gap("Python SQL", target_city="成都")
        
        assert isinstance(result, dict), "返回类型应为 dict"
        # 应包含缺失技能信息
        print(f"\n  技能分析结果 keys: {list(result.keys())}")

    def test_city_filter(self, sample_jobs_df):
        """测试城市过滤。"""
        from src.analytics.resume_matcher import ResumeMatcher
        matcher = ResumeMatcher()
        matcher.load_jobs(sample_jobs_df)
        
        result = matcher.match_resume(
            "Python", city="成都", top_k=5, use_semantic=False
        )
        
        # 成都只有 3 条
        assert result["matched_count"] <= 3, f"成都匹配数异常: {result['matched_count']}"

    def test_empty_resume(self, sample_jobs_df):
        """测试空简历不崩溃。"""
        from src.analytics.resume_matcher import ResumeMatcher
        matcher = ResumeMatcher()
        matcher.load_jobs(sample_jobs_df)
        
        result = matcher.match_resume("", city="成都", top_k=5, use_semantic=False)
        assert isinstance(result, dict), "空简历返回类型异常"

    def test_no_city_match(self, sample_jobs_df):
        """测试无匹配城市。"""
        from src.analytics.resume_matcher import ResumeMatcher
        matcher = ResumeMatcher()
        matcher.load_jobs(sample_jobs_df)
        
        result = matcher.match_resume("Python", city="火星", top_k=5, use_semantic=False)
        assert isinstance(result, dict), "无匹配城市返回异常"
