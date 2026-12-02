"""FastAPI 服务 — 岗位市场分析 REST API 入口。

端点:
  POST /api/benchmark     — 岗位对标
  POST /api/predict        — 薪资预测
  GET  /api/search          — 岗位搜索
  GET  /api/heatmap         — 薪资热力
  GET  /api/stats/chengdu   — 成都市场概况

启动:
  uvicorn src.api.main:app --reload --port 8502
"""

from __future__ import annotations

import logging
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

# ── 日志配置 ────────────────────────────────────────────────────
logger = logging.getLogger("api")
logger.setLevel(logging.INFO)
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter(
    '%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S'
))
logger.addHandler(handler)

# ── 请求日志文件 ────────────────────────────────────────────────
LOG_DIR = Path(__file__).resolve().parents[2] / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
file_handler = logging.FileHandler(LOG_DIR / f"api_{datetime.now().strftime('%Y%m%d')}.log")
file_handler.setFormatter(logging.Formatter(
    '%(asctime)s [%(levelname)s] %(message)s', datefmt='%Y-%m-%d %H:%M:%S'
))
logger.addHandler(file_handler)

from .models import (
    BenchmarkRequest,
    BenchmarkResponse,
    PredictRequest,
    PredictResponse,
    SearchParams,
    JobItem,
    SearchResponse,
    HeatmapParams,
    HeatmapItem,
    HeatmapResponse,
    ChengduStatsResponse,
    ChengduSkillItem,
    ChengduFamilyItem,
    ResumeMatchRequest,
    ResumeMatchResponse,
    ResumeMatchItem,
    SkillGapRequest,
    SkillGapResponse,
)

# 用于 API 数据可信度增强
from src.analytics.job_quality import enrich_job_quality

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "processed" / "jobs.db")
MODEL_PATH = str(ROOT / "data" / "processed" / "salary_model_v2.pkl")

# ── DB 连接管理 ────────────────────────────────────────────────────
_db_conn: sqlite3.Connection | None = None

def get_db() -> sqlite3.Connection:
    """获取全局 DB 连接（线程安全，FastAPI dependency）。"""
    global _db_conn
    if _db_conn is None:
        _db_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _db_conn.row_factory = sqlite3.Row
    return _db_conn

# ── 启动时加载模型 ────────────────────────────────────────────────
_predictor = None
if Path(MODEL_PATH).exists():
    try:
        from src.analytics.salary_predictor import SalaryPredictor
        _predictor = SalaryPredictor.load(MODEL_PATH)
        logger.info(f"模型已加载: {MODEL_PATH}")
    except Exception as e:
        logger.warning(f"模型加载失败: {e}")
else:
    logger.warning(f"模型文件不存在: {MODEL_PATH}，/api/predict 将不可用")

app = FastAPI(
    title="Job Market Analytics API",
    description="岗位市场分析 REST API — 对标、预测（含分位数区间）、搜索、热力、统计、简历匹配、技能差距",
    version="2.0.0",
)

# ── 限流 ─────────────────────────────────────────────────────────
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

@app.on_event("shutdown")
def _close_db():
    global _db_conn
    if _db_conn:
        _db_conn.close()
        _db_conn = None

# ── CORS ───────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── 请求日志中间件 ─────────────────────────────────────────────────
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """记录每个 API 请求的方法、路径、耗时、状态码。"""
    start = time.time()
    response = await call_next(request)
    duration_ms = (time.time() - start) * 1000

    # 跳过 /docs /openapi.json 等非业务路径
    path = request.url.path
    if path.startswith("/docs") or path.startswith("/openapi") or path.startswith("/redoc"):
        return response

    logger.info(
        f"{request.method} {path} → {response.status_code} ({duration_ms:.0f}ms) "
        f"IP={request.client.host if request.client else '-'}"
    )
    return response


# ═════════════════════════════════════════════════════════════════════
# POST /api/benchmark — 岗位对标
# ═════════════════════════════════════════════════════════════════════

