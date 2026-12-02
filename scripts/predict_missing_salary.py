#!/usr/bin/env python3
"""批量预测补全缺失薪资 — 用已训练的 salary_model_v2.pkl 给零薪资岗位预测。

用法:
  python3 scripts/predict_missing_salary.py           # 预测并写入
  python3 scripts/predict_missing_salary.py --dry-run  # 只看不写
"""

import argparse
import json
import pickle
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

DB_PATH = ROOT / "data" / "processed" / "jobs.db"
MODEL_PATH = ROOT / "data" / "processed" / "salary_model_v2.pkl"

# 来源薪资校正系数（大厂薪资系统性偏高）
SOURCE_SALARY_BOOST = {
    "wangyi": 1.35, "xiaomi": 1.30, "meituan": 1.35,
    "alibaba": 1.45, "bytedance": 1.50, "tencent_api": 1.45,
}

# 经验倍率
EXP_MULT = {
    "无需经验": 0.60, "1年及以上": 0.75, "1-3年": 0.85,
    "2年及以上": 0.90, "2-5年": 0.95, "3年及以上": 1.00,
    "3-5年": 1.05, "3-10年": 1.10, "5年及以上": 1.15,
    "5-10年": 1.20, "8年及以上": 1.35, "10年及以上": 1.50,
    "经验不限": 0.80, "应届毕业生": 0.65,
}

EDU_MULT = {
    "高中": 0.60, "中技/中专": 0.65, "大专": 0.85,
    "本科": 1.00, "硕士": 1.20, "博士": 1.50, "学历不限": 0.90,
}

SIZE_MULT = {
    "少于15人": 0.8, "15-50人": 0.85, "50-150人": 0.90,
    "150-500人": 1.0, "500-1000人": 1.10, "1000-5000人": 1.15,
    "5000-10000人": 1.25, "10000人以上": 1.35,
}


def parse_skills(skills_str):
    """解析技能字段"""
    if not skills_str:
        return []
    try:
        items = json.loads(skills_str)
        return [str(s).strip().lower() for s in items if s]
    except (json.JSONDecodeError, TypeError):
        return [s.strip().lower() for s in str(skills_str).split(",") if s.strip()]


def extract_features_batch(df, model_data):
    """批量特征工程 — 直接用模型中的 feature_names 对齐"""
    feature_names = model_data.get("feature_names", [])
    city_encoder = model_data.get("city_encoder")
    all_cities = model_data.get("all_cities", [])

    n = len(df)
    # 基础特征
    X = pd.DataFrame(index=df.index)

    X["exp_mult"] = df["experience"].map(EXP_MULT).fillna(0.90)
    X["edu_mult"] = df["education"].map(EDU_MULT).fillna(0.90)
    X["size_mult"] = df["company_size"].map(SIZE_MULT).fillna(1.0)
    X["skill_count"] = df["skills"].apply(lambda s: len(parse_skills(s)))

    # 高薪技能
    high_salary_skills = {"docker", "kubernetes", "redis", "go", "golang",
                          "tensorflow", "pytorch", "c++", "rust", "kafka"}
    X["high_salary_skill_count"] = df["skills"].apply(
        lambda s: sum(1 for sk in high_salary_skills if sk in parse_skills(s))
    )

    # 交叉特征
    X["exp_x_edu"] = X["exp_mult"] * X["edu_mult"]
    X["exp_x_size"] = X["exp_mult"] * X["size_mult"]
    X["edu_x_size"] = X["edu_mult"] * X["size_mult"]
    X["skill_x_exp"] = X["skill_count"] * X["exp_mult"]
    X["high_skill_x_exp"] = X["high_salary_skill_count"] * X["exp_mult"]

    X["is_active"] = df.get("is_active", pd.Series([1] * n)).fillna(1).astype(int)
    X["salary_months"] = df.get("salary_months", pd.Series([13] * n)).fillna(13)

    # 标题关键词
    title_keywords = {
        "架构": "title_arch", "主管": "title_lead", "经理": "title_mgr",
        "高级": "title_senior", "资深": "title_expert", "初级": "title_junior",
        "实习": "title_intern", "总监": "title_director", "首席": "title_chief",
    }
    for kw, col in title_keywords.items():
        X[col] = df["title"].fillna("").str.contains(kw, regex=False).astype(int)

    # 城市 one-hot
    city_series = df["city"].fillna("未知")
    if city_encoder:
        try:
            city_onehot = city_encoder.transform(city_series.values.reshape(-1, 1))
            city_cols = [f"city_{c}" for c in city_encoder.categories_[0]]
            for i, col in enumerate(city_cols):
                X[col] = city_onehot[:, i]
        except Exception:
            for c in all_cities[:20]:
                X[f"city_{c}"] = (city_series == c).astype(int)

    # 技能 one-hot（TOP 50）
    from src.analytics.salary_predictor import TOP_SKILLS
    for skill in TOP_SKILLS:
        X[f"skill_{skill}"] = df["skills"].apply(
            lambda s: 1 if skill in parse_skills(s) else 0
        )

    # 行业 one-hot
    top_industries = ["计算机软件", "互联网", "通信", "电子技术", "金融",
                      "医疗", "汽车", "机械", "教育", "房地产"]
    for ind in top_industries:
        X[f"ind_{ind}"] = df["industry"].fillna("").str.contains(ind, regex=False).astype(int)

    # 对齐模型特征名
    for col in feature_names:
        if col not in X.columns:
            X[col] = 0.0
    X = X[feature_names]

    return X.values.astype(np.float64)


