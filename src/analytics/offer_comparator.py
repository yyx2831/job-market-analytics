"""Offer 对比与总包计算器 — P2-2 独立模块。

功能：
1. 多 Offer 并排对比（2-3 个）
2. 总包计算器（月薪×月数+股票年化+签字费分摊+福利折现）
3. 谈判脚本生成器（基于岗位+公司+薪资）
4. 市场基准报告

用法：
    from src.analytics.offer_comparator import OfferComparator
    cmp = OfferComparator("data/processed/jobs.db")
    result = cmp.compare_offers([offer1, offer2, offer3], current_salary=13000)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import sqlite3


@dataclass
class OfferPackage:
    """一个完整的 Offer 包。"""

    company_name: str
    job_title: str
    base_monthly: float          # 月薪（K）
    salary_months: int = 14      # 发薪月数
    sign_on_bonus: float = 0     # 签字费（元，一次性）
    stock_annual: float = 0      # 股票/期权年化价值（元/年）
    bonus_estimate: float = 0    # 预估年终奖（元/年）
    benefits_value: float = 0    # 福利折现（元/年，如补充公积金、餐补、住房补贴等）
    city: str = "成都"
    source: str = ""             # 来源标记
    notes: str = ""

    @property
    def annual_cash(self) -> float:
        """年现金收入 = 月薪 × 月数 + 年终奖。"""
        return self.base_monthly * self.salary_months + self.bonus_estimate

    @property
    def annual_total(self) -> float:
        """年总包 = 现金 + 股票年化 + 签字费分摊(按2年) + 福利。"""
        return (
            self.annual_cash
            + self.stock_annual
            + self.sign_on_bonus / 2  # 签字费按 2 年分摊
            + self.benefits_value
        )

    @property
    def monthly_equiv(self) -> float:
        """等效月薪 = 年总包 / 12。"""
        return self.annual_total / 12

    def to_dict(self) -> Dict[str, Any]:
        return {
            "company": self.company_name,
            "title": self.job_title,
            "base_monthly": self.base_monthly,
            "months": self.salary_months,
            "annual_cash": self.annual_cash,
            "stock_annual": self.stock_annual,
            "sign_on": self.sign_on_bonus,
            "bonus": self.bonus_estimate,
            "benefits": self.benefits_value,
            "annual_total": self.annual_total,
            "monthly_equiv": self.monthly_equiv,
            "city": self.city,
        }


@dataclass
class OfferComparison:
    """多 Offer 对比结果。"""

    offers: List[OfferPackage]
    current_salary: float
    best_offer: Optional[OfferPackage] = None
    best_by_metric: Dict[str, int] = field(default_factory=dict)  # metric -> offer index
    comparison_table: List[Dict[str, Any]] = field(default_factory=list)
    winner_analysis: str = ""
    negotiation_scripts: Dict[str, str] = field(default_factory=dict)  # company -> script
    market_benchmark: Dict[str, Any] = field(default_factory=dict)


class OfferComparator:
    """多 Offer 对比器。"""

    def __init__(self, db_path: str = "data/processed/jobs.db"):
        self.db_path = db_path

    def compare_offers(
        self,
        offers: List[OfferPackage],
        current_salary: float = 13000,
    ) -> OfferComparison:
        """对比多个 Offer，输出分析报告。"""
        if not offers:
            return OfferComparison(offers=[], current_salary=current_salary)

        # 找到各维度最优
        metrics = {
            "annual_total": max(range(len(offers)), key=lambda i: offers[i].annual_total),
            "monthly_equiv": max(range(len(offers)), key=lambda i: offers[i].monthly_equiv),
            "base_monthly": max(range(len(offers)), key=lambda i: offers[i].base_monthly),
        }

        # 总包最优
        best_idx = metrics["annual_total"]
        best = offers[best_idx]

        # 对比表
        table = []
        for i, o in enumerate(offers):
            uplift = (o.annual_total - current_salary * 12) / (current_salary * 12) * 100
            table.append({
                "rank": i + 1,
                "company": o.company_name,
                "title": o.job_title,
                "base_monthly": o.base_monthly,
                "months": o.salary_months,
                "annual_cash": o.annual_cash,
                "stock": o.stock_annual,
                "sign_on": o.sign_on_bonus,
                "benefits": o.benefits_value,
                "annual_total": o.annual_total,
                "monthly_equiv": o.monthly_equiv,
                "uplift_pct": uplift,
                "is_best": i == best_idx,
            })
        table.sort(key=lambda x: x["annual_total"], reverse=True)

        # 胜出分析
        winner_parts = []
        winner_parts.append(f"🏆 总包最优：{best.company_name}（¥{best.annual_total:,.0f}/年）")
        if len(offers) >= 2:
            diff = offers[best_idx].annual_total - sorted(o.annual_total for o in offers)[0]
            winner_parts.append(f"年包差距：¥{diff:,.0f}（最高 vs 最低）")
        if best.stock_annual > 0:
            winner_parts.append(f"📈 股票占比：{best.stock_annual / best.annual_total * 100:.0f}%")
        winner_parts.append(
            f"💰 涨幅：+{(best.annual_total - current_salary * 12) / (current_salary * 12) * 100:.0f}% "
            f"（当前 ¥{current_salary * 12:,.0f}/年 → 目标 ¥{best.annual_total:,.0f}/年）"
        )

        # 谈判脚本
        scripts = {}
        for o in offers:
            uplift = (o.annual_total - current_salary * 12) / (current_salary * 12) * 100
            if uplift < 20:
                tone = "涨幅偏低，重点争取股票或签字费"
            elif uplift < 50:
                tone = "涨幅合理，可以争取更高 base 或更多月数"
            else:
                tone = "涨幅不错，重点锁定总包确定性"

            script = self._generate_script(o, current_salary, tone)
            scripts[o.company_name] = script

        # 市场基准
        benchmark = self._market_benchmark(offers[0].city if offers else "成都")

        return OfferComparison(
            offers=offers,
            current_salary=current_salary,
            best_offer=best,
            best_by_metric=metrics,
            comparison_table=table,
            winner_analysis="\n".join(winner_parts),
            negotiation_scripts=scripts,
            market_benchmark=benchmark,
        )

    def _generate_script(self, offer: OfferPackage, current_salary: float, tone: str) -> str:
        """生成个性化谈判脚本。"""
        target_base = int(offer.base_monthly * 1.1)
        target_total = int(offer.annual_total * 1.05)

        lines = [
            f"【{offer.company_name} 谈判建议 — {tone}】",
            "",
            f"当前 Offer：¥{offer.base_monthly:,.0f} × {offer.salary_months}月 = ¥{offer.annual_cash:,.0f}/年",
            f"目标争取：base ¥{target_base:,.0f} 或年包 ¥{target_total:,.0f}",
            "",
            "话术参考：",
            f"1. 「非常感谢这个 offer，我对{offer.company_name}的平台和业务方向非常感兴趣。」",
            f"2. 「目前年包约 ¥{current_salary * 12:,.0f}，希望能在总包上有 {int((offer.annual_total / (current_salary * 12) - 1) * 100 + 10)}% 以上的提升。」",
            f"3. 「除了 base 之外，也想了解股票 vesting schedule 和签字费的可能性。」",
            f"4. 「我手头还有其他机会在比较，希望能在总包竞争力上更有确定性。」",
        ]

        if offer.stock_annual == 0:
            lines.append("5. 「如果 base 调整空间有限，能否在股票/期权方面增加一些？」")
        if offer.sign_on_bonus == 0:
            lines.append("6. 「签字费方面是否还有空间？这会影响我的最终决定。」")

        return "\n".join(lines)

    def _market_benchmark(self, city: str) -> Dict[str, Any]:
        """从数据库获取市场基准。"""
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row

            row = conn.execute("""
                SELECT COUNT(*) as cnt, AVG(salary_avg) as avg_sal,
                       MIN(salary_avg) as min_sal, MAX(salary_avg) as max_sal
                FROM jobs WHERE is_active=1 AND city=? AND salary_avg > 0
            """, (city,)).fetchone()

            # 分位数
            p50_row = conn.execute("""
                SELECT salary_avg FROM jobs
                WHERE is_active=1 AND city=? AND salary_avg > 0
                ORDER BY salary_avg LIMIT 1 OFFSET (
                    SELECT COUNT(*)/2 FROM jobs WHERE is_active=1 AND city=? AND salary_avg > 0
                )
            """, (city, city)).fetchone()

            conn.close()

            return {
                "city": city,
                "sample_size": row["cnt"] if row else 0,
                "avg": row["avg_sal"] if row else 0,
                "min": row["min_sal"] if row else 0,
                "max": row["max_sal"] if row else 0,
                "p50": p50_row["salary_avg"] if p50_row else 0,
            }
        except Exception:
            return {"city": city, "error": "无法获取市场基准"}

    def create_offer_from_job(
        self,
        job_id: int,
        sign_on_bonus: float = 0,
        stock_annual: float = 0,
        benefits_value: float = 0,
    ) -> Optional[OfferPackage]:
        """从数据库岗位创建 Offer 包。"""
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            row = conn.execute("""
                SELECT title, company_name, salary_avg, salary_months, city
                FROM jobs WHERE id=?
            """, (job_id,)).fetchone()
            conn.close()

            if not row:
                return None

            return OfferPackage(
                company_name=row["company_name"] or "未知公司",
                job_title=row["title"] or "未知岗位",
                base_monthly=row["salary_avg"] or 0,
                salary_months=row["salary_months"] or 14,
                sign_on_bonus=sign_on_bonus,
                stock_annual=stock_annual,
                benefits_value=benefits_value,
                city=row["city"] or "成都",
            )
        except Exception:
            return None