@app.post("/api/benchmark", response_model=BenchmarkResponse, tags=["对标"])
@limiter.limit("30/minute")
async def benchmark(request: Request, req: BenchmarkRequest):
    """将个人岗位条件与市场数据进行对标分析。

    调用 PositionBenchmark.benchmark() 获取完整对标结果，
    包括全国和本城的 P25/P50/P75、百分位定位、TOP 技能、相似岗位等。
    """
    from src.analytics.position_benchmark import PositionBenchmark

    if req.salary <= 0:
        raise HTTPException(status_code=400, detail="薪资必须大于 0")

    try:
        bm = PositionBenchmark(DB_PATH).load()
        result = bm.benchmark(
            title=req.title,
            salary=req.salary,
            city=req.city,
        )
        return BenchmarkResponse(**result.to_dict())

    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="数据库文件未找到，请先运行数据采集")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"对标分析失败: {str(e)}")


# ═════════════════════════════════════════════════════════════════════
# POST /api/predict — 薪资预测
# ═════════════════════════════════════════════════════════════════════

@app.post("/api/predict", response_model=PredictResponse, tags=["预测"])
@limiter.limit("30/minute")
async def predict(request: Request, req: PredictRequest):
    """基于城市/经验/学历/技能预测薪资（v2 模型 + 分位数区间）。

    加载训练好的 SalaryPredictor v2 模型进行预测，
    返回预测月薪、分位数区间（P10/P25/P50/P75/P90）和 TOP 特征重要性。
    """
    if _predictor is None:
        raise HTTPException(status_code=503, detail="模型未加载，请先运行 python scripts/train_salary_model.py")

    try:
        result = _predictor.predict(
            city=req.city,
            experience=req.experience,
            education=req.education,
            skills=req.skills,
            company_size=req.company_size,
            industry=req.industry,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"预测失败: {str(e)}")

    salary = result.get("prediction", 0)
    if salary is None or salary == 0:
        raise HTTPException(status_code=500, detail="模型返回无效预测值")

    # 置信区间：优先用分位数，否则用 MAE
    quantiles = result.get("quantiles")
    if quantiles:
        ci_low = quantiles.get("P25", int(salary * 0.85))
        ci_high = quantiles.get("P75", int(salary * 1.15))
    else:
        mae = _predictor.metrics.get("rf_mae", 3000)
        ci_low = max(0, int(salary - mae))
        ci_high = int(salary + mae)

    # TOP 特征
    top_features = [
        {"feature": k, "importance": round(v, 4)}
        for k, v in sorted(_predictor.rf_importance.items(), key=lambda x: -x[1])[:10]
    ]

    return PredictResponse(
        predicted_salary=salary,
        confidence_interval=[ci_low, ci_high],
        top_features=top_features,
        monthly=result.get("monthly", f"¥{salary / 1000:.1f}K/月"),
        quantiles=quantiles,
        salary_range=result.get("salary_range"),
        salary_range_90=result.get("salary_range_90"),
    )


# ═════════════════════════════════════════════════════════════════════
# GET /api/search — 岗位搜索
# ═════════════════════════════════════════════════════════════════════

