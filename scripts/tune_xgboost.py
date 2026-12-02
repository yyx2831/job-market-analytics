#!/usr/bin/env python3
"""XGBoost 超参数调优脚本。

用 GridSearchCV 在薪资预测任务上调优 XGBoost，输出最佳参数和指标。

用法:
  source .venv/bin/activate
  python3 scripts/tune_xgboost.py
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import RandomizedSearchCV, train_test_split
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.analytics.salary_predictor import SalaryPredictor


def main() -> None:
    conn = sqlite3.connect("data/processed/jobs.db")
    df = pd.read_sql("SELECT * FROM jobs WHERE is_active=1 AND salary_predicted=0", conn)
    conn.close()

    print(f"真实薪资样本: {len(df)} 条")

    pred = SalaryPredictor(top_k_features=50)
    X, y = pred.feat_engineering(df)
    print(f"特征维度: {X.shape[1]}")

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s = scaler.transform(X_test)

    param_grid = {
        "n_estimators": [200, 300, 500, 700],
        "max_depth": [4, 6, 8, 10],
        "learning_rate": [0.03, 0.05, 0.1],
        "subsample": [0.7, 0.8, 0.9],
        "colsample_bytree": [0.7, 0.8, 0.9],
        "min_child_weight": [1, 3, 5],
        "gamma": [0, 0.1, 0.2],
        "reg_alpha": [0, 0.1, 1],
        "reg_lambda": [1, 2, 5],
    }

    print("\nRandomizedSearchCV 搜索 (n_iter=30)...")
    xgb = XGBRegressor(
        objective="reg:squarederror",
        random_state=42, n_jobs=-1,
    )
    grid = RandomizedSearchCV(
        xgb, param_grid,
        n_iter=30, scoring="r2", cv=3,
        n_jobs=-1, verbose=1, random_state=42,
    )
    grid.fit(X_train_s, y_train)

    best = grid.best_estimator_
    y_pred = best.predict(X_test_s)
    r2 = r2_score(y_test, y_pred)
    mae = mean_absolute_error(y_test, y_pred)

    print(f"\n最佳参数: {grid.best_params_}")
    print(f"CV R²: {grid.best_score_:.4f}")
    print(f"测试 R²: {r2:.4f}")
    print(f"测试 MAE: ¥{mae:.0f}")

    # 第二阶段：围绕最佳参数小范围精调
    print("\n第二阶段：精调...")
    best_params = grid.best_params_.copy()
    fine_grid = {
        "n_estimators": sorted(list(set([max(100, best_params["n_estimators"] - 100), best_params["n_estimators"], best_params["n_estimators"] + 100]))),
        "learning_rate": sorted(list(set([round(best_params["learning_rate"] * 0.5, 4), best_params["learning_rate"], round(best_params["learning_rate"] * 1.5, 4)]))),
        "max_depth": sorted(list(set([max(2, best_params["max_depth"] - 1), best_params["max_depth"], best_params["max_depth"] + 1]))),
        "subsample": sorted(list(set([round(best_params["subsample"] - 0.05, 3), best_params["subsample"], round(min(1.0, best_params["subsample"] + 0.05), 3)]))),
        "colsample_bytree": sorted(list(set([round(best_params["colsample_bytree"] - 0.05, 3), best_params["colsample_bytree"], round(min(1.0, best_params["colsample_bytree"] + 0.05), 3)]))),
        "min_child_weight": [best_params["min_child_weight"]],
        "gamma": [best_params["gamma"]],
        "reg_alpha": [best_params["reg_alpha"]],
        "reg_lambda": [best_params["reg_lambda"]],
    }
    fine_grid = {k: v for k, v in fine_grid.items() if v}

    fine_grid_search = RandomizedSearchCV(
        XGBRegressor(objective="reg:squarederror", random_state=42, n_jobs=-1),
        fine_grid, n_iter=20, scoring="r2", cv=3,
        n_jobs=-1, verbose=1, random_state=43,
    )
    fine_grid_search.fit(X_train_s, y_train)

    best_fine = fine_grid_search.best_estimator_
    y_pred_fine = best_fine.predict(X_test_s)
    r2_fine = r2_score(y_test, y_pred_fine)
    mae_fine = mean_absolute_error(y_test, y_pred_fine)

    print(f"\n最终最佳参数: {fine_grid_search.best_params_}")
    print(f"最终 CV R²: {fine_grid_search.best_score_:.4f}")
    print(f"最终测试 R²: {r2_fine:.4f}")
    print(f"最终测试 MAE: ¥{mae_fine:.0f}")

    # 保存最佳模型
    import pickle
    Path("models").mkdir(exist_ok=True)
    with open("models/salary_model_xgb_tuned.pkl", "wb") as f:
        pickle.dump({
            "model": best_fine,
            "scaler": scaler,
            "feature_names": pred.selected_feature_names,
            "feature_selector": pred.feature_selector,
            "metrics": {"r2": r2_fine, "mae": mae_fine, "params": fine_grid_search.best_params_},
        }, f)
    print("\n✅ 已保存 models/salary_model_xgb_tuned.pkl")


if __name__ == "__main__":
    main()
