"""岗位质量评分模块 — 综合评估岗位数据可信度与求职价值。"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd


class JobQualityScorer:
    """岗位质量评分器。

    综合 5 个维度（每项 0-20 分），输出 0-100 的质量分：
      - 薪资真实性: 是否有真实薪资 / 来源可信度
      - 描述完整度: description 长度 / 关键信息完整
      - 公司实力: 规模 / 融资阶段 / 大厂标签
      - 数据新鲜度: 发布时间 / 采集时间
      - 技能匹配度: JD 技能是否明确 / 是否热门
    """

    # 来源可信度权重（根据历史数据质量设定）
    SOURCE_TRUST = {
        "liepin": 0.95,      # 100% 真实薪资
        "51job": 0.90,       # 大部分真实薪资，描述较全
        "job51": 0.88,
        "job51_mobile": 0.60, # 大量无描述
        "wangyi": 0.70,      # 大厂，薪资预测
        "xiaomi": 0.70,
        "meituan": 0.70,
        "alibaba": 0.70,
        "bytedance": 0.70,
        "tencent_api": 0.70,
        "baidu": 0.75,
    }

    # 大厂标签
    BIG_TECH = {"网易", "小米", "美团", "阿里巴巴", "阿里", "字节跳动", "字节", "腾讯", "百度", "京东", "华为"}

    # 热门技能（根据成都市场数据）
    HOT_SKILLS = {
        "python", "java", "sql", "数据分析", "系统设计", "linux", "数据结构",
        "大模型", "机器学习", "docker", "go", "c++", "高并发", "前端",
        "javascript", "react", "vue",
    }

    def __init__(self):
        self.now = datetime.now()

    def _salary_realism_score(self, row: pd.Series) -> float:
        """薪资真实性 0-20。"""
        # 有真实薪资
        if pd.notna(row.get("salary_predicted")) and row["salary_predicted"] == 0:
            return 20.0
        # 预测薪资，按来源可信度打折
        source = str(row.get("source", "")).lower()
        trust = self.SOURCE_TRUST.get(source, 0.5)
        return 20.0 * trust

    def _description_score(self, row: pd.Series) -> float:
        """描述完整度 0-20。"""
        desc = row.get("description", "") or ""
        if isinstance(desc, float) and np.isnan(desc):
            desc = ""
        desc = str(desc)
        length = len(desc)
        # 关键信息检查
        has_key_info = any(k in desc.lower() for k in ["职责", "要求", "负责", "任职", "工作", "岗位", "技能"])

        if length >= 300 and has_key_info:
            return 20.0
        elif length >= 150 and has_key_info:
            return 15.0
        elif length >= 50:
            return 8.0
        elif length > 0:
            return 3.0
        return 0.0

    def _company_score(self, row: pd.Series) -> float:
        """公司实力 0-20。"""
        score = 0.0
        company = str(row.get("company_name", ""))
        size = str(row.get("company_size", ""))
        stage = str(row.get("financing_stage", ""))

        # 大厂
        if any(bt in company for bt in self.BIG_TECH):
            score += 10.0

        # 公司规模
        size_score = {
            "10000人以上": 6.0, "5000-10000人": 5.5, "1000-5000人": 5.0,
            "500-1000人": 4.0, "150-500人": 3.0, "50-150人": 2.0,
            "15-50人": 1.0, "少于15人": 0.5,
        }
        score += size_score.get(size, 1.0)

        # 融资阶段
        stage_score = {
            "已上市": 4.0, "D轮及以上": 3.5, "C轮": 3.0, "B轮": 2.5,
            "A轮": 2.0, "天使轮": 1.5, "未融资": 1.0,
        }
        score += stage_score.get(stage, 1.0)

        return min(20.0, score)

    def _freshness_score(self, row: pd.Series) -> float:
        """数据新鲜度 0-20。"""
        crawl_time = row.get("crawl_time")
        publish_time = row.get("publish_time")

        # 优先使用 crawl_time
        time_val = crawl_time if pd.notna(crawl_time) else publish_time
        if pd.isna(time_val) or time_val is None:
            return 5.0

        try:
            if isinstance(time_val, str):
                # 尝试多种格式
                for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d"]:
                    try:
                        dt = datetime.strptime(time_val[:19], fmt)
                        break
                    except ValueError:
                        continue
                else:
                    return 5.0
            else:
                dt = pd.to_datetime(time_val)

            days = (self.now - dt).days
            if days <= 7:
                return 20.0
            elif days <= 30:
                return 16.0
            elif days <= 60:
                return 12.0
            elif days <= 90:
                return 8.0
            else:
                return 4.0
        except Exception:
            return 5.0

    def _skill_score(self, row: pd.Series) -> float:
        """技能匹配度 0-20。"""
        skills = row.get("skills", "")
        if pd.isna(skills) or not skills:
            return 0.0

        try:
            import json
            arr = json.loads(skills)
        except (json.JSONDecodeError, TypeError):
            arr = [s.strip() for s in str(skills).split(",") if s.strip()]

        if not arr:
            return 0.0

        skill_set = {str(s).strip().lower() for s in arr}
        n_skills = len(skill_set)
        n_hot = len(skill_set & self.HOT_SKILLS)

        # 技能数量分 + 热门技能分
        score = min(10.0, n_skills * 1.0) + min(10.0, n_hot * 2.0)
        return min(20.0, score)

    def score(self, row: pd.Series) -> dict[str, Any]:
        """计算单条岗位质量分，返回详细分数。"""
        scores = {
            "salary_realism": self._salary_realism_score(row),
            "description": self._description_score(row),
            "company": self._company_score(row),
            "freshness": self._freshness_score(row),
            "skill": self._skill_score(row),
        }
        total = sum(scores.values())
        scores["total"] = round(total, 1)
        scores["grade"] = self._grade(total)
        return scores

    def _grade(self, total: float) -> str:
        if total >= 85:
            return "A"
        elif total >= 70:
            return "B"
        elif total >= 55:
            return "C"
        elif total >= 40:
            return "D"
        return "E"

    def add_scores(self, df: pd.DataFrame) -> pd.DataFrame:
        """为 DataFrame 添加质量评分列。"""
        if df.empty:
            df["quality_score"] = pd.Series(dtype=float)
            df["quality_grade"] = pd.Series(dtype=str)
            df["quality_salary"] = pd.Series(dtype=float)
            df["quality_desc"] = pd.Series(dtype=float)
            df["quality_company"] = pd.Series(dtype=float)
            df["quality_freshness"] = pd.Series(dtype=float)
            df["quality_skill"] = pd.Series(dtype=float)
            return df

        records = []
        for _, row in df.iterrows():
            records.append(self.score(row))

        score_df = pd.DataFrame(records)
        df = df.reset_index(drop=True)
        df["quality_score"] = score_df["total"]
        df["quality_grade"] = score_df["grade"]
        df["quality_salary"] = score_df["salary_realism"]
        df["quality_desc"] = score_df["description"]
        df["quality_company"] = score_df["company"]
        df["quality_freshness"] = score_df["freshness"]
        df["quality_skill"] = score_df["skill"]
        return df


def add_salary_confidence(df: pd.DataFrame) -> pd.DataFrame:
    """添加薪资可信度字段。"""
    if df.empty:
        df["salary_confidence"] = pd.Series(dtype=str)
        df["salary_confidence_label"] = pd.Series(dtype=str)
        return df

    def _label(row):
        if pd.isna(row.get("salary_avg")) or row["salary_avg"] <= 0:
            return "unknown", "无薪资"
        if pd.notna(row.get("salary_predicted")) and row["salary_predicted"] == 1:
            return "predicted", "预测薪资"
        return "real", "真实薪资"

    conf = df.apply(_label, axis=1)
    df["salary_confidence"] = conf.apply(lambda x: x[0])
    df["salary_confidence_label"] = conf.apply(lambda x: x[1])
    return df


def add_freshness_label(df: pd.DataFrame, now: datetime | None = None) -> pd.DataFrame:
    """添加数据新鲜度标签。"""
    if df.empty:
        df["freshness_label"] = pd.Series(dtype=str)
        df["freshness_days"] = pd.Series(dtype=float)
        return df

    now = now or datetime.now()

    def _fresh(row):
        time_val = row.get("crawl_time") if pd.notna(row.get("crawl_time")) else row.get("publish_time")
        if pd.isna(time_val) or time_val is None:
            return "unknown", None
        try:
            dt = pd.to_datetime(time_val)
            days = (now - dt).days
            if days <= 7:
                return "hot", days
            elif days <= 30:
                return "recent", days
            elif days <= 90:
                return "warm", days
            else:
                return "stale", days
        except Exception:
            return "unknown", None

    fresh = df.apply(_fresh, axis=1)
    df["freshness_label"] = fresh.apply(lambda x: x[0])
    df["freshness_days"] = fresh.apply(lambda x: x[1])
    return df


def enrich_job_quality(df: pd.DataFrame) -> pd.DataFrame:
    """一站式数据可信度增强。"""
    df = add_salary_confidence(df)
    df = add_freshness_label(df)
    scorer = JobQualityScorer()
    df = scorer.add_scores(df)
    return df
