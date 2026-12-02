"""求职全流程看板 — 投递漏斗 + 面试复盘 + Offer 对比 + 薪资谈判 整合视图。

P3-1: 把分散在面试准备工坊、投递追踪、Offer 对比器中的数据
整合为一个求职进度全景看板，让用户一眼看到自己在求职漏斗的哪个阶段。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import sqlite3
import json
from datetime import datetime, timedelta


@dataclass
class FunnelStage:
    """漏斗阶段数据。"""
    stage: str           # interested / applied / interviewing / offered / accepted / rejected
    label: str           # 中文标签
    emoji: str           # emoji
    count: int = 0
    jobs: List[Dict] = field(default_factory=list)
    conversion_rate: float = 0  # 从上一阶段的转化率


@dataclass
class JobPipelineItem:
    """求职管线中的单个岗位。"""
    job_id: int
    title: str
    company_name: str
    salary_avg: float
    city: str
    source: str
    status: str          # 投递状态
    tracking_id: int
    applied_date: Optional[str] = None
    interview_dates: List[str] = field(default_factory=list)
    offer_salary: Optional[float] = None
    offer_date: Optional[str] = None
    notes: str = ""
    has_review: bool = False
    review_rating: Optional[float] = None
    review_difficulty: Optional[str] = None
    match_score: Optional[float] = None
    # 岗位信息
    skills: str = ""
    description: str = ""
    publish_time: Optional[str] = None


@dataclass
class PipelineSummary:
    """求职管线汇总。"""
    total_tracked: int = 0
    stages: List[FunnelStage] = field(default_factory=list)
    upcoming_interviews: List[Dict] = field(default_factory=list)
    recent_offers: List[Dict] = field(default_factory=list)
    avg_offer_salary: float = 0
    highest_offer: float = 0
    pipeline_value: float = 0  # 管线期望值 = Σ(Offer概率 × 薪资涨幅)
    weekly_activity: List[Dict] = field(default_factory=list)  # 近7天每日活动
    stale_jobs: List[Dict] = field(default_factory=list)  # 超过7天未更新的感兴趣岗位
    suggestions: List[str] = field(default_factory=list)


class JobPipeline:
    """求职全流程管线。"""

    STAGE_CONFIG = [
        ("interested", "感兴趣", "👀"),
        ("applied", "已投递", "📨"),
        ("interviewing", "面试中", "🎤"),
        ("offered", "已Offer", "🎉"),
        ("accepted", "已接受", "✅"),
        ("rejected", "已拒绝", "❌"),
    ]

    def __init__(self, db_path: str = "data/processed/jobs.db"):
        self.db_path = db_path

    def get_pipeline(self) -> PipelineSummary:
        """获取求职管线全貌。"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row

        # 获取所有追踪岗位
        rows = conn.execute("""
            SELECT t.id as tracking_id, t.job_id, t.status, t.applied_date,
                   t.interview_dates, t.offer_date, t.offer_salary, t.notes,
                   t.created_at, t.updated_at,
                   j.title, j.company_name, j.salary_avg, j.city, j.source,
                   j.skills, j.description, j.publish_time
            FROM application_tracking t
            LEFT JOIN jobs j ON t.job_id = j.id
            ORDER BY t.updated_at DESC
        """).fetchall()

        items = []
        for r in rows:
            interview_dates = []
            if r["interview_dates"]:
                try:
                    interview_dates = json.loads(r["interview_dates"])
                except (json.JSONDecodeError, TypeError):
                    interview_dates = []

            # 查面试复盘
            has_review = False
            review_rating = None
            review_difficulty = None
            try:
                rv = conn.execute(
                    "SELECT rating, difficulty FROM interview_reviews WHERE job_id=? ORDER BY review_date DESC LIMIT 1",
                    (r["job_id"],)
                ).fetchone()
                if rv:
                    has_review = True
                    review_rating = rv["rating"]
                    review_difficulty = rv["difficulty"]
            except sqlite3.OperationalError:
                pass

            items.append(JobPipelineItem(
                job_id=r["job_id"],
                title=r["title"] or "未知岗位",
                company_name=r["company_name"] or "未知公司",
                salary_avg=r["salary_avg"] or 0,
                city=r["city"] or "",
                source=r["source"] or "",
                status=r["status"],
                tracking_id=r["tracking_id"],
                applied_date=r["applied_date"],
                interview_dates=interview_dates,
                offer_salary=r["offer_salary"],
                offer_date=r["offer_date"],
                notes=r["notes"] or "",
                has_review=has_review,
                review_rating=review_rating,
                review_difficulty=review_difficulty,
                skills=r["skills"] or "",
                description=r["description"] or "",
                publish_time=r["publish_time"],
            ))

        # 构建漏斗
        stages = []
        for i, (stage, label, emoji) in enumerate(self.STAGE_CONFIG):
            stage_items = [item for item in items if item.status == stage]
            prev_count = stages[i - 1].count if i > 0 else len(items)
            conv = len(stage_items) / prev_count * 100 if prev_count > 0 else 0

            stage_data = FunnelStage(
                stage=stage, label=label, emoji=emoji,
                count=len(stage_items),
                jobs=[self._item_to_dict(item) for item in stage_items],
                conversion_rate=conv,
            )
            stages.append(stage_data)

        # 即将到来的面试
        upcoming = []
        now = datetime.now()
        for item in items:
            if item.status == "interviewing" and item.interview_dates:
                for d in item.interview_dates:
                    try:
                        dt = datetime.fromisoformat(d.replace("Z", ""))
                        if dt >= now:
                            upcoming.append({
                                "job_id": item.job_id,
                                "title": item.title,
                                "company": item.company_name,
                                "interview_date": d,
                                "days_until": (dt - now).days,
                            })
                    except (ValueError, TypeError):
                        pass
        upcoming.sort(key=lambda x: x["interview_date"])

        # 近期 Offer
        recent_offers = [
            {
                "job_id": item.job_id,
                "title": item.title,
                "company": item.company_name,
                "offer_salary": item.offer_salary or item.salary_avg,
                "offer_date": item.offer_date,
            }
            for item in items if item.status == "offered"
        ]

        # 平均 Offer 薪资
        offer_sals = [o["offer_salary"] for o in recent_offers if o["offer_salary"] and o["offer_salary"] > 0]
        avg_offer = sum(offer_sals) / len(offer_sals) if offer_sals else 0
        highest = max(offer_sals) if offer_sals else 0

        # 近7天活动
        weekly = self._weekly_activity(conn, items)

        # 停滞岗位（感兴趣但超过7天未更新）
        stale = []
        for item in items:
            if item.status == "interested":
                # 用 tracking updated_at 判断
                row = conn.execute("SELECT updated_at FROM application_tracking WHERE id=?", (item.tracking_id,)).fetchone()
                if row and row["updated_at"]:
                    try:
                        updated = datetime.fromisoformat(row["updated_at"].replace("Z", ""))
                        if (now - updated).days > 7:
                            stale.append({
                                "job_id": item.job_id,
                                "title": item.title,
                                "company": item.company_name,
                                "salary": item.salary_avg,
                                "days_stale": (now - updated).days,
                            })
                    except (ValueError, TypeError):
                        pass

        # 建议
        suggestions = self._generate_suggestions(stages, upcoming, recent_offers, stale, items)

        conn.close()

        return PipelineSummary(
            total_tracked=len(items),
            stages=stages,
            upcoming_interviews=upcoming,
            recent_offers=recent_offers,
            avg_offer_salary=avg_offer,
            highest_offer=highest,
            weekly_activity=weekly,
            stale_jobs=stale,
            suggestions=suggestions,
        )

    def _item_to_dict(self, item: JobPipelineItem) -> Dict[str, Any]:
        return {
            "job_id": item.job_id,
            "title": item.title,
            "company_name": item.company_name,
            "salary_avg": item.salary_avg,
            "city": item.city,
            "source": item.source,
            "status": item.status,
            "tracking_id": item.tracking_id,
            "applied_date": item.applied_date,
            "offer_salary": item.offer_salary,
            "has_review": item.has_review,
            "review_rating": item.review_rating,
            "match_score": item.match_score,
        }

    def _weekly_activity(self, conn, items) -> List[Dict]:
        """近7天每日活动统计。"""
        now = datetime.now()
        activity = []
        for i in range(6, -1, -1):
            date = (now - timedelta(days=i)).strftime("%Y-%m-%d")
            next_date = (now - timedelta(days=i - 1)).strftime("%Y-%m-%d")

            count = conn.execute("""
                SELECT COUNT(*) FROM application_tracking
                WHERE date(created_at)=? OR date(updated_at)=?
            """, (date, date)).fetchone()[0]

            activity.append({"date": date, "count": count})

        return activity

    def _generate_suggestions(self, stages, upcoming, offers, stale, items) -> List[str]:
        """生成求职建议。"""
        recs = []

        interested = stages[0].count
        applied = stages[1].count
        interviewing = stages[2].count
        offered = stages[3].count

        # 漏斗健康度
        if interested == 0:
            recs.append("📌 还没有标记感兴趣的岗位，去面试准备工坊发现好岗位吧！")
        elif applied == 0 and interested > 0:
            recs.append(f"📨 你有 {interested} 个感兴趣岗位还没投递，挑一个最匹配的先投！")
        elif interviewing == 0 and applied > 0:
            recs.append(f"🎤 已投递 {applied} 个岗位但还没面试，可以主动跟进进度。")

        # 转化率
        if interested > 0:
            apply_rate = applied / interested * 100
            if apply_rate < 30:
                recs.append(f"📊 投递转化率 {apply_rate:.0f}%（感兴趣→已投递），建议多投递增加机会。")

        if applied > 0 and interviewing == 0:
            recs.append("⏰ 投递后超过 3 天没面试邀请？可以考虑优化简历或扩大投递范围。")

        # 停滞岗位
        if stale:
            recs.append(f"💤 {len(stale)} 个感兴趣岗位已超过 7 天未操作，决定投递或放弃吧。")

        # 即将面试
        if upcoming:
            next_interview = upcoming[0]
            recs.append(f"🎤 下一场面试：{next_interview['company']} - {next_interview['title']}，还有 {next_interview['days_until']} 天，去面试准备工坊复习！")

        # Offer
        if offered > 0:
            recs.append(f"🎉 已有 {offered} 个 Offer！去 Offer 对比器做最终决策。")

        if not recs:
            recs.append("✅ 求职管线运转良好，继续保持！")

        return recs