def main():
    parser = argparse.ArgumentParser(description="批量预测补全缺失薪资")
    parser.add_argument("--dry-run", action="store_true", help="只预览不写入")
    args = parser.parse_args()

    print("=" * 60)
    print("🔍 岗位薪资预测补全")
    print("=" * 60)

    # 1. 加载模型
    with open(MODEL_PATH, "rb") as f:
        model_data = pickle.load(f)
    model = model_data["model"]
    scaler = model_data.get("scaler")
    print(f"✅ 模型已加载: {model_data['metrics'].get('best_model', 'unknown')}")
    print(f"   训练 R²: {model_data['metrics'].get('cv_r2_mean', 'N/A')}")

    # 2. 加载零薪资岗位
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT id, source, title, company_name, city, district,
               salary_avg, salary_months, experience, education,
               industry, company_size, skills, description, is_active
        FROM jobs
        WHERE salary_avg IS NULL OR salary_avg = 0
    """).fetchall()
    df = pd.DataFrame([dict(r) for r in rows])
    print(f"📊 零薪资岗位: {len(df)} 条")

    if df.empty:
        return

    # 3. 批量特征工程
    print("🔧 批量特征工程...")
    X = extract_features_batch(df, model_data)
    X = np.nan_to_num(X, nan=0.0)

    # 4. 批量预测
    if scaler:
        X_scaled = scaler.transform(X)
    else:
        X_scaled = X

    print("🤖 批量预测中...")
    predictions_raw = model.predict(X_scaled)

    # 5. 来源校正 + 合理性约束
    predictions = []
    for i, (_, row) in enumerate(df.iterrows()):
        sal = int(predictions_raw[i])
        source = row.get("source", "")

        # 来源校正
        if source in SOURCE_SALARY_BOOST:
            sal = int(sal * SOURCE_SALARY_BOOST[source])

        # 合理性约束
        sal = max(3000, min(80000, sal))

        predictions.append({
            "id": row["id"],
            "source": source,
            "city": row.get("city", ""),
            "title": row.get("title", ""),
            "predicted_salary": sal,
        })

    # 6. 统计
    salaries = [p["predicted_salary"] for p in predictions]
    print(f"\n📊 预测结果统计:")
    print(f"   均值: ¥{np.mean(salaries):,.0f}")
    print(f"   中位数: ¥{np.median(salaries):,.0f}")
    print(f"   最小: ¥{min(salaries):,} | 最大: ¥{max(salaries):,}")

    by_source = defaultdict(list)
    for p in predictions:
        by_source[p["source"]].append(p["predicted_salary"])
    print(f"\n   按来源:")
    for src, sals in sorted(by_source.items(), key=lambda x: -len(x[1])):
        print(f"   {src:15s}: {len(sals):5d}条  均薪¥{np.mean(sals):,.0f}")

    by_city = defaultdict(list)
    for p in predictions:
        if p["city"]:
            by_city[p["city"]].append(p["predicted_salary"])
    print(f"\n   按城市 TOP5:")
    for city, sals in sorted(by_city.items(), key=lambda x: -len(x[1]))[:5]:
        print(f"   {city:10s}: {len(sals):5d}条  均薪¥{np.mean(sals):,.0f}")

    # 预览
    print(f"\n   预览（前 15 条）:")
    for p in predictions[:15]:
        print(f"   {p['source']:10s} {p['city']:6s} {p['title'][:30]:30s} → ¥{p['predicted_salary']:,}/月")

    # 7. 写入数据库
    if args.dry_run:
        print(f"\n🔍 [DRY RUN] 未写入数据库。去掉 --dry-run 执行写入。")
    else:
        print(f"\n✍️ 写入数据库...")
        updated = 0
        for p in predictions:
            sal = p["predicted_salary"]
            sal_text = f"{sal // 1000}-{(sal + 2000) // 1000}K/月(预测)"
            conn.execute("""
                UPDATE jobs
                SET salary_avg = ?, salary_min = ?, salary_max = ?,
                    salary_text = ?, salary_months = COALESCE(salary_months, 13),
                    salary_predicted = 1
                WHERE id = ?
            """, (sal, sal - 1000, sal + 2000, sal_text, p["id"]))
            updated += 1
        conn.commit()
        print(f"✅ 已更新 {updated} 条记录")

        # 验证
        total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        with_sal = conn.execute("SELECT COUNT(*) FROM jobs WHERE salary_avg > 0").fetchone()[0]
        predicted_count = conn.execute("SELECT COUNT(*) FROM jobs WHERE salary_predicted = 1").fetchone()[0]
        print(f"\n📋 补全后统计:")
        print(f"   总岗位: {total}")
        print(f"   有薪资: {with_sal} ({100*with_sal/total:.1f}%)")
        print(f"   其中预测: {predicted_count} 条")

    conn.close()


if __name__ == "__main__":
    main()
