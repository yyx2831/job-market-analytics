"""岗位订阅推送引擎 — 定时扫描新岗位，匹配用户订阅条件，生成推送内容。

支持:
  - 多维度订阅条件（城市/关键词/薪资/技能/经验）
  - 去重（不推送已推送过的岗位）
  - Markdown 格式推送内容
  - JSON 摘要供 cron 使用

用法:
  from src.analytics.job_pusher import JobPusher
  pusher = JobPusher(db_path)
  result = pusher.scan_and_push(subscriptions)
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional


@dataclass
class Subscription:
    """用户订阅条件。"""
    name: str = "默认订阅"
    cities: list[str] = field(default_factory=lambda: ["成都"])
    keywords: list[str] = field(default_factory=list)  # 岗位/公司关键词
    skills: list[str] = field(default_factory=list)    # 技能关键词
    min_salary: int = 0                                # 最低月薪（0=不限）
    max_salary: int = 0                                # 最高月薪（0=不限）
    experience: list[str] = field(default_factory=list)  # 经验要求
    education: list[str] = field(default_factory=list)   # 学历要求
    exclude_keywords: list[str] = field(default_factory=list)  # 排除关键词
    top_n: int = 20                                    # 最多推送条数


# ── 预设订阅 ──────────────────────────────────────────────────────

PRESET_SUBSCRIPTIONS: list[Subscription] = [
    Subscription(
        name="成都高薪岗位",
        cities=["成都"],
        min_salary=15000,
        top_n=15,
    ),
    Subscription(
        name="成都 Python/数据方向",
        cities=["成都"],
        keywords=["Python", "数据", "后端", "全栈", "AI", "算法", "机器学习"],
        min_salary=10000,
        top_n=20,
    ),
    Subscription(
        name="成都初级友好",
        cities=["成都"],
        experience=["1年及以上", "1-3年", "无需经验", "经验不限", "应届毕业生"],
        min_salary=8000,
        top_n=15,
    ),
]


class JobPusher:
    """岗位推送引擎。"""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.state_file = self.db_path.parent / "push_state.json"
        self._load_state()

    # ── 状态管理（去重） ────────────────────────────────────────

    def _load_state(self) -> None:
        """加载已推送状态。"""
        if self.state_file.exists():
            self._pushed: set[int] = set(json.loads(self.state_file.read_text(encoding="utf-8", errors="replace")).get("pushed_ids", []))
        else:
            self._pushed = set()

    def _save_state(self) -> None:
        """保存已推送状态。"""
        # 只保留最近 5000 条，防止无限增长
        pushed_list = sorted(self._pushed)[-5000:]
        self.state_file.write_text(json.dumps({"pushed_ids": pushed_list}, ensure_ascii=False))

    # ── 核心逻辑 ────────────────────────────────────────────────

    def scan_new_jobs(self, sub: Subscription, hours: int = 24) -> list[dict[str, Any]]:
        """扫描指定时间窗口内的新岗位，匹配订阅条件。

        Args:
            sub: 订阅条件
            hours: 回溯小时数（默认 24h）

        Returns:
            匹配的岗位列表（按薪资降序）
        """
        if not self.db_path.exists():
            return []

        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row

        since = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")

        clauses = ["is_active=1", "crawl_time >= ?"]
        params: list[Any] = [since]

        # 城市过滤
        if sub.cities:
            placeholders = ",".join("?" * len(sub.cities))
            clauses.append(f"city IN ({placeholders})")
            params.extend(sub.cities)

        # 薪资过滤
        if sub.min_salary > 0:
            clauses.append("(salary_avg >= ? OR salary_avg IS NULL)")
            params.append(sub.min_salary)

        if sub.max_salary > 0:
            clauses.append("(salary_avg <= ? OR salary_avg IS NULL)")
            params.append(sub.max_salary)

        # 经验过滤
        if sub.experience:
            exp_clauses = []
            for exp in sub.experience:
                exp_clauses.append("experience LIKE ?")
                params.append(f"%{exp}%")
            clauses.append(f"({' OR '.join(exp_clauses)})")

        # 学历过滤
        if sub.education:
            edu_clauses = []
            for edu in sub.education:
                edu_clauses.append("education LIKE ?")
                params.append(f"%{edu}%")
            clauses.append(f"({' OR '.join(edu_clauses)})")

        sql = f"""
            SELECT id, source, title, company_name, city, district,
                   salary_text, salary_avg, salary_min, salary_max, salary_months,
                   experience, education, industry, company_size,
                   skills, source_url, publish_time, crawl_time
            FROM jobs
            WHERE {' AND '.join(clauses)}
            ORDER BY COALESCE(salary_avg, 0) DESC, crawl_time DESC
            LIMIT ?
        """
        params.append(sub.top_n * 3)  # 多取一些，后面再做关键词过滤

        rows = conn.execute(sql, params).fetchall()
        conn.close()

        # 转为 dict 列表
        jobs = [dict(r) for r in rows]

        # 关键词过滤（在 Python 层做，更灵活）
        filtered = []
        for job in jobs:
            title = (job.get("title") or "").lower()
            company = (job.get("company_name") or "").lower()
            industry = (job.get("industry") or "").lower()
            skills_str = (job.get("skills") or "").lower()

            # 排除关键词
            excluded = False
            for ek in sub.exclude_keywords:
                ek_lower = ek.lower()
                if ek_lower in title or ek_lower in company:
                    excluded = True
                    break
            if excluded:
                continue

            # 关键词匹配（至少匹配一个）
            if sub.keywords:
                matched = False
                for kw in sub.keywords:
                    kw_lower = kw.lower()
                    if kw_lower in title or kw_lower in company or kw_lower in industry:
                        matched = True
                        break
                if not matched:
                    continue

            # 技能匹配（至少匹配一个）
            if sub.skills:
                matched = False
                for sk in sub.skills:
                    if sk.lower() in skills_str:
                        matched = True
                        break
                if not matched:
                    continue

            # 解析技能列表
            try:
                job["skills_list"] = json.loads(job.get("skills") or "[]")
            except (json.JSONDecodeError, TypeError):
                job["skills_list"] = [
                    s.strip() for s in (job.get("skills") or "").split(",") if s.strip()
                ]

            filtered.append(job)

        # 去除已推送的
        new_jobs = [j for j in filtered if j["id"] not in self._pushed]
        return new_jobs[:sub.top_n]

    # ── 推送内容生成 ────────────────────────────────────────────

    @staticmethod
    def format_push(sub: Subscription, jobs: list[dict[str, Any]]) -> str:
        """生成 Markdown 格式的推送内容。"""
        if not jobs:
            return f"📋 **{sub.name}**：今日暂无匹配新岗位"

        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        lines = [
            f"📋 **{sub.name}** — {len(jobs)} 条新岗位",
            f"🕐 扫描时间：{now}",
            "",
        ]

        for i, job in enumerate(jobs, 1):
            # 薪资显示
            salary = job.get("salary_text") or ""
            if not salary and job.get("salary_avg"):
                salary = f"¥{job['salary_avg']/1000:.0f}K/月"

            # 技能显示（最多 5 个）
            skills = job.get("skills_list", [])[:5]
            skills_str = " · ".join(skills) if skills else "未标注"

            # 地区
            district = job.get("district") or ""
            location = f"{job.get('city', '')} {district}".strip()

            lines.append(f"**{i}. {job.get('title', '未知岗位')}**")
            lines.append(f"   🏢 {job.get('company_name', '未知公司')} · {job.get('company_size', '')}")
            lines.append(f"   💰 {salary or '薪资未公开'}")
            lines.append(f"   📍 {location}")
            lines.append(f"   📋 {job.get('experience', '不限')} · {job.get('education', '不限')} · {job.get('industry', '')}")
            lines.append(f"   🛠️ {skills_str}")

            if job.get("source_url"):
                lines.append(f"   🔗 [查看详情]({job['source_url']})")

            lines.append("")

        return "\n".join(lines)

    # ── 执行扫描 + 推送 ─────────────────────────────────────────

    def scan_and_push(
        self,
        subscriptions: list[Subscription],
        hours: int = 24,
    ) -> dict[str, Any]:
        """扫描所有订阅，返回推送结果。

        Returns:
            {
                "subscriptions": [{"name", "new_count", "content"}],
                "total_new": int,
                "pushed_ids": [int],
            }
        """
        results = []
        total_new = 0
        all_pushed_ids: list[int] = []

        for sub in subscriptions:
            jobs = self.scan_new_jobs(sub, hours=hours)
            content = self.format_push(sub, jobs)

            results.append({
                "name": sub.name,
                "new_count": len(jobs),
                "content": content,
                "job_ids": [j["id"] for j in jobs],
            })

            total_new += len(jobs)
            all_pushed_ids.extend(j["id"] for j in jobs)

        # 更新已推送状态
        for jid in all_pushed_ids:
            self._pushed.add(jid)
        self._save_state()

        return {
            "subscriptions": results,
            "total_new": total_new,
            "pushed_ids": all_pushed_ids,
            "timestamp": datetime.now().isoformat(),
        }


def run_push_scan(
    db_path: str | Path,
    hours: int = 24,
    use_presets: bool = True,
    custom_subs: list[Subscription] | None = None,
) -> dict[str, Any]:
    """便捷函数：执行一次推送扫描。

    Args:
        db_path: 数据库路径
        hours: 回溯小时数
        use_presets: 是否使用预设订阅
        custom_subs: 自定义订阅列表

    Returns:
        推送结果字典
    """
    subs = custom_subs or (PRESET_SUBSCRIPTIONS if use_presets else [])
    pusher = JobPusher(db_path)
    return pusher.scan_and_push(subs, hours=hours)


if __name__ == "__main__":
    # 测试运行
    import sys
    from pathlib import Path

    ROOT = Path(__file__).resolve().parents[2]
    db = ROOT / "data" / "processed" / "jobs.db"

    result = run_push_scan(db, hours=24)
    print(f"\n总新增匹配: {result['total_new']} 条")
    for sub_result in result["subscriptions"]:
        print(f"\n{'='*50}")
        print(f"📋 {sub_result['name']}: {sub_result['new_count']} 条")
        print(sub_result["content"][:500])
