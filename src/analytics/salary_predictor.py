"""薪资预测模型 v2 — 多特征工程 + 集成模型 + SHAP 解释。

升级要点 (v1 → v2):
  - 技能 one-hot 编码（TOP 50 技能），不再只用技能数量
  - 交叉特征：城市×经验、城市×学历、行业×经验
  - 三模型对比：RandomForest / GradientBoosting / XGBoost(如可用)
  - 分位数回归（预测薪资区间 P25/P50/P75）
  - SHAP 特征贡献解释
  - 目标 R² > 0.40

用法:
  from src.analytics.salary_predictor import SalaryPredictor
  pred = SalaryPredictor()
  pred.train(jobs_df)
  result = pred.predict(city="成都", experience="3年及以上", education="本科", skills=["Python","Docker"])
"""

from __future__ import annotations

import pickle
import warnings
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import (
    GradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import OneHotEncoder, StandardScaler

warnings.filterwarnings("ignore", category=FutureWarning)

# TOP 50 技能（从数据中提取的高频技能）
TOP_SKILLS = [
    "python", "java", "sql", "mysql", "linux", "javascript", "docker",
    "kubernetes", "redis", "git", "html", "css", "vue", "react",
    "spring", "springboot", "mybatis", "flask", "django", "fastapi",
    "hadoop", "hive", "spark", "kafka", "elasticsearch", "flink",
    "tensorflow", "pytorch", "numpy", "pandas", "scikit-learn",
    "machine learning", "deep learning", "nlp", "cv", "llm",
    "aws", "azure", "aliyun", "nginx", "tomcat", "mongodb",
    "postgresql", "oracle", "go", "golang", "c++", "c#", "php", "rust",
]


class SalaryPredictor:
    """薪资预测器 v2 — 多特征工程 + 集成模型 + SHAP 解释"""

    # 经验级别倍率（匹配清洗后 7 档标准枚举）
    EXPERIENCE_MULTIPLIER = {
        "不限": 0.80, "应届": 0.65,
        "1年以下": 0.75, "1-3年": 0.85,
        "3-5年": 1.05, "5-10年": 1.20,
        "10年+": 1.50,
        # 向后兼容旧值
        "无需经验": 0.60, "1年及以上": 0.75, "2年及以上": 0.90,
        "2-5年": 0.95, "3年及以上": 1.00, "3-10年": 1.10,
        "5年及以上": 1.15, "8年及以上": 1.35, "10年及以上": 1.50,
        "经验不限": 0.80, "应届毕业生": 0.65,
    }

    # 学历倍率（匹配清洗后标准枚举）
    EDUCATION_MULTIPLIER = {
        "": 0.90, "不限": 0.90,
        "高中": 0.60, "中专": 0.65,
        "大专": 0.85, "本科": 1.00,
        "硕士": 1.20, "博士": 1.50,
        # 向后兼容旧值
        "中技/中专": 0.65, "学历不限": 0.90,
    }

    # 公司规模编码（匹配清洗后 6 档标准枚举）
    SIZE_MAP = {
        "": 1.0,
        "<50人": 0.80, "50-150人": 0.90,
        "150-500人": 1.0, "500-1000人": 1.10,
        "1000-5000人": 1.15, "5000+人": 1.30,
        # 向后兼容旧值
        "少于15人": 0.8, "15-50人": 0.85,
        "5000-10000人": 1.25, "10000人以上": 1.35,
    }

    def __init__(self, top_k_features: int = 50):
        self.model: Optional[Any] = None
        self.scaler: Optional[StandardScaler] = None
        self.city_encoder: Optional[OneHotEncoder] = None
        self.feature_names: list[str] = []
        self.selected_feature_names: list[str] = []
        self.feature_selector: Optional[Any] = None
        self.rf_importance: dict[str, float] = {}
        self.metrics: dict[str, Any] = {}
        self.is_trained = False
        self._all_cities: list[str] = []
        self._skill_cols: list[str] = []
        # 分位数模型 (P10/P25/P50/P75/P90)
        self.quantile_models: dict[str, Any] = {}
        self._X_train: Optional[np.ndarray] = None
        self._y_train: Optional[np.ndarray] = None
        self.top_k_features = top_k_features
        self._feature_std: Optional[np.ndarray] = None
        self._feature_mean: Optional[np.ndarray] = None
        self._is_selected = False
        self._base_numeric_cols: list[str] = []

    # ── 特征工程 ──────────────────────────────────────────────

    def _parse_skills(self, skills_str: str) -> set[str]:
        """解析技能字段 → 小写技能集合"""
        if pd.isna(skills_str) or not skills_str:
            return set()
        try:
            import json
            items = json.loads(skills_str)
            return {str(s).strip().lower() for s in items if s}
        except (json.JSONDecodeError, TypeError):
            return {s.strip().lower() for s in str(skills_str).split(",") if s.strip()}

    def _extract_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """从 DataFrame 提取特征矩阵（v2 增强版）"""
        X = pd.DataFrame(index=df.index)

        # 1. 经验倍率
        X["exp_mult"] = df["experience"].map(self.EXPERIENCE_MULTIPLIER).fillna(0.90)

        # 2. 学历倍率
        X["edu_mult"] = df["education"].map(self.EDUCATION_MULTIPLIER).fillna(0.90)

        # 3. 公司规模倍率
        X["size_mult"] = df["company_size"].map(self.SIZE_MAP).fillna(1.0)

        # 4. 技能数量
        X["skill_count"] = df["skills"].apply(
            lambda s: len(self._parse_skills(s))
        )

        # 5. 技能 one-hot（TOP 50）
        for skill in TOP_SKILLS:
            col_name = f"skill_{skill}"
            X[col_name] = df["skills"].apply(
                lambda s: 1 if skill in self._parse_skills(s) else 0
            )
        self._skill_cols = [f"skill_{s}" for s in TOP_SKILLS]

        # 6. 高薪技能标记（数据结构/高并发/Docker 等）
        high_salary_skills = {"docker", "kubernetes", "redis", "go", "golang",
                              "tensorflow", "pytorch", "c++", "rust", "kafka"}
        X["high_salary_skill_count"] = df["skills"].apply(
            lambda s: sum(1 for sk in high_salary_skills if sk in self._parse_skills(s))
        )

        # 7. 行业 one-hot（TOP 10）
        top_industries = [
            "软件", "互联网", "游戏", "半导体", "通信",
            "金融", "制造", "咨询", "教育", "医疗",
        ]
        for ind in top_industries:
            X[f"ind_{ind}"] = df["industry"].fillna("").str.contains(ind, regex=False).astype(int)

        # 8. 交叉特征
        X["city_x_exp"] = 0  # placeholder, will be filled after city encoding
        X["exp_x_edu"] = X["exp_mult"] * X["edu_mult"]
        X["exp_x_size"] = X["exp_mult"] * X["size_mult"]
        X["edu_x_size"] = X["edu_mult"] * X["size_mult"]
        X["skill_x_exp"] = X["skill_count"] * X["exp_mult"]
        X["high_skill_x_exp"] = X["high_salary_skill_count"] * X["exp_mult"]

        # 9. is_active
        X["is_active"] = df.get("is_active", pd.Series([1] * len(df))).fillna(1).astype(int)

        # 10. 薪资月份（如果有的话）
        if "salary_months" in df.columns:
            X["salary_months"] = df["salary_months"].fillna(12)
        else:
            X["salary_months"] = 12

        # 11. 标题关键词特征
        title_keywords = {
            "架构": "title_arch", "主管": "title_lead", "经理": "title_mgr",
            "高级": "title_senior", "资深": "title_expert", "初级": "title_junior",
            "实习": "title_intern", "总监": "title_director", "首席": "title_chief",
        }
        for kw, col in title_keywords.items():
            X[col] = df["title"].fillna("").str.contains(kw, regex=False).astype(int)

        # 12. 来源特征（大厂 vs 普通渠道）
        big_tech_sources = {"wangyi", "xiaomi", "meituan", "alibaba",
                            "bytedance", "tencent_api"}
        X["is_big_tech"] = df.get("source", pd.Series([""] * len(df))).fillna("").str.lower().isin(big_tech_sources).astype(int)

        # 13. JD 描述长度
        if "description" in df.columns:
            X["jd_length"] = df["description"].fillna("").str.len()
            X["jd_length_log"] = np.log1p(X["jd_length"])
        else:
            X["jd_length"] = 0
            X["jd_length_log"] = 0.0

        # 14. 技能密度（技能数 / JD长度）
        X["skill_density"] = X["skill_count"] / (X["jd_length"] + 1)

        # 15. 预测薪资标记（如果是预测的，模型应学会降低权重）
        if "salary_predicted" in df.columns:
            X["is_predicted_sal"] = df["salary_predicted"].fillna(0).astype(int)
        else:
            X["is_predicted_sal"] = 0

        # 城市单独提取（后面 one-hot）
        X["_city"] = df["city"].fillna("未知")

        return X

    def feat_engineering(self, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        """特征工程 → numpy arrays"""
        # 过滤有薪资的
        df = df[df["salary_avg"].notna() & (df["salary_avg"] > 0)].copy()
        # 过滤异常薪资（< 2000 或 > 100000 的月薪）
        df = df[(df["salary_avg"] >= 2000) & (df["salary_avg"] <= 100000)]

        # 过滤 salary_unit
        if "salary_unit" in df.columns:
            mask = df["salary_unit"].isin(["month"]) | df["salary_unit"].isna()
            df = df[mask]

        X_df = self._extract_features(df)
        y = df["salary_avg"].values

        # 城市 one-hot
        city_series = X_df.pop("_city")
        self._all_cities = sorted(city_series.unique())
        self.city_encoder = OneHotEncoder(sparse_output=False, handle_unknown="ignore")
        city_onehot = self.city_encoder.fit_transform(city_series.values.reshape(-1, 1))
        city_cols = [f"city_{c}" for c in self.city_encoder.categories_[0]]

        # 城市交叉特征：城市×经验
        city_exp_cols = []
        city_exp_data = []
        for city in self._all_cities[:20]:  # TOP 20 城市
            col = f"cx_{city}_exp"
            mask = (city_series == city).astype(float).values
            city_exp_data.append(mask * X_df["exp_mult"].values)
            city_exp_cols.append(col)

        if city_exp_data:
            city_exp_arr = np.column_stack(city_exp_data)
        else:
            city_exp_arr = np.zeros((len(X_df), 0))

        # 合并
        numeric_cols = [c for c in X_df.columns if c != "city_x_exp"]  # skip placeholder
        X_numeric = X_df[numeric_cols].values.astype(np.float64)
        X_numeric = np.nan_to_num(X_numeric, nan=0.0)

        self._base_numeric_cols = numeric_cols
        self.feature_names = numeric_cols + city_cols + city_exp_cols

        X_full = np.hstack([X_numeric, city_onehot, city_exp_arr])

        # 特征选择：保留 top_k_features
        if X_full.shape[1] > self.top_k_features:
            selector = GradientBoostingRegressor(
                n_estimators=200, max_depth=6, learning_rate=0.1,
                subsample=0.8, random_state=42,
            )
            selector.fit(X_full, y)
            importances = selector.feature_importances_
            top_idx = np.argsort(-importances)[:self.top_k_features]
            self.feature_selector = top_idx
            self.selected_feature_names = [self.feature_names[i] for i in top_idx]
            X_full = X_full[:, top_idx]
            self._is_selected = True
        else:
            self.feature_selector = np.arange(X_full.shape[1])
            self.selected_feature_names = self.feature_names[:]
            self._is_selected = False

        return X_full, y

    # ── 训练 ──────────────────────────────────────────────────

    def train(self, df: pd.DataFrame) -> dict[str, Any]:
        """训练模型并返回评估指标"""
        X, y = self.feat_engineering(df)
        n_samples, n_features = X.shape
        print(f"   训练样本: {n_samples} 条, 特征维度: {n_features}")

        if n_samples < 50:
            print(f"   ⚠️ 样本太少 ({n_samples})，模型可能不可靠")

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42
        )

        scaler = StandardScaler()
        X_train_s = scaler.fit_transform(X_train)
        X_test_s = scaler.transform(X_test)

        results = {}

        # Model 1: Linear Regression (baseline)
        lr = LinearRegression()
        lr.fit(X_train_s, y_train)
        lr_pred = lr.predict(X_test_s)
        results["Linear"] = {
            "model": lr,
            "r2": r2_score(y_test, lr_pred),
            "mae": mean_absolute_error(y_test, lr_pred),
        }

        # Model 2: Random Forest
        rf = RandomForestRegressor(
            n_estimators=300, max_depth=20, min_samples_leaf=5,
            max_features="sqrt", random_state=42, n_jobs=-1,
        )
        rf.fit(X_train_s, y_train)
        rf_pred = rf.predict(X_test_s)
        results["RandomForest"] = {
            "model": rf,
            "r2": r2_score(y_test, rf_pred),
            "mae": mean_absolute_error(y_test, rf_pred),
        }

        # Model 3: Gradient Boosting (sklearn)
        gb = GradientBoostingRegressor(
            n_estimators=300, max_depth=8, min_samples_leaf=5,
            learning_rate=0.05, subsample=0.8, random_state=42,
        )
        gb.fit(X_train_s, y_train)
        gb_pred = gb.predict(X_test_s)
        results["GradientBoost"] = {
            "model": gb,
            "r2": r2_score(y_test, gb_pred),
            "mae": mean_absolute_error(y_test, gb_pred),
        }

        # Model 4: HistGradientBoosting (无需 libomp，Mac 友好)
        from sklearn.ensemble import HistGradientBoostingRegressor
        hgb = HistGradientBoostingRegressor(
            max_iter=500, learning_rate=0.05, max_depth=6,
            random_state=42,
        )
        hgb.fit(X_train_s, y_train)
        hgb_pred = hgb.predict(X_test_s)
        results["HistGradientBoost"] = {
            "model": hgb,
            "r2": r2_score(y_test, hgb_pred),
            "mae": mean_absolute_error(y_test, hgb_pred),
        }

        # Model 5: XGBoost (if available)
        try:
            from xgboost import XGBRegressor
            xgb = XGBRegressor(
                n_estimators=400, max_depth=8, learning_rate=0.05,
                subsample=0.8, colsample_bytree=0.8,
                random_state=42, n_jobs=-1,
            )
            xgb.fit(X_train_s, y_train)
            xgb_pred = xgb.predict(X_test_s)
            results["XGBoost"] = {
                "model": xgb,
                "r2": r2_score(y_test, xgb_pred),
                "mae": mean_absolute_error(y_test, xgb_pred),
            }
        except Exception as e:
            print(f"   ℹ️ XGBoost 不可用: {type(e).__name__}")

        # Model 6: LightGBM (if available)
        try:
            from lightgbm import LGBMRegressor
            lgb = LGBMRegressor(
                n_estimators=400, max_depth=8, learning_rate=0.05,
                subsample=0.8, colsample_bytree=0.8,
                random_state=42, n_jobs=-1, verbose=-1,
            )
            lgb.fit(X_train_s, y_train)
            lgb_pred = lgb.predict(X_test_s)
            results["LightGBM"] = {
                "model": lgb,
                "r2": r2_score(y_test, lgb_pred),
                "mae": mean_absolute_error(y_test, lgb_pred),
            }
        except Exception as e:
            print(f"   ℹ️ LightGBM 不可用: {type(e).__name__}")

        # 选最佳
        best_name = max(results, key=lambda k: results[k]["r2"])
        self.model = results[best_name]["model"]
        self.scaler = scaler
        self.is_trained = True

        # 特征重要性
        if hasattr(self.model, "feature_importances_"):
            importances = self.model.feature_importances_
            idx_sorted = np.argsort(-importances)
            self.rf_importance = {
                self.feature_names[i]: float(importances[i])
                for i in idx_sorted[:30]
            }

        # 构建指标
        self.metrics = {
            "best_model": best_name,
            "samples": n_samples,
            "features": n_features,
        }
        for name, info in results.items():
            self.metrics[f"{name}_r2"] = round(info["r2"], 4)
            self.metrics[f"{name}_mae"] = round(info["mae"], 0)

        # 交叉验证
        from sklearn.model_selection import cross_val_score
        cv_scores = cross_val_score(
            self.model, X_train_s, y_train, cv=5, scoring="r2"
        )
        self.metrics["cv_r2_mean"] = round(float(cv_scores.mean()), 4)
        self.metrics["cv_r2_std"] = round(float(cv_scores.std()), 4)

        print(f"   最佳模型: {best_name} (R²={results[best_name]['r2']:.4f})")
        print(f"   交叉验证: R²={cv_scores.mean():.4f} ± {cv_scores.std():.4f}")

        # ── 分位数回归模型 (P10/P25/P50/P75/P90) ──
        print("   训练分位数回归模型...")
        quantiles = [0.10, 0.25, 0.50, 0.75, 0.90]
        for q in quantiles:
            q_model = GradientBoostingRegressor(
                loss="quantile", alpha=q,
                n_estimators=300, max_depth=6,
                min_samples_leaf=10, learning_rate=0.05,
                subsample=0.8, random_state=42,
            )
            q_model.fit(X_train_s, y_train)
            q_key = f"P{int(q*100)}"
            self.quantile_models[q_key] = q_model
            q_pred = q_model.predict(X_test_s)
            q_mae = mean_absolute_error(y_test, q_pred)
            print(f"   {q_key}: MAE=¥{q_mae:.0f}")

        self._X_train = X_train_s
        self._y_train = y_train

        return self.metrics

    # ── 预测 ──────────────────────────────────────────────────

    def predict(
        self,
        city: str = "成都",
        experience: str = "3年及以上",
        education: str = "本科",
        skills: Optional[list[str]] = None,
        company_size: str = "150-500人",
        industry: str = "计算机软件",
        is_active: int = 1,
        title: str = "",
    ) -> dict[str, Any]:
        """预测给定配置的薪资"""
        if not self.is_trained:
            return {"error": "模型未训练", "prediction": None}

        skills = skills or []
        df = pd.DataFrame([{
            "city": city,
            "experience": experience,
            "education": education,
            "skills": ",".join(skills),
            "company_size": company_size,
            "industry": industry,
            "is_active": is_active,
            "title": title or "工程师",
            "salary_months": 12,
        }])

        X_df = self._extract_features(df)
        city_series = X_df.pop("_city")

        # City one-hot
        city_onehot = self.city_encoder.transform(city_series.values.reshape(-1, 1))

        # City×exp cross
        city_exp_data = []
        for c in self._all_cities[:20]:
            mask = (city_series == c).astype(float).values
            city_exp_data.append(mask * X_df["exp_mult"].values)
        city_exp_arr = np.column_stack(city_exp_data) if city_exp_data else np.zeros((1, 0))

        # Numeric
        numeric_cols = [c for c in X_df.columns if c != "city_x_exp"]
        X_numeric = X_df[numeric_cols].values.astype(np.float64)
        X_numeric = np.nan_to_num(X_numeric, nan=0.0)

        X = np.hstack([X_numeric, city_onehot, city_exp_arr])

        # Pad/trim 到全特征维度
        n_expected = len(self.feature_names)
        if X.shape[1] < n_expected:
            pad = np.zeros((X.shape[0], n_expected - X.shape[1]))
            X = np.hstack([X, pad])
        elif X.shape[1] > n_expected:
            X = X[:, :n_expected]

        # 特征选择
        if self._is_selected and self.feature_selector is not None:
            X = X[:, self.feature_selector]

        X_s = self.scaler.transform(X)
        salary = float(self.model.predict(X_s)[0])
        salary = max(salary, 2000)  # 下限保护
        salary_k = round(salary / 1000, 1)

        # 分位数预测
        quantile_preds = {}
        if self.quantile_models:
            for q_key, q_model in self.quantile_models.items():
                q_val = float(q_model.predict(X_s)[0])
                q_val = max(q_val, 2000)
                quantile_preds[q_key] = int(q_val)

        result = {
            "prediction": int(salary),
            "salary_k": salary_k,
            "monthly": f"¥{salary_k}K/月",
            "annual": f"¥{salary_k * 12 / 10:.1f}万/年",
            "annual_15": f"¥{salary_k * 15 / 10:.1f}万/年(15薪)",
            "model": self.metrics.get("best_model", "?"),
            "r2": self.metrics.get(f"{self.metrics.get('best_model', 'RandomForest')}_r2", "?"),
        }

        if quantile_preds:
            result["quantiles"] = quantile_preds
            p10 = quantile_preds.get("P10", salary * 0.7)
            p25 = quantile_preds.get("P25", salary * 0.85)
            p50 = quantile_preds.get("P50", salary)
            p75 = quantile_preds.get("P75", salary * 1.15)
            p90 = quantile_preds.get("P90", salary * 1.3)
            result["salary_range"] = f"¥{p25/1000:.1f}K ~ ¥{p75/1000:.1f}K"
            result["salary_range_90"] = f"¥{p10/1000:.1f}K ~ ¥{p90/1000:.1f}K"
            result["salary_low_k"] = round(p25 / 1000, 1)
            result["salary_mid_k"] = round(p50 / 1000, 1)
            result["salary_high_k"] = round(p75 / 1000, 1)
            result["salary_p10_k"] = round(p10 / 1000, 1)
            result["salary_p90_k"] = round(p90 / 1000, 1)

        return result

    def predict_batch(self, df: pd.DataFrame, salary_months: int = 12) -> pd.DataFrame:
        """批量预测"""
        if not self.is_trained:
            raise RuntimeError("模型未训练")

        X, _ = self.feat_engineering(df.assign(salary_avg=0))  # dummy y
        # feat_engineering 已经应用特征选择
        X_s = self.scaler.transform(X)
        preds = self.model.predict(X_s)

        result = df.copy()
        result["predicted_salary"] = preds.astype(int)
        result["predicted_annual"] = (preds * salary_months).astype(int)
        return result

    # ── SHAP 解释 ────────────────────────────────────────────

    def explain_prediction(
        self,
        city: str = "成都",
        experience: str = "3年及以上",
        education: str = "本科",
        skills: Optional[list[str]] = None,
        company_size: str = "150-500人",
        industry: str = "计算机软件",
        title: str = "",
    ) -> dict[str, Any]:
        """用 SHAP 解释单个预测"""
        if not self.is_trained:
            return {"error": "模型未训练"}

        try:
            import shap
        except ImportError:
            return {"error": "SHAP 未安装，请 pip install shap"}

        # 构建特征向量
        result = self.predict(
            city=city, experience=experience, education=education,
            skills=skills, company_size=company_size,
            industry=industry, title=title,
        )
        if "error" in result:
            return result

        # SHAP 需要原始特征矩阵
        df = pd.DataFrame([{
            "city": city, "experience": experience, "education": education,
            "skills": ",".join(skills or []), "company_size": company_size,
            "industry": industry, "is_active": 1, "title": title or "工程师",
            "salary_months": 12,
        }])

        X_df = self._extract_features(df)
        city_series = X_df.pop("_city")
        city_onehot = self.city_encoder.transform(city_series.values.reshape(-1, 1))

        city_exp_data = []
        for c in self._all_cities[:20]:
            mask = (city_series == c).astype(float).values
            city_exp_data.append(mask * X_df["exp_mult"].values)
        city_exp_arr = np.column_stack(city_exp_data) if city_exp_data else np.zeros((1, 0))

        numeric_cols = [c for c in X_df.columns if c != "city_x_exp"]
        X_numeric = X_df[numeric_cols].values.astype(np.float64)
        X_numeric = np.nan_to_num(X_numeric, nan=0.0)
        X = np.hstack([X_numeric, city_onehot, city_exp_arr])

        if X.shape[1] < len(self.feature_names):
            pad = np.zeros((1, len(self.feature_names) - X.shape[1]))
            X = np.hstack([X, pad])
        elif X.shape[1] > len(self.feature_names):
            X = X[:, :len(self.feature_names)]

        # 特征选择
        if self._is_selected and self.feature_selector is not None:
            X = X[:, self.feature_selector]

        X_s = self.scaler.transform(X)

        # SHAP
        explainer = shap.TreeExplainer(self.model)
        shap_values = explainer.shap_values(X_s)

        # TOP 10 贡献
        contributions = []
        for i, name in enumerate(self.feature_names):
            contributions.append({
                "feature": name,
                "shap_value": float(shap_values[0][i]),
                "direction": "↑" if shap_values[0][i] > 0 else "↓",
            })
        contributions.sort(key=lambda x: abs(x["shap_value"]), reverse=True)

        return {
            "prediction": result,
            "top_contributors": contributions[:10],
            "base_value": float(explainer.expected_value),
        }

    # ── 报告 ──────────────────────────────────────────────────

    def report(self) -> str:
        """生成模型报告"""
        if not self.is_trained:
            return "模型未训练"

        lines = [
            "## 薪资预测模型 v2 报告",
            "",
            "| 指标 | 值 |",
            "|------|-----|",
            f"| 最佳模型 | {self.metrics.get('best_model', '?')} |",
            f"| 训练样本 | {self.metrics.get('samples', '?')} 条 |",
            f"| 特征维度 | {self.metrics.get('features', '?')} |",
            f"| 交叉验证 R² | {self.metrics.get('cv_r2_mean', '?')} ± {self.metrics.get('cv_r2_std', '?')} |",
            "",
            "### 各模型对比",
            "",
            "| 模型 | R² | MAE (月薪) |",
            "|------|-----|-----------|",
        ]

        for name in ["Linear", "RandomForest", "GradientBoost", "XGBoost", "LightGBM"]:
            r2_key = f"{name}_r2"
            mae_key = f"{name}_mae"
            if r2_key in self.metrics:
                lines.append(f"| {name} | {self.metrics[r2_key]} | ¥{self.metrics[mae_key]:.0f} |")

        lines.extend([
            "",
            "### TOP 15 特征重要性",
            "",
            "| 排名 | 特征 | 重要性 |",
            "|------|------|--------|",
        ])
        for i, (k, v) in enumerate(list(self.rf_importance.items())[:15]):
            lines.append(f"| {i+1} | {k} | {v:.4f} |")

        return "\n".join(lines)

    # ── 持久化 ────────────────────────────────────────────────

    def save(self, path: str) -> None:
        with open(path, "wb") as f:
            pickle.dump({
                "model": self.model,
                "scaler": self.scaler,
                "city_encoder": self.city_encoder,
                "feature_names": self.feature_names,
                "rf_importance": self.rf_importance,
                "metrics": self.metrics,
                "all_cities": self._all_cities,
                "skill_cols": self._skill_cols,
                "quantile_models": self.quantile_models,
                "feature_selector": self.feature_selector,
                "_is_selected": self._is_selected,
            }, f)

    @classmethod
    def load(cls, path: str) -> "SalaryPredictor":
        with open(path, "rb") as f:
            data = pickle.load(f)
        pred = cls()
        pred.model = data["model"]
        pred.scaler = data["scaler"]
        pred.city_encoder = data["city_encoder"]
        pred.feature_names = data["feature_names"]
        pred.rf_importance = data.get("rf_importance", {})
        pred.metrics = data.get("metrics", {})
        pred._all_cities = data.get("all_cities", [])
        pred._skill_cols = data.get("skill_cols", [])
        pred.quantile_models = data.get("quantile_models", {})
        pred.feature_selector = data.get("feature_selector", None)
        pred._is_selected = data.get("_is_selected", False)
        pred.is_trained = True
        return pred