@app.get("/api/search", response_model=SearchResponse, tags=["搜索"])
@limiter.limit("60/minute")
async def search_jobs(request: Request, params: SearchParams = Depends()):
    """全文搜索 + 多维筛选岗位。

    支持 keyword 模糊搜索（title/company/description/skills）、
    city、min_salary 筛选，结果按 publish_time 降序排列。
    """
    conn = get_db()
    conn.row_factory = sqlite3.Row

    # 构建查询
    clauses = ["1=1"]
    sql_params: list = []

    if params.keyword:
        kw = f"%{params.keyword}%"
        clauses.append(
            "(title LIKE ? OR company_name LIKE ? OR skills LIKE ?)"
        )
        sql_params.extend([kw, kw, kw])

    if params.city:
        clauses.append("city = ?")
        sql_params.append(params.city)

    if params.min_salary and params.min_salary > 0:
        clauses.append("salary_avg >= ?")
        sql_params.append(params.min_salary)

    where = " AND ".join(clauses)
    limit = min(params.limit, 200)

    sql = f"""
        SELECT id, title, company_name as company, city, salary_avg,
               salary_text, salary_predicted, experience, education, skills, industry,
               company_size, financing_stage, description, publish_time, crawl_time
        FROM jobs
        WHERE is_active=1 AND {where}
        ORDER BY publish_time DESC
        LIMIT ?
    """
    sql_params.append(limit)

    try:
        cur = conn.execute(sql, sql_params)
        rows = cur.fetchall()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")
    finally:
        pass

    # Count total (without LIMIT)
    count_sql = f"SELECT COUNT(*) as cnt FROM jobs WHERE is_active=1 AND {where}"
    try:
        total = conn.execute(count_sql, sql_params[:-1]).fetchone()["cnt"]
    except Exception:
        total = len(rows)


    # 数据可信度增强
    df = pd.DataFrame([dict(r) for r in rows])
    if not df.empty:
        df = enrich_job_quality(df)

    jobs = []
    for _, r in df.iterrows():
        jobs.append(JobItem(
            id=int(r["id"]),
            title=r["title"],
            company=r["company"],
            city=r["city"] or "",
            salary_avg=r["salary_avg"],
            salary_text=r["salary_text"] or "",
            experience=r["experience"] or "",
            education=r["education"] or "",
            skills=[s.strip() for s in (r["skills"] or "").split(",") if s.strip()],
            industry=r["industry"] or "",
            company_size=r["company_size"] or "",
            publish_time=r["publish_time"] or "",
            salary_confidence=r.get("salary_confidence"),
            quality_score=r.get("quality_score"),
            quality_grade=r.get("quality_grade"),
            freshness_label=r.get("freshness_label"),
            freshness_days=int(r["freshness_days"]) if pd.notna(r.get("freshness_days")) else None,
        ))

    return SearchResponse(total=total, count=len(jobs), jobs=jobs)


# ═════════════════════════════════════════════════════════════════════
# GET /api/heatmap — 薪资热力
# ═════════════════════════════════════════════════════════════════════

@app.get("/api/heatmap", response_model=HeatmapResponse, tags=["热力"])
async def heatmap(params: HeatmapParams = Depends()):
    """获取指定职位族的跨城市薪资热力数据。

    返回各城市的 P25/P50/P75/均值 和样本数量，
    按 P50 降序排列。
    """
    from src.analytics.position_benchmark import PositionBenchmark

    try:
        bm = PositionBenchmark(DB_PATH).load()
        data = bm.city_heatmap(
            title_family=params.family,
            min_count=params.min_count,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"热力分析失败: {str(e)}")

    items = [
        HeatmapItem(
            city=city,
            p25=d["p25"],
            p50=d["p50"],
            p75=d["p75"],
            mean=d["mean"],
            count=d["count"],
        )
        for city, d in sorted(data.items(), key=lambda x: -x[1]["p50"])
    ]

    return HeatmapResponse(family=params.family, cities=len(items), data=items)


# ═════════════════════════════════════════════════════════════════════
# GET /api/stats/chengdu — 成都市场概况
# ═════════════════════════════════════════════════════════════════════

