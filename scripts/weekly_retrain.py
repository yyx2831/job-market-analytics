#!/usr/bin/env python3
"""模型重训练 + 数据质量报告 — 供 cron 定期调用。

用法:
  python scripts/weekly_retrain.py

功能:
  1. 检查数据新鲜度（最新 crawl_time）
  2. 重新训练薪资预测模型
  3. 输出数据质量报告
  4. JSON 摘要供告警使用
"""

from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DB_PATH = ROOT / "data" / "processed" / "jobs.db"
MODEL_PATH = ROOT / "data" / "processed" / "salary_model_v2.pkl"
REPORT_DIR = ROOT / "data" / "processed" / "reports"


def check_data_freshness(conn: sqlite3.Connection) -> dict:
    """检查数据新鲜度。"""
    row = conn.execute(
        "SELECT MAX(crawl_time) as latest, MIN(crawl_time) as earliest, COUNT(*) as total FROM jobs"
    ).fetchone()

    latest = row[0] or ""
    earliest = row[1] or ""
    total = row[2] or 0

    # 今日 / 昨日新增
    today = datetime.now().strftime("%Y-%m-%d")
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

    today_count = conn.execute(
        "SELECT COUNT(*) FROM jobs WHERE crawl_time LIKE ?", (f"{today}%",)
    ).fetchone()[0]

    yesterday_count = conn.execute(
        "SELECT COUNT(*) FROM jobs WHERE crawl_time LIKE ?", (f"{yesterday}%",)
    ).fetchone()[0]

    # 最近 7 天
    week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    week_count = conn.execute(
        "SELECT COUNT(*) FROM jobs WHERE crawl_time >= ?", (week_ago,)
    ).fetchone()[0]

    return {
        "total_jobs": total,
        "latest_crawl": latest,
        "earliest_crawl": earliest,
        "today_new": today_count,
        "yesterday_new": yesterday_count,
        "last_7_days_new": week_count,
        "is_stale": today_count == 0 and yesterday_count == 0,
    }


def check_data_quality(conn: sqlite3.Connection) -> dict:
    """数据质量检查。"""
    total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]

    # 薪资覆盖
    with_salary = conn.execute("SELECT COUNT(*) FROM jobs WHERE salary_avg > 0").fetchone()[0]
    salary_null = conn.execute("SELECT COUNT(*) FROM jobs WHERE salary_avg IS NULL OR salary_avg = 0").fetchone()[0]
    salary_outlier = conn.execute(
        "SELECT COUNT(*) FROM jobs WHERE salary_avg > 0 AND (salary_avg < 2000 OR salary_avg > 100000)"
    ).fetchone()[0]

    # 城市缺失
    city_null = conn.execute("SELECT COUNT(*) FROM jobs WHERE city IS NULL OR city = ''").fetchone()[0]

    # 日期缺失
    date_null = conn.execute("SELECT COUNT(*) FROM jobs WHERE publish_time IS NULL OR publish_time = ''").fetchone()[0]

    # 技能缺失
    skills_null = conn.execute("SELECT COUNT(*) FROM jobs WHERE skills IS NULL OR skills = '' OR skills = '[]'").fetchone()[0]

    # 重复检测
    dup_count = conn.execute(
        "SELECT COUNT(*) FROM (SELECT title, company_name, city, COUNT(*) as c FROM jobs GROUP BY title, company_name, city HAVING c > 1)"
    ).fetchone()[0]

    return {
        "total": total,
        "salary_coverage_pct": round(with_salary / total * 100, 1) if total else 0,
        "salary_null": salary_null,
        "salary_outlier": salary_outlier,
        "city_null": city_null,
        "date_null": date_null,
        "skills_null": skills_null,
        "duplicate_groups": dup_count,
        "health_score": _calc_health_score(total, with_salary, city_null, date_null, skills_null, salary_outlier, dup_count),
    }


