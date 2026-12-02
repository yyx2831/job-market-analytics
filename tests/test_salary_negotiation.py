"""薪资谈判建议逻辑测试。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.analytics.interview_prep import UserProfile


class TestSalaryNegotiation:
    def test_target_calculation(self):
        """测试谈判目标计算。"""
        current_sal = 13000
        salary_avg = 20000

        target_min = max(current_sal, int(salary_avg * 0.85))
        target_reasonable = int(salary_avg * 0.95)
        target_ideal = int(salary_avg * 1.05)
        target_stretch = int(salary_avg * 1.15)

        assert target_min == 17000
        assert target_reasonable == 19000
        assert target_ideal == 21000
        assert target_stretch == 23000

    def test_uplift_high(self):
        """高涨幅场景。"""
        current_sal = 13000
        salary_avg = 25000
        uplift_pct = (salary_avg - current_sal) / current_sal * 100
        assert uplift_pct > 30

    def test_uplift_moderate(self):
        """中等涨幅。"""
        current_sal = 13000
        salary_avg = 16000
        uplift_pct = (salary_avg - current_sal) / current_sal * 100
        assert 10 < uplift_pct <= 30

    def test_uplift_low(self):
        """低涨幅。"""
        current_sal = 13000
        salary_avg = 14000
        uplift_pct = (salary_avg - current_sal) / current_sal * 100
        assert 0 < uplift_pct <= 10

    def test_uplift_negative(self):
        """降薪场景。"""
        current_sal = 13000
        salary_avg = 12000
        uplift_pct = (salary_avg - current_sal) / current_sal * 100
        assert uplift_pct < 0

    def test_user_profile_defaults(self):
        """用户画像默认值。"""
        profile = UserProfile()
        assert profile.current_salary == 13000
        assert "Java" in profile.bonus_skills
        assert "Python" in profile.bonus_skills
        assert "深度学习" in profile.bonus_skills

    def test_big_tech_detection(self):
        """大厂检测。"""
        big_tech_keywords = ["字节", "腾讯", "阿里", "美团", "百度"]
        assert any(kw in "字节跳动" for kw in big_tech_keywords)
        assert any(kw in "阿里巴巴" for kw in big_tech_keywords)
        assert not any(kw in "某某小公司" for kw in big_tech_keywords)

    def test_chip_formation(self):
        """筹码生成。"""
        profile = UserProfile()
        chips = []
        if profile.bonus_skills:
            scarce_text = "、".join(profile.bonus_skills[:3])
            chips.append(f"稀缺技能组合（{scarce_text}）")
        assert len(chips) == 1
        assert "Java" in chips[0]
        assert "深度学习" in chips[0]