@app.get("/api/stats/chengdu", response_model=ChengduStatsResponse, tags=["统计"])
async def chengdu_stats():
    """返回成都市场的核心统计指标。

    包含：总岗位数、均薪、中位薪资、热门技能 TOP 10、
    职位族分布、学历/经验分布等。
    """
    import numpy as np
    from collections import Counter
    from src.analytics.position_benchmark import normalize_title

    conn = get_db()
    conn.row_factory = sqlite3.Row

    cur = conn.execute("""
        SELECT * FROM jobs WHERE is_active=1
        AND city = '成都'
          AND salary_avg > 0
          AND salary_avg < 100000
    """)
    rows = cur.fetchall()

    if not rows:
        raise HTTPException(status_code=404, detail="成都暂无岗位数据")

    total = len(rows)
    salaries = np.array([r["salary_avg"] for r in rows if r["salary_avg"]])

    # 技能统计
    skill_counter: Counter = Counter()
    for r in rows:
        skills_str = r["skills"] or ""
        try:
            import json
            items = json.loads(skills_str)
            for s in items:
                s = str(s).strip()
                if s:
                    skill_counter[s] += 1
        except (json.JSONDecodeError, TypeError):
            for s in skills_str.split(","):
                s = s.strip()
                if s:
                    skill_counter[s] += 1

    top_skills = sorted(skill_counter.items(), key=lambda x: -x[1])[:10]

    # 职位族分布
    family_counter: Counter = Counter()
    for r in rows:
        _, _, fam = normalize_title(r["title"] or "")
        family_counter[fam] += 1

    # 学历分布
    edu_counter: Counter = Counter()
    for r in rows:
        edu_counter[r["education"] or "未知"] += 1

    # 经验分布
    exp_counter: Counter = Counter()
    for r in rows:
        exp_counter[r["experience"] or "未知"] += 1

    return ChengduStatsResponse(
        total_jobs=total,
        avg_salary=int(np.mean(salaries)) if len(salaries) > 0 else 0,
        median_salary=int(np.median(salaries)) if len(salaries) > 0 else 0,
        p25_salary=int(np.percentile(salaries, 25)) if len(salaries) > 0 else 0,
        p75_salary=int(np.percentile(salaries, 75)) if len(salaries) > 0 else 0,
        top_skills=[
            ChengduSkillItem(skill=sk, count=c, penetration=round(c / total * 100, 1))
            for sk, c in top_skills
        ],
        job_families=[
            ChengduFamilyItem(family=f, count=c, pct=round(c / total * 100, 1))
            for f, c in sorted(family_counter.items(), key=lambda x: -x[1])
        ],
        education_dist={k: v for k, v in sorted(edu_counter.items(), key=lambda x: -x[1])},
        experience_dist={k: v for k, v in sorted(exp_counter.items(), key=lambda x: -x[1])},
    )


# ═════════════════════════════════════════════════════════════════════
# POST /api/resume-match — 简历匹配
# ═════════════════════════════════════════════════════════════════════

@app.post("/api/resume-match", response_model=ResumeMatchResponse, tags=["简历匹配"])
@limiter.limit("10/minute")
async def resume_match(request: Request, req: ResumeMatchRequest):
    """解析简历文本，提取技能，匹配岗位并返回推荐列表。

    支持纯技能匹配和语义匹配两种模式。
    返回匹配岗位、匹配分数、已匹配/缺失技能。
    """
    import pandas as pd
    from src.analytics.resume_matcher import ResumeMatcher

    try:
        conn = get_db()
        cols = [
            "id", "source", "title", "company_name", "city", "district",
            "salary_text", "salary_min", "salary_max", "salary_avg",
            "experience", "education", "industry", "company_size",
            "source_url", "skills", "is_active",
        ]
        df = pd.read_sql(f"SELECT {','.join(cols)} FROM jobs WHERE is_active=1", conn)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"数据库读取失败: {e}")

    try:
        matcher = ResumeMatcher()
        matcher.load_jobs(df)
        result = matcher.match_resume(
            resume_text=req.resume_text,
            city=req.city,
            top_k=req.top_k,
            use_semantic=req.use_semantic,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"匹配失败: {e}")

    recommendations = [
        ResumeMatchItem(
            title=rec["title"] or "",
            company_name=rec["company_name"] or "",
            city=rec["city"] or "",
            salary_avg=rec.get("salary_avg"),
            match_score=rec["match_score"],
            skill_match_score=rec["skill_match_score"],
            semantic_score=rec["semantic_score"],
            matched_skills=rec["matched_skills"],
            missing_skills=rec["missing_skills"],
        )
        for rec in result["recommendations"]
    ]

    return ResumeMatchResponse(
        resume_skills=result["resume_skills"],
        matched_count=result["matched_count"],
        skill_coverage=result["skill_coverage"],
        recommendations=recommendations,
        top_missing_skills=result["top_missing_skills"],
    )


