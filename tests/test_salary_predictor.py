"""测试薪资预测器 — SalaryPredictor v2。"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.analytics.salary_predictor import SalaryPredictor, TOP_SKILLS


@pytest.fixture
def sample_jobs():
    """构造测试数据。"""
    rows = []
    cities = ["成都", "北京", "上海", "深圳", "杭州"]
    exps = ["1-3年", "3-5年", "5-10年", "不限"]
    edus = ["大专", "本科", "硕士"]
    sizes = ["50-150人", "500-1000人", "1000-5000人"]
    industries = ["互联网", "计算机软件", "金融"]

    rng = np.random.default_rng(42)
    for i in range(200):
        city = cities[i % len(cities)]
        exp = exps[i % len(exps)]
        edu = edus[i % len(edus)]
        size = sizes[i % len(sizes)]
        ind = industries[i % len(industries)]

        base = {"成都": 12000, "北京": 16000, "上海": 17000, "深圳": 16500, "杭州": 15500}
        exp_mult = {"1-3年": 0.8, "3-5年": 1.0, "5-10年": 1.3, "不限": 0.9}
        salary = int(base[city] * exp_mult[exp] * rng.uniform(0.8, 1.2))

        n_skills = rng.integers(3, 6)
        skills = rng.choice(TOP_SKILLS[:20], size=n_skills, replace=False).tolist()

        rows.append({
            "id": i, "source": "test", "title": f"工程师_{i}", "company_name": f"公司_{i}",
            "city": city, "district": "高新区",
            "salary_text": f"¥{salary}-{salary+2000}/月",
            "salary_min": salary, "salary_max": salary + 2000, "salary_avg": salary,
            "salary_months": 13, "salary_unit": "month",
            "experience": exp, "education": edu, "industry": ind,
            "company_size": size, "financing_stage": "A轮",
            "skills": json.dumps(skills), "publish_time": "2026-06-01",
            "crawl_time": "2026-06-01 12:00:00", "is_active": 1,
        })

    return pd.DataFrame(rows)


class TestSalaryPredictor:
    """SalaryPredictor v2 测试套件。"""

    def test_feature_extraction(self, sample_jobs):
        """测试特征提取。"""
        pred = SalaryPredictor()
        X, y = pred.feat_engineering(sample_jobs)

        assert X.shape[0] == len(sample_jobs), "样本数不匹配"
        assert len(y) == len(sample_jobs), "标签数不匹配"
        assert X.shape[1] > 10, f"特征维度太少: {X.shape[1]}"
        assert not np.any(np.isnan(X)), "特征矩阵含 NaN"

    def test_training(self, sample_jobs):
        """测试模型训练。"""
        pred = SalaryPredictor()
        metrics = pred.train(sample_jobs)

        assert pred.is_trained, "模型未标记为已训练"
        assert "best_model" in metrics, "缺少 best_model"
        assert "RandomForest_r2" in metrics, "缺少 RandomForest R²"
        assert "GradientBoost_r2" in metrics, "缺少 GradientBoost R²"

        rf_r2 = metrics["RandomForest_r2"]
        print(f"\n  RandomForest R²: {rf_r2:.3f}")
        print(f"  GradientBoost R²: {metrics['GradientBoost_r2']:.3f}")

    def test_prediction(self, sample_jobs):
        """测试单条预测。"""
        pred = SalaryPredictor()
        pred.train(sample_jobs)

        result = pred.predict(
            city="成都", experience="3-5年", education="本科",
            skills=["python", "docker"],
        )

        assert "prediction" in result, "缺少 prediction 字段"
        assert result["prediction"] > 0, "预测薪资应 > 0"
        assert result["prediction"] < 100000, "预测薪资异常高"
        print(f"\n  预测薪资: ¥{result['prediction']:,.0f}")
        print(f"  薪资区间: {result.get('salary_range', 'N/A')}")

    def test_quantile_prediction(self, sample_jobs):
        """测试分位数预测。"""
        pred = SalaryPredictor()
        pred.train(sample_jobs)

        result = pred.predict(
            city="成都", experience="3-5年", education="本科",
            skills=["python"],
        )

        assert "quantiles" in result, "缺少 quantiles"
        quants = result["quantiles"]
        # P25 < P50 < P75
        if "P25" in quants and "P75" in quants:
            assert quants["P25"] <= quants.get("P75", quants["P25"]), "P25 应 <= P75"

    def test_unknown_city(self, sample_jobs):
        """测试未知城市预测。"""
        pred = SalaryPredictor()
        pred.train(sample_jobs)

        result = pred.predict(
            city="火星", experience="3-5年", education="本科",
            skills=["python"],
        )
        assert result["prediction"] > 0, "未知城市预测失败"
