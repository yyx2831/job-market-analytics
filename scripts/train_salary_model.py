#!/usr/bin/env python3
"""训练薪资预测模型 v2 并持久化到磁盘。

用法:
  python scripts/train_salary_model.py

输出:
  data/processed/salary_model_v2.pkl
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd
from src.database import connect
from src.analytics.salary_predictor import SalaryPredictor

DB_PATH = ROOT / "data" / "processed" / "jobs.db"
MODEL_PATH = ROOT / "data" / "processed" / "salary_model_v2.pkl"


def main():
    print("📊 薪资预测模型 v2 训练脚本")
    print("=" * 50)

    # 1. 加载数据
    print(f"\n1️⃣  加载数据: {DB_PATH}")
    conn = connect(DB_PATH)
    cols = [
        "id", "source", "title", "company_name", "city", "district",
        "salary_text", "salary_min", "salary_max", "salary_avg",
        "salary_months", "salary_unit", "experience", "education",
        "industry", "company_size", "financing_stage",
        "skills", "description", "publish_time", "crawl_time", "is_active",
        "salary_predicted",
    ]
    df = pd.read_sql(f"SELECT {','.join(cols)} FROM jobs", conn)
    conn.close()

    print(f"   总岗位: {len(df)} 条")
    has_salary = df["salary_avg"].notna() & (df["salary_avg"] > 0)
    print(f"   有薪资: {has_salary.sum()} 条 ({has_salary.mean()*100:.1f}%)")

    # 2. 训练
    print(f"\n2️⃣  开始训练...")
    pred = SalaryPredictor()
    metrics = pred.train(df)

    print(f"\n   📈 模型评估:")
    print(f"   最佳模型: {metrics.get('best_model', 'N/A')}")
    for key in ["RandomForest_r2", "GradientBoost_r2", "LightGBM_r2"]:
        if key in metrics:
            model_name = key.replace("_r2", "")
            r2 = metrics[key]
            mae_key = key.replace("_r2", "_mae")
            mae = metrics.get(mae_key, 0)
            print(f"   {model_name}: R²={r2:.4f}, MAE=¥{mae:,.0f}")

    cv_r2 = metrics.get("cv_r2_mean", 0)
    cv_std = metrics.get("cv_r2_std", 0)
    print(f"   交叉验证: R²={cv_r2:.4f} ± {cv_std:.4f}")

    # 3. 测试预测
    print(f"\n3️⃣  测试预测:")
    test_cases = [
        {"city": "成都", "experience": "3-5年", "education": "本科", "skills": ["Python", "Docker"]},
        {"city": "北京", "experience": "5-10年", "education": "硕士", "skills": ["Python", "Kubernetes"]},
        {"city": "上海", "experience": "1-3年", "education": "本科", "skills": ["Java", "Spring"]},
    ]
    for tc in test_cases:
        result = pred.predict(**tc)
        salary = result.get("prediction", 0)
        quantiles = result.get("quantiles", {})
        p25 = quantiles.get("P25", 0)
        p75 = quantiles.get("P75", 0)
        print(f"   {tc['city']} {tc['experience']} {tc['education']} {tc['skills']}")
        print(f"   → 预测: ¥{salary:,.0f}/月 (P25: ¥{p25:,.0f} ~ P75: ¥{p75:,.0f})")

    # 4. 持久化
    print(f"\n4️⃣  保存模型: {MODEL_PATH}")
    pred.save(str(MODEL_PATH))
    file_size = MODEL_PATH.stat().st_size / 1024
    print(f"   文件大小: {file_size:.1f} KB")

    # 5. 验证加载
    print(f"\n5️⃣  验证加载...")
    loaded = SalaryPredictor.load(str(MODEL_PATH))
    result = loaded.predict(city="成都", experience="3-5年", education="本科", skills=["Python"])
    print(f"   加载后预测: ¥{result.get('prediction', 0):,.0f}/月 ✅")

    print(f"\n✅ 模型训练完成！")
    print(f"   模型路径: {MODEL_PATH}")
    print(f"   API 自动加载: /api/predict 端点启动时检测此文件")


if __name__ == "__main__":
    main()