# ═════════════════════════════════════════════════════════════════════
# POST /api/skill-gap — 技能差距分析
# ═════════════════════════════════════════════════════════════════════

@app.post("/api/skill-gap", response_model=SkillGapResponse, tags=["简历匹配"])
@limiter.limit("10/minute")
async def skill_gap(request: Request, req: SkillGapRequest):
    """分析简历技能与目标城市市场的差距。

    返回目标城市 TOP 30 热门技能中，已掌握 vs 缺失的列表。
    """
    import pandas as pd
    from src.analytics.resume_matcher import ResumeMatcher

    try:
        conn = get_db()
        df = pd.read_sql("SELECT id, title, city, skills FROM jobs WHERE is_active=1", conn)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"数据库读取失败: {e}")

    try:
        matcher = ResumeMatcher()
        matcher.load_jobs(df)
        gap = matcher.analyze_skill_gap(req.resume_text, target_city=req.target_city)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"分析失败: {e}")

    return SkillGapResponse(
        target_city=gap["target_city"],
        resume_skills=gap["resume_skills"],
        top_skills_in_city=gap["top_skills_in_city"],
        my_top_skills=gap["my_top_skills"],
        missing_top_skills=gap["missing_top_skills"],
    )


# ── 健康检查 ───────────────────────────────────────────────────────

@app.get("/api/health", tags=["系统"])
async def health():
    """服务健康检查。"""
    db_exists = Path(DB_PATH).exists()
    return {
        "status": "ok" if db_exists else "degraded",
        "database": "connected" if db_exists else "missing",
        "version": "2.1.0",
    }


# ── 市场总览 ─────────────────────────────────────────────────────────

