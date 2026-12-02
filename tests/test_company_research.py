"""公司背调模块测试。"""
import pytest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.analytics.job_discovery import (
    company_research,
    CompanyResearch,
    BIG_TECH_COMPANIES_LIST,
    OUTSOURCING_COMPANIES,
    STABLE_COMPANIES,
)


@pytest.fixture
def db_path():
    return str(ROOT / "data" / "processed" / "jobs.db")


class TestCompanyResearch:
    """公司背调核心功能。"""

    def test_big_tech(self, db_path):
        """大厂识别。"""
        r = company_research("字节跳动", db_path)
        assert r.is_big_tech is True
        assert r.is_outsourcing is False
        assert "🏢 大厂" in r.tags
        assert r.city_jobs > 0
        assert r.avg_salary > 0

    def test_outsourcing(self, db_path):
        """外包公司识别。"""
        r = company_research("深圳市法本信息技术股份有限公司", db_path)
        assert r.is_outsourcing is True
        assert "📋 外包/派遣" in r.tags
        assert any("外包" in risk for risk in r.risks)

    def test_stable_company(self, db_path):
        """国企/事业单位识别。"""
        r = company_research("航天云网科技发展有限责任公司", db_path)
        assert r.is_stable is True
        assert "🏛️ 国企/事业单位" in r.tags

    def test_nonexistent_company(self, db_path):
        """不存在的公司返回空数据。"""
        r = company_research("不存在的公司XYZ123", db_path)
        assert r.total_jobs == 0
        assert r.city_jobs == 0
        assert r.avg_salary == 0
        assert r.same_company_positions == []

    def test_salary_range(self, db_path):
        """薪资范围计算。"""
        r = company_research("字节跳动", db_path)
        assert r.salary_range.startswith("¥")
        assert "-" in r.salary_range

    def test_same_company_positions(self, db_path):
        """同公司在招岗位。"""
        r = company_research("字节跳动", db_path)
        assert len(r.same_company_positions) > 0
        pos = r.same_company_positions[0]
        assert "id" in pos
        assert "title" in pos
        assert "salary_text" in pos

    def test_highlights_generated(self, db_path):
        """亮点生成。"""
        r = company_research("字节跳动", db_path)
        assert len(r.highlights) > 0
        # 大厂应该有平台背书亮点
        assert any("大厂" in h for h in r.highlights)

    def test_risks_batch_hiring(self, db_path):
        """批量招聘风险检测。"""
        # 某知名公司所有岗位同一天发布
        r = company_research("某知名公司", db_path)
        assert any("批量" in risk for risk in r.risks)

    def test_tags_format(self, db_path):
        """标签格式。"""
        r = company_research("字节跳动", db_path)
        for tag in r.tags:
            assert isinstance(tag, str)
            assert len(tag) > 0

    def test_company_research_dataclass(self):
        """CompanyResearch dataclass 默认值。"""
        cr = CompanyResearch(company_name="test")
        assert cr.is_big_tech is False
        assert cr.total_jobs == 0
        assert cr.same_company_positions == []
        assert cr.tags == []
        assert cr.risks == []
        assert cr.highlights == []


class TestCompanyLists:
    """公司名单常量。"""

    def test_big_tech_list_not_empty(self):
        assert len(BIG_TECH_COMPANIES_LIST) > 5
        assert "字节" in BIG_TECH_COMPANIES_LIST

    def test_outsourcing_list_not_empty(self):
        assert len(OUTSOURCING_COMPANIES) > 3
        assert "法本" in OUTSOURCING_COMPANIES

    def test_stable_list_not_empty(self):
        assert len(STABLE_COMPANIES) > 3
        assert "航天" in STABLE_COMPANIES
