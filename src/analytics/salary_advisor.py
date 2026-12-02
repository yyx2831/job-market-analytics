"""薪资谈判助手 — 基于市场数据的智能化谈薪建议。

能力:
  1. 市场薪资定位 — 输入条件 → 输出 P10-P90 分位数 + 均薪
  2. 谈判建议引擎 — 规则 + 数据 → 具体谈薪策略
  3. Offer 评估 — 输入 offer 薪资 → 输出市场分位 + 评级 + 建议
  4. 竞争力分析 — 你的条件在市场中的位置
  5. 公司薪资基准 — 特定公司的历史薪资参考

用法:
  from src.analytics.salary_advisor import SalaryAdvisor
  advisor = SalaryAdvisor()
  result = advisor.advise(city="成都", experience="3-5年", education="本科",
                          skills=["Python","Docker"], current_offer=16000)
"""

from __future__ import annotations

import sqlite3
import statistics
from pathlib import Path
from typing import Any, Optional

import numpy as np

from src.analytics.salary_predictor import SalaryPredictor


class SalaryAdvisor:
    """薪资谈判助手 — 基于市场数据 + 预测模型给出谈薪建议。"""

    # ── 市场分位评级 ──
    PERCENTILE_GRADES = [
        (10, "D", "远低于市场", "🔴"),
        (25, "C-", "低于市场中位数", "🟠"),
        (40, "C", "略低于市场中位", "🟡"),
        (60, "B", "接近市场中位", "🟡"),
        (75, "B+", "高于市场中位", "🟢"),
        (90, "A", "市场前列", "🟢"),
        (101, "A+", "市场顶尖", "🌟"),
    ]

    def __init__(self, db_path: str | Path = "data/processed/jobs.db",
                 model_path: str | Path = "data/processed/salary_model_v2.pkl"):
        self.db_path = Path(db_path)
        self.model_path = Path(model_path)
        self._predictor: Optional[SalaryPredictor] = None
        self._conn: Optional[sqlite3.Connection] = None

    def _get_predictor(self) -> SalaryPredictor:
        if self._predictor is None:
            self._predictor = SalaryPredictor.load(str(self.model_path))
        return self._predictor

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.row_factory = sqlite3.Row
        return self._conn

    # ═══════════════════════════════════════
    # 核心 API
    # ═══════════════════════════════════════

    def advise(
        self,
        city: str = "成都",
        experience: str = "3-5年",
        education: str = "本科",
        skills: list[str] | None = None,
        company_size: str = "150-500人",
        industry: str = "互联网",
        current_offer: float | None = None,
        current_salary: float | None = None,
        target_company: str | None = None,
    ) -> dict[str, Any]:
        """一键生成完整的薪资谈判建议报告。

        Args:
            city: 目标城市
            experience: 工作经验
            education: 学历
            skills: 技能列表
            company_size: 公司规模
            industry: 行业
            current_offer: 已拿到的 offer 月薪 (可选)
            current_salary: 当前月薪 (可选，用于评估涨幅)
            target_company: 目标公司名 (可选，用于公司基准)

        Returns:
            完整的谈判建议报告 dict
        """
        skills = skills or []

        # 1. 模型预测
        predictor = self._get_predictor()
        prediction = predictor.predict(
            city=city, experience=experience, education=education,
            skills=skills, company_size=company_size, industry=industry,
        )

        # 2. 市场真实数据
        market_data = self._get_market_stats(city, experience, education, skills)

        # 3. 公司基准（如果有）
        company_benchmark = None
        if target_company:
            company_benchmark = self._get_company_benchmark(target_company, city)

        # 4. Offer 评估（如果有）
        offer_eval = None
        if current_offer and current_offer > 0:
            offer_eval = self._evaluate_offer(
                current_offer, prediction, market_data
            )

        # 5. 谈判建议
        negotiation_advice = self._generate_advice(
            prediction, market_data, offer_eval, current_salary, skills, city
        )

        # 6. 竞争力分析
        competitiveness = self._analyze_competitiveness(
            skills, experience, education, city, market_data
        )

        return {
            "input": {
                "city": city,
                "experience": experience,
                "education": education,
                "skills": skills,
                "company_size": company_size,
                "industry": industry,
                "current_offer": current_offer,
                "current_salary": current_salary,
                "target_company": target_company,
            },
            "prediction": prediction,
            "market_data": market_data,
            "company_benchmark": company_benchmark,
            "offer_evaluation": offer_eval,
            "negotiation_advice": negotiation_advice,
            "competitiveness": competitiveness,
        }

    # ═══════════════════════════════════════
    # 市场数据
    # ═══════════════════════════════════════

    def _get_market_stats(
        self, city: str, experience: str, education: str, skills: list[str]
    ) -> dict[str, Any]:
        """从数据库获取真实市场薪资统计。"""
        conn = self._get_conn()

        # 构建查询条件
        conditions = ["is_active=1", "salary_avg > 0", "salary_avg < 100000"]
        params = []

        if city:
            conditions.append("city = ?")
            params.append(city)
        if experience:
            conditions.append("experience = ?")
            params.append(experience)
        if education:
            conditions.append("education = ?")
            params.append(education)

        where = " AND ".join(conditions)

        # 获取薪资列表
        rows = conn.execute(
            f"SELECT salary_avg FROM jobs WHERE {where}", params
        ).fetchall()
        salaries = [r[0] for r in rows if r[0] and r[0] > 0]

        if not salaries:
            # 放宽条件：去掉 education
            conditions2 = conditions[:-1] if education else conditions
            where2 = " AND ".join(conditions2)
            params2 = params[:-1] if education else params
            rows = conn.execute(
                f"SELECT salary_avg FROM jobs WHERE {where2}", params2
            ).fetchall()
            salaries = [r[0] for r in rows if r[0] and r[0] > 0]

        if not salaries:
            # 再放宽：只看城市
            rows = conn.execute(
                f"SELECT salary_avg FROM jobs WHERE is_active=1 AND city=? AND salary_avg > 0 AND salary_avg < 100000",
                (city,)
            ).fetchall()
            salaries = [r[0] for r in rows if r[0] and r[0] > 0]

        if not salaries:
            return {"sample_size": 0}

        salaries_sorted = sorted(salaries)
        n = len(salaries_sorted)

        # 技能匹配的薪资子集
        skill_salaries = []
        if skills:
            for s in skills:
                skill_rows = conn.execute(
                    f"""SELECT salary_avg FROM jobs WHERE {where}
                        AND skills LIKE ? """,
                    params + [f"%{s}%"]
                ).fetchall()
                skill_salaries.extend([r[0] for r in skill_rows if r[0]])

        result = {
            "sample_size": n,
            "avg": round(np.mean(salaries_sorted)),
            "median": round(np.median(salaries_sorted)),
            "p10": round(np.percentile(salaries_sorted, 10)),
            "p25": round(np.percentile(salaries_sorted, 25)),
            "p50": round(np.percentile(salaries_sorted, 50)),
            "p75": round(np.percentile(salaries_sorted, 75)),
            "p90": round(np.percentile(salaries_sorted, 90)),
            "min": salaries_sorted[0],
            "max": salaries_sorted[-1],
            "std": round(np.std(salaries_sorted)),
        }

        if skill_salaries:
            result["skill_matched_sample"] = len(skill_salaries)
            result["skill_matched_avg"] = round(np.mean(skill_salaries))
            result["skill_matched_median"] = round(np.median(skill_salaries))

        return result

    def _get_company_benchmark(self, company: str, city: str) -> dict[str, Any]:
        """获取特定公司的薪资基准。"""
        conn = self._get_conn()
        rows = conn.execute(
            """SELECT salary_avg, title, experience, source
               FROM jobs WHERE is_active=1 AND salary_avg > 0
               AND company_name LIKE ? AND city = ?
               ORDER BY salary_avg DESC""",
            (f"%{company}%", city)
        ).fetchall()

        if not rows:
            # 不限城市
            rows = conn.execute(
                """SELECT salary_avg, title, experience, source
                   FROM jobs WHERE is_active=1 AND salary_avg > 0
                   AND company_name LIKE ?
                   ORDER BY salary_avg DESC""",
                (f"%{company}%",)
            ).fetchall()

        if not rows:
            return {"company": company, "sample_size": 0}

        salaries = [r[0] for r in rows]
        return {
            "company": company,
            "sample_size": len(salaries),
            "avg": round(np.mean(salaries)),
            "median": round(np.median(salaries)),
            "p25": round(np.percentile(salaries, 25)),
            "p75": round(np.percentile(salaries, 75)),
            "min": min(salaries),
            "max": max(salaries),
            "top_positions": [
                {"title": r[1], "salary": r[0], "experience": r[2], "source": r[3]}
                for r in rows[:5]
            ],
            "salary_source": "real" if rows[0][3] in ("51job", "job51", "job51_mobile") else "predicted",
        }

    # ═══════════════════════════════════════
    # Offer 评估
    # ═══════════════════════════════════════

    def _evaluate_offer(
        self, offer_salary: float, prediction: dict, market_data: dict
    ) -> dict[str, Any]:
        """评估一个 offer 在市场中的位置。"""
        p10 = prediction.get("quantiles", {}).get("P10", 0)
        p25 = prediction.get("quantiles", {}).get("P25", 0)
        p50 = prediction.get("quantiles", {}).get("P50", 0)
        p75 = prediction.get("quantiles", {}).get("P75", 0)
        p90 = prediction.get("quantiles", {}).get("P90", 0)

        # 确定分位
        percentile = 50  # 默认
        if offer_salary >= p90:
            percentile = 95
        elif offer_salary >= p75:
            percentile = 80
        elif offer_salary >= p50:
            percentile = 60
        elif offer_salary >= p25:
            percentile = 35
        elif offer_salary >= p10:
            percentile = 15
        else:
            percentile = 5

        # 评级
        grade = "D"
        grade_label = "远低于市场"
        emoji = "🔴"
        for threshold, g, label, e in self.PERCENTILE_GRADES:
            if percentile < threshold:
                grade, grade_label, emoji = g, label, e
                break

        # 与预测值对比
        predicted = prediction.get("prediction", 0)
        diff = offer_salary - predicted
        diff_pct = round(diff / predicted * 100, 1) if predicted > 0 else 0

        # 市场真实数据对比
        market_median = market_data.get("median", 0)
        market_diff = offer_salary - market_median
        market_diff_pct = round(market_diff / market_median * 100, 1) if market_median > 0 else 0

        # 建议
        if percentile >= 80:
            action = "优秀 offer，薪资处于市场前列，建议接受"
            negotiate = "薪资已高于市场 75% 的岗位，可尝试协商签字费/股票/年终奖等额外福利"
        elif percentile >= 60:
            action = "良好 offer，接近市场上位，可以考虑接受"
            negotiate = f"还有谈判空间，建议尝试谈到 ¥{p75:,.0f}（市场 P75）"
        elif percentile >= 35:
            action = "中等 offer，低于市场中位数，建议谈判"
            negotiate = f"建议谈判到 ¥{p50:,.0f}~¥{p75:,.0f}（市场中位到 P75），当前低于预测值 {abs(diff_pct)}%"
        elif percentile >= 15:
            action = "偏低 offer，明显低于市场，强烈建议谈判"
            negotiate = f"至少应谈到 ¥{p25:,.0f}（市场 P25），理想目标是 ¥{p50:,.0f}（中位数）"
        else:
            action = "极低 offer，远低于市场水平，建议谨慎考虑"
            negotiate = f"该 offer 低于市场 P10（¥{p10:,.0f}），建议谈判或寻找其他机会"

        return {
            "offer_salary": offer_salary,
            "offer_salary_k": round(offer_salary / 1000, 1),
            "percentile": percentile,
            "grade": grade,
            "grade_label": grade_label,
            "emoji": emoji,
            "vs_predicted": {
                "diff": diff,
                "diff_pct": diff_pct,
                "direction": "高于" if diff > 0 else "低于",
            },
            "vs_market": {
                "diff": market_diff,
                "diff_pct": market_diff_pct,
                "direction": "高于" if market_diff > 0 else "低于",
            },
            "action": action,
            "negotiate_suggestion": negotiate,
            "benchmark": {
                "P10": p10,
                "P25": p25,
                "P50": p50,
                "P75": p75,
                "P90": p90,
            },
        }

    # ═══════════════════════════════════════
    # 谈判建议
    # ═══════════════════════════════════════

    def _generate_advice(
        self, prediction: dict, market_data: dict,
        offer_eval: dict | None, current_salary: float | None,
        skills: list[str], city: str
    ) -> dict[str, Any]:
        """生成谈判策略建议。"""
        p25 = prediction.get("quantiles", {}).get("P25", 0)
        p50 = prediction.get("quantiles", {}).get("P50", 0)
        p75 = prediction.get("quantiles", {}).get("P75", 0)
        p90 = prediction.get("quantiles", {}).get("P90", 0)
        predicted = prediction.get("prediction", 0)

        # 目标薪资范围
        target_min = max(p50, predicted)
        target_ideal = p75
        target_stretch = p90

        # 如果有当前薪资，计算涨幅建议
        raise_analysis = None
        if current_salary and current_salary > 0:
            raise_pct = round((target_min - current_salary) / current_salary * 100, 1)
            raise_ideal_pct = round((target_ideal - current_salary) / current_salary * 100, 1)
            raise_analysis = {
                "current_salary": current_salary,
                "current_k": round(current_salary / 1000, 1),
                "target_min_raise_pct": raise_pct,
                "ideal_raise_pct": raise_ideal_pct,
                "advice": f"从 ¥{current_salary:,.0f} 涨到 ¥{target_min:,.0f}（+{raise_pct}%）是合理底线，"
                          f"理想是 ¥{target_ideal:,.0f}（+{raise_ideal_pct}%）",
            }

        # 谈判筹码
        leverage_points = []
        if skills:
            # 检查技能的市场稀缺度
            conn = self._get_conn()
            for skill in skills[:5]:
                count = conn.execute(
                    "SELECT count(*) FROM jobs WHERE is_active=1 AND city=? AND skills LIKE ?",
                    (city, f"%{skill}%")
                ).fetchone()[0]
                total = conn.execute(
                    "SELECT count(*) FROM jobs WHERE is_active=1 AND city=?",
                    (city,)
                ).fetchone()[0]
                scarcity = 1 - (count / total) if total > 0 else 0
                if scarcity > 0.8:
                    leverage_points.append(f"「{skill}」技能稀缺（仅 {count} 岗位要求，市场稀缺度 {scarcity*100:.0f}%）")
                elif scarcity > 0.6:
                    leverage_points.append(f"「{skill}」技能较稀缺（{count} 岗位要求，稀缺度 {scarcity*100:.0f}%）")

        if not leverage_points:
            leverage_points.append("强调项目经验和落地能力")
            leverage_points.append("展示对业务的理解和主动性")

        # 谈判话术建议
        scripts = []
        if offer_eval and offer_eval.get("percentile", 50) < 50:
            scripts.append(
                f"「感谢这个 offer，我非常认可贵司的方向。不过基于我对市场的了解，"
                f"同类型岗位在{city}的薪资中位数大约在 ¥{p50:,.0f} 左右，"
                f"希望薪资能调整到 ¥{target_min:,.0f}~¥{target_ideal:,.0f} 的范围。」"
            )
        else:
            scripts.append(
                f"「基于我的技能组合（{', '.join(skills[:3]) if skills else '核心技术栈'}）"
                f"和项目经验，期望薪资在 ¥{target_min:,.0f}~¥{target_ideal:,.0f} 之间。」"
            )

        scripts.append(
            f"「除了月薪，我也想了解年终奖、股票期权、补充公积金等综合包的情况，"
            f"方便我做全面的比较。」"
        )

        # 风险提示
        risks = []
        market_sample = market_data.get("sample_size", 0)
        if market_sample < 30:
            risks.append(f"市场样本量较小（{market_sample} 条），薪资参考可能存在偏差")
        if market_data.get("skill_matched_sample", 0) < 10:
            risks.append("技能匹配样本不足，预测精度可能受限")
        if predicted > 0 and market_data.get("median", 0) > 0:
            model_vs_market = abs(predicted - market_data["median"]) / market_data["median"]
            if model_vs_market > 0.3:
                risks.append(f"模型预测与市场真实中位数差异较大（{model_vs_market*100:.0f}%），建议以市场真实数据为主")

        return {
            "target_range": {
                "floor": p25,
                "reasonable": target_min,
                "ideal": target_ideal,
                "stretch": target_stretch,
            },
            "raise_analysis": raise_analysis,
            "leverage_points": leverage_points,
            "scripts": scripts,
            "risks": risks,
            "summary": (
                f"目标薪资区间 ¥{target_min:,.0f}~¥{target_ideal:,.0f}/月"
                f"（市场 P50~P75），底线 ¥{p25:,.0f}（P25），"
                f"冲刺目标 ¥{target_stretch:,.0f}（P90）"
            ),
        }

    # ═══════════════════════════════════════
    # 竞争力分析
    # ═══════════════════════════════════════

    def _analyze_competitiveness(
        self, skills: list[str], experience: str, education: str,
        city: str, market_data: dict
    ) -> dict[str, Any]:
        """分析求职者的市场竞争力。"""
        conn = self._get_conn()
        total_city = conn.execute(
            "SELECT count(*) FROM jobs WHERE is_active=1 AND city=?", (city,)
        ).fetchone()[0]

        # 技能匹配度
        skill_analysis = []
        for skill in skills[:8]:
            count = conn.execute(
                "SELECT count(*) FROM jobs WHERE is_active=1 AND city=? AND skills LIKE ?",
                (city, f"%{skill}%")
            ).fetchone()[0]
            pct = round(count / total_city * 100, 1) if total_city > 0 else 0
            avg_sal = conn.execute(
                "SELECT ROUND(AVG(salary_avg),0) FROM jobs WHERE is_active=1 AND city=? AND skills LIKE ? AND salary_avg > 0",
                (city, f"%{skill}%")
            ).fetchone()[0]
            skill_analysis.append({
                "skill": skill,
                "demand_count": count,
                "demand_pct": pct,
                "avg_salary": avg_sal or 0,
                "level": "高频" if pct > 20 else "中频" if pct > 10 else "稀缺" if pct > 3 else "极稀缺",
            })

        # 经验竞争力
        exp_count = conn.execute(
            "SELECT count(*) FROM jobs WHERE is_active=1 AND city=? AND experience=?",
            (city, experience)
        ).fetchone()[0]
        exp_pct = round(exp_count / total_city * 100, 1) if total_city > 0 else 0

        # 学历竞争力
        edu_count = conn.execute(
            "SELECT count(*) FROM jobs WHERE is_active=1 AND city=? AND education=?",
            (city, education)
        ).fetchone()[0]
        edu_pct = round(edu_count / total_city * 100, 1) if total_city > 0 else 0

        return {
            "city_total_jobs": total_city,
            "skills": skill_analysis,
            "experience": {
                "level": experience,
                "demand_count": exp_count,
                "demand_pct": exp_pct,
            },
            "education": {
                "level": education,
                "demand_count": edu_count,
                "demand_pct": edu_pct,
            },
        }

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None