@app.get("/api/overview", tags=["统计"])
@limiter.limit("30/minute")
async def market_overview(request: Request):
    """市场总览统计 — 全量数据 KPI。"""
    conn = get_db()
    conn.row_factory = sqlite3.Row

    total = conn.execute("SELECT COUNT(*) as c FROM jobs WHERE is_active=1").fetchone()["c"]
    with_salary = conn.execute("SELECT COUNT(*) as c FROM jobs WHERE is_active=1 AND salary_avg > 0").fetchone()["c"]
    with_desc = conn.execute("SELECT COUNT(*) as c FROM jobs WHERE is_active=1 AND description IS NOT NULL AND description != ''").fetchone()["c"]
    total_cities = conn.execute("SELECT COUNT(DISTINCT city) as c FROM jobs WHERE is_active=1 AND city IS NOT NULL").fetchone()["c"]
    total_companies = conn.execute("SELECT COUNT(DISTINCT company_name) as c FROM jobs WHERE is_active=1 AND company_name IS NOT NULL").fetchone()["c"]

    # 来源分布
    source_rows = conn.execute("""
        SELECT source, COUNT(*) as cnt
        FROM jobs WHERE is_active=1 GROUP BY source ORDER BY cnt DESC LIMIT 10
    """).fetchall()

    # 城市分布 TOP 10
    city_rows = conn.execute("""
        SELECT city, COUNT(*) as cnt, ROUND(AVG(salary_avg), 0) as avg_sal
        FROM jobs WHERE is_active=1 AND city IS NOT NULL
        GROUP BY city ORDER BY cnt DESC LIMIT 10
    """).fetchall()

    # 薪资统计
    sal_row = conn.execute("""
        SELECT
            ROUND(AVG(salary_avg), 0) as mean_sal
        FROM jobs WHERE is_active=1 AND salary_avg > 0 AND salary_avg < 100000
    """).fetchone()

    # 中位数手动计算
    sal_values = [r[0] for r in conn.execute("""
        SELECT salary_avg FROM jobs WHERE is_active=1
        AND salary_avg > 0 AND salary_avg < 100000
        ORDER BY salary_avg
    """).fetchall()]
    median_sal = None
    if sal_values:
        n = len(sal_values)
        median_sal = sal_values[n // 2] if n % 2 == 1 else round((sal_values[n // 2 - 1] + sal_values[n // 2]) / 2)


    return {
        "total_jobs": total,
        "salary_coverage": with_salary,
        "salary_coverage_pct": round(with_salary / total * 100, 1) if total else 0,
        "description_coverage": with_desc,
        "description_coverage_pct": round(with_desc / total * 100, 1) if total else 0,
        "total_cities": total_cities,
        "total_companies": total_companies,
        "avg_salary": sal_row["mean_sal"] if sal_row else None,
        "median_salary": median_sal,
        "top_sources": [{"source": r["source"], "count": r["cnt"]} for r in source_rows],
        "top_cities": [{"city": r["city"], "count": r["cnt"], "avg_salary": r["avg_sal"]} for r in city_rows],
    }


# ── 技能排行 ─────────────────────────────────────────────────────────

@app.get("/api/skills", tags=["统计"])
@limiter.limit("30/minute")
async def skill_ranking(
    request: Request,
    city: Optional[str] = Query(None, description="筛选城市"),
    limit: int = Query(20, ge=1, le=100, description="返回数量"),
):
    """技能需求排行 — 按出现频次降序。"""
    import json

    conn = get_db()
    conn.row_factory = sqlite3.Row

    if city:
        rows = conn.execute("SELECT skills FROM jobs WHERE is_active=1 AND city = ? AND skills IS NOT NULL", (city,)).fetchall()
    else:
        rows = conn.execute("SELECT skills FROM jobs WHERE is_active=1 AND skills IS NOT NULL").fetchall()

    skill_counter: dict = {}
    for r in rows:
        skills_str = r["skills"] or ""
        try:
            items = json.loads(skills_str)
            for s in items:
                s = str(s).strip()
                if s:
                    skill_counter[s] = skill_counter.get(s, 0) + 1
        except (json.JSONDecodeError, TypeError):
            for s in skills_str.split(","):
                s = s.strip()
                if s:
                    skill_counter[s] = skill_counter.get(s, 0) + 1


    ranked = sorted(skill_counter.items(), key=lambda x: -x[1])[:limit]
    return {
        "city": city or "全国",
        "total_jobs": len(rows),
        "skills": [{"skill": s, "count": c} for s, c in ranked],
    }


# ── 薪资谈判助手 ──────────────────────────────────────────────

class NegotiateRequest(BaseModel):
    """薪资谈判请求模型。"""
    city: str = Field(default="成都", description="目标城市")
    experience: str = Field(default="3-5年", description="工作经验")
    education: str = Field(default="本科", description="学历")
    skills: list[str] = Field(default=[], description="技能列表")
    company_size: str = Field(default="150-500人", description="公司规模")
    industry: str = Field(default="互联网", description="行业")
    current_offer: Optional[float] = Field(default=None, description="已拿到的 offer 月薪")
    current_salary: Optional[float] = Field(default=None, description="当前月薪")
    target_company: Optional[str] = Field(default=None, description="目标公司名")


@app.post("/api/negotiate", tags=["谈判"])
@limiter.limit("20/minute")
async def salary_negotiation(request: Request, body: NegotiateRequest):
    """薪资谈判助手 — 输入条件 + offer，输出市场分析 + 谈判建议。

    基于：
    - 薪资预测模型（分位数回归 P10-P90）
    - 市场真实薪资统计
    - 公司级薪资基准
    - 规则引擎生成谈判策略
    """
    from src.analytics.salary_advisor import SalaryAdvisor

    advisor = SalaryAdvisor()
    try:
        result = advisor.advise(
            city=body.city,
            experience=body.experience,
            education=body.education,
            skills=body.skills,
            company_size=body.company_size,
            industry=body.industry,
            current_offer=body.current_offer,
            current_salary=body.current_salary,
            target_company=body.target_company,
        )
        logger.info(f"POST /api/negotiate → {body.city} {body.experience} {body.skills[:3]}")
        return result
    except Exception as e:
        logger.error(f"POST /api/negotiate error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        advisor.close()


# ── POST /api/career/jd-analysis — JD 智能解读 ──

@app.post("/api/career/jd-analysis", tags=["求职助手"])
async def career_jd_analysis(jd_text: str):
    """JD 智能解读 — 提取技能/软技能/工作内容/面试方向。"""
    from src.analytics.career_copilot import CareerCopilot
    copilot = CareerCopilot()
    try:
        result = copilot.analyze_jd(jd_text)
        return result
    except Exception as e:
        logger.error(f"POST /api/career/jd-analysis error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        copilot.close()


# ── POST /api/career/resume-optimize — 简历优化 ──

@app.post("/api/career/resume-optimize", tags=["求职助手"])
async def career_resume_optimize(resume_text: str, jd_text: str):
    """简历定制建议 — 匹配度分析 + 优化建议。"""
    from src.analytics.career_copilot import CareerCopilot
    copilot = CareerCopilot()
    try:
        result = copilot.optimize_resume(resume_text, jd_text)
        return result
    except Exception as e:
        logger.error(f"POST /api/career/resume-optimize error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        copilot.close()


# ── POST /api/career/interview — 面试题生成 ──

@app.post("/api/career/interview", tags=["求职助手"])
async def career_interview_questions(
    jd_text: str = "",
    skills: list[str] = None,
    focus_level: str = "mixed",
):
    """面试题生成 — 从 JD/技能列表生成面试题。"""
    from src.analytics.career_copilot import CareerCopilot
    copilot = CareerCopilot()
    try:
        result = copilot.generate_interview_questions(
            jd_text=jd_text, skills=skills or [], focus_level=focus_level
        )
        return result
    except Exception as e:
        logger.error(f"POST /api/career/interview error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        copilot.close()


# ────────────────────────────────────────────────────────────────
# 新增端点 v2.2
# ────────────────────────────────────────────────────────────────

# ── GET /api/jobs — 岗位列表(分页) ──

@app.get("/api/jobs", tags=["岗位查询"])
async def list_jobs(
    city: Optional[str] = None,
    source: Optional[str] = None,
    keyword: Optional[str] = None,
    min_salary: int = 0,
    max_salary: int = 0,
    experience: Optional[str] = None,
    education: Optional[str] = None,
    sort: str = "salary_desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """岗位列表查询 — 支持多维度筛选 + 分页。"""
    conn = get_db()
    where = ["is_active=1"]
    params: list = []

    if city:
        where.append("city = ?")
        params.append(city)
    if source:
        where.append("source = ?")
        params.append(source)
    if keyword:
        where.append("(title LIKE ? OR company_name LIKE ? OR skills LIKE ?)")
        kw = f"%{keyword}%"
        params.extend([kw, kw, kw])
    if min_salary > 0:
        where.append("salary_avg >= ?")
        params.append(min_salary)
    if max_salary > 0:
        where.append("salary_avg <= ?")
        params.append(max_salary)
    if experience:
        where.append("experience LIKE ?")
        params.append(f"%{experience}%")
    if education:
        where.append("education LIKE ?")
        params.append(f"%{education}%")

    where.insert(0, "is_active=1")
    where_clause = " AND ".join(where)

    sort_map = {
        "salary_desc": "salary_avg DESC",
        "salary_asc": "salary_avg ASC",
        "time_desc": "publish_time DESC",
        "time_asc": "publish_time ASC",
    }
    order_by = sort_map.get(sort, "salary_avg DESC")

    total = conn.execute(
        f"SELECT count(*) FROM jobs WHERE {where_clause}", params
    ).fetchone()[0]

    offset = (page - 1) * page_size
    rows = conn.execute(
        f"""SELECT id, title, company_name, city, salary_avg, salary_min, salary_max,
                  salary_months, experience, education, industry, company_size,
                  source, skills, publish_time, source_url
               FROM jobs WHERE {where_clause}
               ORDER BY {order_by} LIMIT ? OFFSET ?""",
        params + [page_size, offset],
    ).fetchall()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
        "jobs": [dict(r) for r in rows],
    }


# ── GET /api/cities — 城市列表+统计 ──

@app.get("/api/cities", tags=["市场统计"])
async def list_cities(min_jobs: int = Query(10, ge=1)):
    """城市列表 — 按岗位数排序，含薪资统计。"""
    conn = get_db()
    rows = conn.execute(
        f"""SELECT city, count(*) as jobs, 
                  ROUND(AVG(salary_avg)) as avg_salary,
                  ROUND(AVG(salary_min)) as avg_min,
                  ROUND(AVG(salary_max)) as avg_max,
                  count(DISTINCT company_name) as companies
           FROM jobs WHERE is_active=1 AND city IS NOT NULL AND city != ''
           GROUP BY city HAVING jobs >= ?
           ORDER BY jobs DESC""",
        (min_jobs,),
    ).fetchall()
    return {"cities": [dict(r) for r in rows], "total": len(rows)}


# ── GET /api/sources — 来源分布+统计 ──

@app.get("/api/sources", tags=["市场统计"])
async def list_sources(city: Optional[str] = None):
    """来源分布 — 各数据源的岗位量和薪资统计。"""
    conn = get_db()
    where = "is_active=1"
    params: list = []
    if city:
        where += " AND city = ?"
        params.append(city)

    rows = conn.execute(
        f"""SELECT source, count(*) as jobs,
                  ROUND(AVG(salary_avg)) as avg_salary,
                  count(DISTINCT company_name) as companies,
                  SUM(CASE WHEN description IS NOT NULL AND length(description) > 50 THEN 1 ELSE 0 END) as has_desc
           FROM jobs WHERE {where}
           GROUP BY source ORDER BY jobs DESC""",
        params,
    ).fetchall()
    return {"sources": [dict(r) for r in rows], "total": len(rows)}


# ── GET /api/trends — 趋势数据(从快照) ──

@app.get("/api/trends", tags=["市场统计"])
async def get_trends(metric: str = "active_jobs", days: int = Query(90, ge=1, le=365)):
    """趋势查询 — 从时序快照中查询指标历史。"""
    from src.analytics.snapshot_engine import SnapshotEngine
    engine = SnapshotEngine(DB_PATH)
    try:
        trend = engine.get_trend(metric=metric, days=days)
        return {"metric": metric, "days": days, "data_points": len(trend), "data": trend}
    except Exception as e:
        logger.error(f"GET /api/trends error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        engine.close()


# ── GET /api/weekly — 周报摘要 ──

@app.get("/api/weekly", tags=["市场统计"])
async def get_weekly_summary(city: str = "成都"):
    """周报摘要 — 当前市场快览 + 本周新增 + 技能热点。"""
    from src.analytics.weekly_report import WeeklyReport
    wr = WeeklyReport(DB_PATH)
    try:
        data = wr.generate(city=city)
        return {
            "generated_at": data["generated_at"],
            "city": city,
            "current": data["current"],
            "new_jobs": data["new_jobs"],
            "hot_skills": data["hot_skills"]["chengdu_top15"][:5],
            "hot_companies": data["hot_companies"][:5],
            "salary_quantiles": data["salary_trend"]["chengdu_quantiles"],
        }
    except Exception as e:
        logger.error(f"GET /api/weekly error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        wr.close()