def _calc_health_score(total, with_salary, city_null, date_null, skills_null, outlier, dup) -> int:
    """计算数据健康分 (0-100)。"""
    if total == 0:
        return 0
    score = 100
    # 薪资覆盖扣分
    salary_pct = with_salary / total
    if salary_pct < 0.5:
        score -= (0.5 - salary_pct) * 30
    # 缺失值扣分
    score -= (city_null / total) * 20
    score -= (date_null / total) * 15
    score -= (skills_null / total) * 10
    # 异常值扣分
    score -= (outlier / total) * 10
    # 重复扣分
    score -= min(dup / total * 50, 15)
    return max(0, min(100, int(score)))


def main():
    print("=" * 60)
    print(f"🔄 每周模型重训练 + 数据质量报告")
    print(f"   时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    if not DB_PATH.exists():
        print("❌ 数据库不存在")
        sys.exit(2)

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    # 1. 数据新鲜度
    print("\n1️⃣ 数据新鲜度检查...")
    freshness = check_data_freshness(conn)
    print(f"   总岗位: {freshness['total_jobs']}")
    print(f"   今日新增: {freshness['today_new']}")
    print(f"   昨日新增: {freshness['yesterday_new']}")
    print(f"   最近7天: {freshness['last_7_days_new']}")
    if freshness["is_stale"]:
        print("   ⚠️ 数据过期：今日和昨日均无新增")

    # 2. 数据质量
    print("\n2️⃣ 数据质量检查...")
    quality = check_data_quality(conn)
    print(f"   健康分: {quality['health_score']}/100")
    print(f"   薪资覆盖: {quality['salary_coverage_pct']}%")
    print(f"   城市缺失: {quality['city_null']}")
    print(f"   日期缺失: {quality['date_null']}")
    print(f"   技能缺失: {quality['skills_null']}")
    print(f"   薪资异常: {quality['salary_outlier']}")
    print(f"   重复组数: {quality['duplicate_groups']}")

    conn.close()

    # 3. 模型重训练
    print("\n3️⃣ 模型重训练...")
    model_result = {"status": "skipped"}

    if freshness["last_7_days_new"] > 0:
        try:
            import pandas as pd
            from src.database import connect
            from src.analytics.salary_predictor import SalaryPredictor

            db_conn = connect(DB_PATH)
            cols = [
                "id", "source", "title", "company_name", "city", "district",
                "salary_text", "salary_min", "salary_max", "salary_avg",
                "salary_months", "salary_unit", "experience", "education",
                "industry", "company_size", "financing_stage",
                "skills", "publish_time", "crawl_time", "is_active",
            ]
            df = pd.read_sql(f"SELECT {','.join(cols)} FROM jobs", db_conn)
            db_conn.close()

            pred = SalaryPredictor()
            metrics = pred.train(df)
            pred.save(str(MODEL_PATH))

            model_result = {
                "status": "success",
                "best_model": metrics.get("best_model", "N/A"),
                "r2": metrics.get("GradientBoost_r2", metrics.get("RandomForest_r2", 0)),
                "cv_r2": metrics.get("cv_r2_mean", 0),
                "samples": metrics.get("samples", 0),
                "features": metrics.get("features", 0),
                "model_path": str(MODEL_PATH),
            }
            print(f"   ✅ 模型重训练成功")
            print(f"   最佳模型: {model_result['best_model']}")
            print(f"   R²: {model_result['r2']:.4f}")
            print(f"   交叉验证 R²: {model_result['cv_r2']:.4f}")
            print(f"   样本数: {model_result['samples']}")

        except Exception as e:
            model_result = {"status": "error", "error": str(e)}
            print(f"   ❌ 模型重训练失败: {e}")
    else:
        print("   ⏭️ 跳过：最近 7 天无新数据")

    # 4. 汇总报告
    summary = {
        "timestamp": datetime.now().isoformat(),
        "freshness": freshness,
        "quality": quality,
        "model": model_result,
    }

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORT_DIR / f"weekly_report_{datetime.now().strftime('%Y%m%d')}.json"
    report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\n📄 报告已保存: {report_path}")

    print("\n" + "=" * 60)
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    # 退出码
    if quality["health_score"] < 50:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
