"""岗位发现引擎 — 从全量岗位中筛选、评分、排序，帮用户找到最值得准备的岗位。

Phase 1 功能：
1. is_web_frontend() — 岗位清洗器，剔除 IC/硬件/后端
2. rank_jobs_for_user() — 5维评分智能推荐排序
3. job_profile_card() — 岗位画像卡数据
4. salary_transparency() — 薪资透视（真实/预测/混合标注 + 市场分位）
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from dataclasses import dataclass


# ══════════════════════════════════════════════════════════════
# 1. 岗位清洗器
# ══════════════════════════════════════════════════════════════

# IC/芯片/硬件黑名单关键词（标题或描述中出现即排除）
IC_HARDWARE_KEYWORDS: List[str] = [
    "IC", "芯片", "半导体", "FPGA", "Verilog", "RTL",
    "数字前端", "数字IC", "模拟IC", "IC前端",
    "芯片设计", "电路设计", "硬件", "PCB", "嵌入式",
    "光刻", "流片", "tapeout", "synopsys", "cadence",
    "ic数字", "PMIC", "DPU", "SSD芯片",  # Phase 2 补漏
    "SOC前端", "SOC", "soc前端",  # Phase 3: SOC 前端设计
]

# IC 强信号关键词（JD 内容中出现 ≥2 个即判定 IC 岗位，不可被 Web 词豁免）
IC_STRONG_SIGNALS: List[str] = [
    "RTL", "SoC", "前端设计", "后端设计", "综合", "时序分析",
    "集成电路", "晶圆", "EDA", "验证工程师", "DFT",
    "tapeout", "流片", "工艺节点", "功耗分析", "面积优化",
    "PE核", "AI加速", "物理设计",
]

# 后端/非前端黑名单关键词（仅标题匹配）
BACKEND_KEYWORDS: List[str] = [
    "后端", "backend", "Backend", "服务端", "server开发",
    "Java后端", "Python后端", "Go后端",
    "asp.net", ".net core", "C#",  # Phase 2: .NET 后端
    "Web3后端",  # Phase 2 补漏
]

# 全栈/泛Web — 不排除但降权标记（用户有后端加分项，全栈岗位是优势）
FULLSTACK_KEYWORDS_FOR_TAG: List[str] = [
    "全栈", "fullstack", "full-stack",
    "WEB研发", "Web研发",
]

# Web 前端白名单关键词（标题至少命中一个）
WEB_FE_KEYWORDS: List[str] = [
    "前端", "frontend", "Frontend", "Web开发", "web前端",
    "HTML", "CSS", "JavaScript", "JS开发",
    "React", "Vue", "Angular",
    "TypeScript", "TS开发",
    "Web前端", "WEB前端", "web开发",
]

# 实习/兼职排除关键词
EXCLUDE_KEYWORDS: List[str] = [
    "实习", "兼职", "intern", "初级web前端/实习",  # Phase 2 补漏
]

# 51job 占位符 JD（采集默认值，不是真实 JD）
PLACEHOLDER_JDS: List[str] = [
    "负责 Web 前端开发，参与组件库建设和性能优化，熟悉 React/Vue 技术栈，有 TypeScript 项目经验。",
    "计算机软件相关专业本科以上学历，熟悉web前端开发技术，了解qt界面开发，工作规范积极，学习能力强。",
]


def is_web_frontend(title: str, description: str = "") -> bool:
    """精准识别 Web 前端岗位，排除 IC/硬件/后端/实习/全栈。

    Args:
        title: 岗位标题
        description: JD 描述（可选，用于辅助判断）

    Returns:
        True = 是 Web 前端岗位
    """
    if not title:
        return False

    title_lower = title.lower()
    desc = description or ""
    desc_lower = desc.lower()

    # 排除：IC/芯片/硬件
    # 先检查 JD 内容中的 IC 强信号（不可豁免）
    ic_strong_count = sum(1 for kw in IC_STRONG_SIGNALS if kw.lower() in desc_lower)
    if ic_strong_count >= 2:
        return False

    for kw in IC_HARDWARE_KEYWORDS:
        if kw.lower() in title_lower or kw.lower() in desc_lower:
            # 但如果标题同时有"前端"且描述主要是 Web 技术，可能是误判
            web_score = sum(1 for w in ["React", "Vue", "JavaScript", "CSS", "HTML", "webpack"]
                          if w.lower() in desc_lower)
            if web_score >= 3 and ic_strong_count == 0:
                continue  # 描述足够 Web 且无 IC 强信号，不排除
            return False

    # 排除：后端
    for kw in BACKEND_KEYWORDS:
        if kw.lower() in title_lower:
            return False

    # 排除：实习/兼职
    for kw in EXCLUDE_KEYWORDS:
        if kw in title or kw.lower() in title_lower:
            return False

    # 必须命中：Web 前端白名单
    for kw in WEB_FE_KEYWORDS:
        if kw in title or kw.lower() in title_lower:
            return True

    return False


def is_placeholder_jd(description: str) -> bool:
    """检测 JD 是否为 51job 采集占位符（非真实 JD）。

    Phase 2.2: 识别14条占位符JD，避免误导用户以为有JD可分析。
    Phase 3: 扩展识别 None/空描述，统一标记为占位符。
    """
    if not description or not description.strip():
        return True
    desc = description.strip()
    for placeholder in PLACEHOLDER_JDS:
        if desc == placeholder:
            return True
    # 通用模式：50-70字 + 包含特定关键词组合
    if 45 <= len(desc) <= 80 and "React/Vue" in desc and "TypeScript" in desc:
        return True
    return False


# ══════════════════════════════════════════════════════════════
# 2. 智能推荐排序
# ══════════════════════════════════════════════════════════════

@dataclass
class JobScore:
    """岗位评分结果。"""
    job_id: int
    title: str
    company_name: str
    salary_avg: float
    # 5 维度分数
    skill_match: float       # 0-1, 技能匹配度
    salary_uplift: float     # 0-1, 薪资提升幅度
    growth_potential: float  # 0-1, 成长潜力
    accessibility: float     # 0-1, 可达性（经验+学历匹配）
    data_quality: float      # 0-1, 数据质量
    # 加权总分
    total_score: float       # 0-100
    # 附加信息
    matched_skills: List[str]
    missing_skills: List[str]
    salary_source: str       # "real" | "predicted" | "unknown"
    jd_completeness: float   # 0-1, JD 完整度
    is_big_tech: bool
    has_ai_component: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "title": self.title,
            "company_name": self.company_name,
            "salary_avg": self.salary_avg,
            "skill_match": f"{self.skill_match:.0%}",
            "salary_uplift": f"{self.salary_uplift:.0%}",
            "growth_potential": f"{self.growth_potential:.0%}",
            "accessibility": f"{self.accessibility:.0%}",
            "data_quality": f"{self.data_quality:.0%}",
            "total_score": round(self.total_score, 1),
            "matched_skills": self.matched_skills,
            "missing_skills": self.missing_skills,
            "salary_source": self.salary_source,
            "jd_completeness": f"{self.jd_completeness:.0%}",
            "is_big_tech": self.is_big_tech,
            "has_ai_component": self.has_ai_component,
        }


# 大厂名单
BIG_TECH_COMPANIES: Set[str] = {
    "字节跳动", "bytedance", "抖音", "今日头条",
    "阿里巴巴", "alibaba", "蚂蚁集团",
    "腾讯", "tencent", "微信",
    "美团", "meituan",
    "小米", "xiaomi", "红米",
    "网易", "netease",
    "百度", "baidu",
    "华为", "huawei",
    "京东", "jd.com",
    "拼多多", "pdd",
    "滴滴", "didi",
    "宇信科技",
}

# AI/全栈/架构 关键词
AI_KEYWORDS: List[str] = [
    "AI", "人工智能", "机器学习", "深度学习", "大模型",
    "LLM", "GPT", "智能化", "算法",
]
FULLSTACK_KEYWORDS: List[str] = [
    "全栈", "fullstack", "full-stack", "Node.js", "Node",
    "BFF", "Serverless", "后端",
]
ARCHITECT_KEYWORDS: List[str] = [
    "架构", "architect", "高级", "资深", "专家", "技术专家",
]


def rank_jobs_for_user(
    jobs: List[Dict[str, Any]],
    user_skills: List[str],
    user_bonus_skills: List[str],
    user_experience: str = "5-6年",
    user_education: str = "本科",
    current_salary: float = 13000,
    city: str = "成都",
) -> List[JobScore]:
    """对岗位列表按用户画像进行 5 维度评分排序。

    Returns:
        按 total_score 降序排列的 JobScore 列表
    """
    user_all_skills = set(s.lower() for s in user_skills + user_bonus_skills)

    # 经验档位映射为数值
    exp_map = {
        "经验不限": 0, "1年以下": 0.5, "1年以上": 1, "1-3年": 2,
        "1-3 年": 2, "2-5年": 3, "3-5年": 4, "3-5 年": 4,
        "4年以上": 4.5, "5-10年": 7, "5年以上": 7,
        "6年以上": 6.5, "8年以上": 8, "10年以上": 10,
        "1-5年": 3, "2-4年": 3, "1-2年": 1.5,
    }
    user_exp_years = 5.5  # 默认 5-6年

    results: List[JobScore] = []

    for job in jobs:
        title = job.get("title", "")
        company = job.get("company_name", "")
        salary_avg = job.get("salary_avg", 0) or 0
        job_exp = job.get("experience", "") or "经验不限"
        job_edu = job.get("education", "") or ""
        desc = job.get("description", "") or ""
        skills_str = job.get("skills", "") or ""
        source = job.get("source", "") or ""
        company_size = job.get("company_size", "") or ""
        financing = job.get("financing_stage", "") or ""
        is_predicted = job.get("salary_predicted", False)

        # ── 维度 1: 技能匹配 (30%) ──
        job_skills = _parse_skills(skills_str)
        if not job_skills:
            # 从标题和描述推断
            job_skills = _infer_skills_from_text(title + " " + desc)

        matched = [s for s in job_skills if s.lower() in user_all_skills]
        missing = [s for s in job_skills if s.lower() not in user_all_skills]
        skill_match = len(matched) / len(job_skills) if job_skills else 0.3

        # ── 维度 2: 薪资提升 (25%) ──
        if salary_avg > 0 and current_salary > 0:
            uplift = (salary_avg - current_salary) / current_salary
            uplift = max(0, min(1.0, uplift))  # 封顶 100%
        else:
            uplift = 0.3  # 无薪资数据给中等分

        # ── 维度 3: 成长潜力 (20%) ──
        growth = 0.0
        company_lower = company.lower()
        is_big_tech = any(bt in company_lower for bt in BIG_TECH_COMPANIES)
        has_ai = any(kw.lower() in (title + desc).lower() for kw in AI_KEYWORDS)
        has_fullstack = any(kw.lower() in (title + desc).lower() for kw in FULLSTACK_KEYWORDS)
        has_architect = any(kw.lower() in title.lower() for kw in ARCHITECT_KEYWORDS)

        if is_big_tech:
            growth += 0.4
        if has_ai:
            growth += 0.3
        if has_fullstack:
            growth += 0.15
        if has_architect:
            growth += 0.15
        growth = min(1.0, growth)
        if growth == 0:
            growth = 0.2  # 基础分

        # ── 维度 4: 可达性 (15%) ──
        job_exp_val = exp_map.get(job_exp, 0)
        if job_exp_val == 0:
            exp_match = 0.8  # 经验不限，大部分人可投
        elif abs(job_exp_val - user_exp_years) <= 2:
            exp_match = 1.0
        elif abs(job_exp_val - user_exp_years) <= 3:
            exp_match = 0.6
        else:
            exp_match = 0.2

        edu_match = 1.0
        if "硕士" in job_edu and "硕士" not in user_education:
            edu_match = 0.4
        elif "博士" in job_edu:
            edu_match = 0.1
        elif "大专" in job_edu or "中专" in job_edu:
            edu_match = 1.0  # 本科满足大专要求

        accessibility = (exp_match * 0.6 + edu_match * 0.4)

        # ── 维度 5: 数据质量 (20%，提升权重惩罚无JD岗位) ──
        quality = 0.0
        # 薪资来源
        if salary_avg > 0 and not is_predicted:
            salary_source = "real"
            quality += 0.25
        elif salary_avg > 0 and is_predicted:
            salary_source = "predicted"
            quality += 0.12
        else:
            salary_source = "unknown"
            quality += 0.0

        # JD 完整度（关键加分项）
        jd_len = len(desc)
        if jd_len > 500:
            quality += 0.35
        elif jd_len > 200:
            quality += 0.25
        elif jd_len > 50:
            quality += 0.15
        else:
            quality += 0.0  # 无 JD 不加分

        # 公司信息
        if company_size:
            quality += 0.15
        if financing:
            quality += 0.1
        if company:
            quality += 0.15

        quality = min(1.0, quality)
        jd_completeness = min(1.0, jd_len / 500) if jd_len > 0 else 0

        # ── 加权总分（质量权重 20%→25%，无 JD 硬惩罚） ──
        total = (
            skill_match * 25
            + uplift * 20
            + growth * 15
            + accessibility * 15
            + quality * 25
        )
        # 无 JD 硬惩罚：总分 -10
        if jd_len < 50:
            total -= 10

        results.append(JobScore(
            job_id=job.get("id", 0),
            title=title,
            company_name=company,
            salary_avg=salary_avg,
            skill_match=skill_match,
            salary_uplift=uplift,
            growth_potential=growth,
            accessibility=accessibility,
            data_quality=quality,
            total_score=total,
            matched_skills=matched,
            missing_skills=missing,
            salary_source=salary_source,
            jd_completeness=jd_completeness,
            is_big_tech=is_big_tech,
            has_ai_component=has_ai,
        ))

    # 按总分降序
    results.sort(key=lambda x: x.total_score, reverse=True)
    return results


# ══════════════════════════════════════════════════════════════
# 3. 薪资透视
# ══════════════════════════════════════════════════════════════

@dataclass
class SalaryInsight:
    """薪资透视结果。"""
    salary_avg: float
    salary_text: str
    source: str           # "real" | "predicted" | "unknown"
    source_label: str     # "🟢 真实" | "🟡 预测" | "🔴 未知"
    percentile: Optional[int]   # 在市场中的分位 P10-P90
    market_p10: Optional[float]
    market_p50: Optional[float]
    market_p90: Optional[float]
    company_history_avg: Optional[float]  # 同公司历史均薪
    advice: str           # 谈薪建议


def salary_transparency(
    job: Dict[str, Any],
    all_jobs: List[Dict[str, Any]],
    city: str = "成都",
) -> SalaryInsight:
    """分析单个岗位的薪资透明度。

    Args:
        job: 目标岗位
        all_jobs: 同城市同类型岗位列表（用于计算分位）
        city: 城市
    """
    salary_avg = job.get("salary_avg", 0) or 0
    salary_text = job.get("salary_text", "") or ""
    is_predicted = job.get("salary_predicted", False)
    company = job.get("company_name", "") or ""

    # 薪资来源
    if salary_avg > 0 and not is_predicted:
        source = "real"
        source_label = "🟢 真实"
    elif salary_avg > 0 and is_predicted:
        source = "predicted"
        source_label = "🟡 预测"
    else:
        source = "unknown"
        source_label = "🔴 未知"

    # 市场分位
    salaries = sorted([j.get("salary_avg", 0) or 0 for j in all_jobs if j.get("salary_avg", 0) > 0])
    market_p10 = salaries[len(salaries) // 10] if salaries else None
    market_p50 = salaries[len(salaries) // 2] if salaries else None
    market_p90 = salaries[len(salaries) * 9 // 10] if salaries else None

    percentile = None
    if salary_avg > 0 and salaries:
        below = sum(1 for s in salaries if s <= salary_avg)
        percentile = int(below / len(salaries) * 100)

    # 同公司历史薪资
    company_jobs = [j for j in all_jobs if j.get("company_name") == company and j.get("salary_avg", 0) > 0]
    company_history_avg = sum(j["salary_avg"] for j in company_jobs) / len(company_jobs) if company_jobs else None

    # 谈薪建议
    if salary_avg > 0 and market_p50:
        if salary_avg >= market_p90:
            advice = f"处于市场 P90+（高于90%同类岗位），薪资有竞争力，可大胆谈"
        elif salary_avg >= market_p50:
            advice = f"处于市场 P50-P90，合理区间，争取接近 P90 ¥{market_p90:.0f}"
        else:
            advice = f"低于市场中位数 ¥{market_p50:.0f}，可谈空间有限，重点看成长性"
    else:
        advice = "薪资数据不足，建议面试后再了解"

    return SalaryInsight(
        salary_avg=salary_avg,
        salary_text=salary_text,
        source=source,
        source_label=source_label,
        percentile=percentile,
        market_p10=market_p10,
        market_p50=market_p50,
        market_p90=market_p90,
        company_history_avg=company_history_avg,
        advice=advice,
    )


# ══════════════════════════════════════════════════════════════
# 4. 岗位画像卡
# ══════════════════════════════════════════════════════════════

def job_profile_card(
    job: Dict[str, Any],
    score: Optional[JobScore] = None,
    salary_info: Optional[SalaryInsight] = None,
) -> Dict[str, Any]:
    """生成岗位画像卡数据（用于 UI 展示）。

    Returns:
        画像卡数据字典
    """
    title = job.get("title", "")
    company = job.get("company_name", "")
    salary_text = job.get("salary_text", "") or ""
    salary_avg = job.get("salary_avg", 0) or 0
    experience = job.get("experience", "") or "经验不限"
    education = job.get("education", "") or "学历不限"
    district = job.get("district", "") or ""
    source = job.get("source", "") or ""
    desc = job.get("description", "") or ""
    skills_str = job.get("skills", "") or ""
    company_size = job.get("company_size", "") or ""
    financing = job.get("financing_stage", "") or ""
    industry = job.get("industry", "") or ""

    # JD 完整度
    jd_len = len(desc)
    if jd_len > 1000:
        jd_label = f"深度({jd_len}字)"
    elif jd_len > 500:
        jd_label = f"详细({jd_len}字)"
    elif jd_len > 200:
        jd_label = f"中等({jd_len}字)"
    elif jd_len > 20:
        jd_label = f"简短({jd_len}字)"
    else:
        jd_label = "无JD"

    # 核心技能
    core_skills = _parse_skills(skills_str)
    if not core_skills:
        core_skills = _infer_skills_from_text(title + " " + desc)

    # 大厂标识
    company_lower = company.lower()
    is_big_tech = any(bt in company_lower for bt in BIG_TECH_COMPANIES)

    # 公司标签
    company_tags = []
    if is_big_tech:
        company_tags.append("大厂")
    if "上市" in financing or "已上市" in financing:
        company_tags.append("已上市")
    if company_size:
        company_tags.append(company_size)
    if industry:
        company_tags.append(industry)

    # AI 标识
    has_ai = any(kw.lower() in (title + desc).lower() for kw in AI_KEYWORDS)

    # 画像卡数据
    card = {
        "title": title,
        "company": company,
        "salary_text": salary_text or (f"¥{salary_avg:,.0f}" if salary_avg else "薪资未知"),
        "salary_avg": salary_avg,
        "experience": experience,
        "education": education,
        "district": district,
        "source": source,
        "jd_label": jd_label,
        "jd_len": jd_len,
        "core_skills": core_skills[:8],
        "is_big_tech": is_big_tech,
        "has_ai": has_ai,
        "company_tags": company_tags,
        "company_size": company_size,
        "financing": financing,
        "industry": industry,
    }

    # 附加评分信息
    if score:
        card["match_score"] = score.total_score
        card["match_pct"] = f"{score.skill_match:.0%}"
        card["matched_skills"] = score.matched_skills
        card["missing_skills"] = score.missing_skills
        card["is_big_tech"] = score.is_big_tech
        card["has_ai"] = score.has_ai_component

    # 附加薪资信息
    if salary_info:
        card["salary_source_label"] = salary_info.source_label
        card["salary_percentile"] = f"P{salary_info.percentile}" if salary_info.percentile else "-"
        card["market_p50"] = salary_info.market_p50
        card["market_p90"] = salary_info.market_p90
        card["company_history_avg"] = salary_info.company_history_avg
        card["salary_advice"] = salary_info.advice

    return card


# ══════════════════════════════════════════════════════════════
# 5. 岗位发现引擎主类
# ══════════════════════════════════════════════════════════════

class JobDiscovery:
    """岗位发现引擎 — 从数据库中筛选、评分、排序岗位。"""

    def __init__(self, db_path: str | Path = "data/processed/jobs.db"):
        self.db_path = Path(db_path)

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def discover_jobs(
        self,
        keyword: str = "",
        city: str = "成都",
        user_skills: Optional[List[str]] = None,
        user_bonus_skills: Optional[List[str]] = None,
        user_experience: str = "5-6年",
        user_education: str = "本科",
        current_salary: float = 13000,
        apply_clean_filter: bool = True,
    ) -> Tuple[List[JobScore], List[Dict[str, Any]]]:
        """发现岗位 → 清洗 → 评分 → 排序。

        Returns:
            (scores: 排序后的评分列表, jobs_raw: 原始岗位数据列表)
        """
        conn = self._get_conn()
        c = conn.cursor()

        # 构建查询
        if keyword:
            rows = c.execute("""
                SELECT id, title, company_name, salary_text, salary_avg,
                       salary_min, salary_max, salary_months, salary_predicted,
                       experience, education, district, city, source,
                       description, skills, company_size, financing_stage,
                       industry, publish_time, crawl_time,
                       LENGTH(description) as desc_len
                FROM jobs WHERE is_active=1 AND city=?
                  AND (title LIKE ? OR company_name LIKE ?)
                ORDER BY salary_avg DESC
            """, (city, f"%{keyword}%", f"%{keyword}%")).fetchall()
        else:
            # 无关键词：用前端关键词搜索
            kw_list = ["前端", "web", "Frontend", "Web前端"]
            conditions = " OR ".join(["title LIKE ?" for _ in kw_list])
            params = [city] + [f"%{kw}%" for kw in kw_list]
            rows = c.execute(f"""
                SELECT id, title, company_name, salary_text, salary_avg,
                       salary_min, salary_max, salary_months, salary_predicted,
                       experience, education, district, city, source,
                       description, skills, company_size, financing_stage,
                       industry, publish_time, crawl_time,
                       LENGTH(description) as desc_len
                FROM jobs WHERE is_active=1 AND city=?
                  AND ({conditions})
                ORDER BY salary_avg DESC
            """, params).fetchall()
        conn.close()

        # 转为 dict 列表
        jobs_raw = [dict(r) for r in rows]

        # 清洗：过滤非 Web 前端
        if apply_clean_filter:
            jobs_raw = [j for j in jobs_raw if is_web_frontend(j["title"], j.get("description", ""))]

        # 评分排序
        scores = rank_jobs_for_user(
            jobs=jobs_raw,
            user_skills=user_skills or ["JavaScript", "TypeScript", "React", "Vue", "HTML/CSS"],
            user_bonus_skills=user_bonus_skills or ["Java", "Python", "深度学习"],
            user_experience=user_experience,
            user_education=user_education,
            current_salary=current_salary,
            city=city,
        )

        # 按 scores 顺序重排 jobs_raw，确保索引一致
        job_by_id = {j["id"]: j for j in jobs_raw}
        jobs_raw_sorted = [job_by_id[s.job_id] for s in scores if s.job_id in job_by_id]

        return scores, jobs_raw_sorted

    def get_job_detail(self, job_id: int) -> Optional[Dict[str, Any]]:
        """获取单个岗位的完整信息。"""
        conn = self._get_conn()
        c = conn.cursor()
        row = c.execute("""
            SELECT id, title, company_name, salary_text, salary_avg,
                   salary_min, salary_max, salary_months, salary_predicted,
                   experience, education, district, city, source,
                   description, skills, company_size, financing_stage,
                   industry, publish_time, crawl_time
            FROM jobs WHERE id=?
        """, (job_id,)).fetchone()
        conn.close()
        return dict(row) if row else None

    def market_overview(self, city: str = "成都") -> Dict[str, Any]:
        """获取市场概览数据（用于首屏 KPI）。"""
        conn = self._get_conn()
        c = conn.cursor()

        # 总岗位数
        total = c.execute(
            "SELECT COUNT(*) FROM jobs WHERE is_active=1 AND city=? "
            "AND (title LIKE '%前端%' OR title LIKE '%web%' OR title LIKE '%Frontend%')",
            (city,)
        ).fetchone()[0]

        # 有JD的
        has_jd = c.execute(
            "SELECT COUNT(*) FROM jobs WHERE is_active=1 AND city=? "
            "AND (title LIKE '%前端%' OR title LIKE '%web%' OR title LIKE '%Frontend%') "
            "AND description IS NOT NULL AND LENGTH(description) > 50",
            (city,)
        ).fetchone()[0]

        # 均薪
        avg_salary = c.execute(
            "SELECT AVG(salary_avg) FROM jobs WHERE is_active=1 AND city=? "
            "AND (title LIKE '%前端%' OR title LIKE '%web%' OR title LIKE '%Frontend%') "
            "AND salary_avg > 0",
            (city,)
        ).fetchone()[0] or 0

        # 真实薪资占比
        real_salary = c.execute(
            "SELECT COUNT(*) FROM jobs WHERE is_active=1 AND city=? "
            "AND (title LIKE '%前端%' OR title LIKE '%web%' OR title LIKE '%Frontend%') "
            "AND salary_avg > 0 AND (salary_predicted = 0 OR salary_predicted IS NULL)",
            (city,)
        ).fetchone()[0]
        predicted_salary = c.execute(
            "SELECT COUNT(*) FROM jobs WHERE is_active=1 AND city=? "
            "AND (title LIKE '%前端%' OR title LIKE '%web%' OR title LIKE '%Frontend%') "
            "AND salary_predicted = 1",
            (city,)
        ).fetchone()[0]

        # 本周新增
        from datetime import datetime, timedelta
        week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
        new_this_week = c.execute(
            "SELECT COUNT(*) FROM jobs WHERE is_active=1 AND city=? "
            "AND (title LIKE '%前端%' OR title LIKE '%web%' OR title LIKE '%Frontend%') "
            "AND crawl_time >= ?",
            (city, week_ago)
        ).fetchone()[0]

        # 薪资分位
        salaries = [r[0] for r in c.execute(
            "SELECT salary_avg FROM jobs WHERE is_active=1 AND city=? "
            "AND (title LIKE '%前端%' OR title LIKE '%web%' OR title LIKE '%Frontend%') "
            "AND salary_avg > 0 ORDER BY salary_avg",
            (city,)
        ).fetchall()]
        p10 = salaries[len(salaries) // 10] if salaries else 0
        p50 = salaries[len(salaries) // 2] if salaries else 0
        p90 = salaries[len(salaries) * 9 // 10] if salaries else 0

        conn.close()

        return {
            "total": total,
            "has_jd": has_jd,
            "no_jd": total - has_jd,
            "avg_salary": avg_salary,
            "real_salary_count": real_salary,
            "predicted_salary_count": predicted_salary,
            "new_this_week": new_this_week,
            "p10": p10, "p50": p50, "p90": p90,
        }


# ══════════════════════════════════════════════════════════════
# 辅助函数
# ══════════════════════════════════════════════════════════════

def _parse_skills(skills_str: str) -> List[str]:
    """解析技能字段（JSON 数组或逗号分隔）。"""
    if not skills_str:
        return []
    try:
        items = json.loads(skills_str)
        return [str(s).strip() for s in items if s and str(s).strip()]
    except (json.JSONDecodeError, TypeError):
        return [s.strip() for s in str(skills_str).split(",") if s.strip()]


def _infer_skills_from_text(text: str) -> List[str]:
    """从文本中推断技能（3.0 增强：标题关键词→技术栈映射）。"""
    text_lower = text.lower()
    skill_map = {
        "javascript": "JavaScript", "js": "JavaScript",
        "typescript": "TypeScript", "ts": "TypeScript",
        "react": "React", "vue": "Vue", "angular": "Angular",
        "node": "Node.js", "node.js": "Node.js",
        "html": "HTML", "css": "CSS",
        "webpack": "Webpack", "vite": "Vite",
        "java": "Java", "python": "Python",
        "go": "Go", "rust": "Rust",
        "docker": "Docker", "kubernetes": "Kubernetes",
        "mysql": "MySQL", "redis": "Redis",
        "小程序": "小程序", "uniapp": "uni-app",
        "electron": "Electron", "react native": "React Native",
        "flutter": "Flutter",
    }
    found = []
    for kw, name in skill_map.items():
        if kw in text_lower:
            if name not in found:
                found.append(name)

    # 3.0 增强：基于标题/行业关键词推断技术栈
    title_text = text
    context_map = {
        # 标题关键词 → 推断技能
        "架构": ["React", "Vue", "TypeScript", "Webpack"],
        "架构师": ["React", "Vue", "TypeScript", "Webpack"],
        "专家": ["React", "Vue", "TypeScript"],
        "资深": ["React", "Vue", "TypeScript"],
        "高级": ["React", "Vue", "TypeScript"],
        "全栈": ["React", "Node.js", "TypeScript"],
        "AI": ["Python", "React"],
        "低代码": ["React", "Vue"],
        "可视化": ["React", "ECharts"],
        "大数据": ["React", "ECharts"],
        "算力": ["React", "TypeScript"],
        "基础设施": ["React", "TypeScript", "Webpack"],
        "国央企": ["Vue", "Java"],
        "银行": ["Vue", "Java"],
        "科研": ["Python", "Vue"],
        "学术": ["Python", "Vue"],
        "通信": ["Vue", "C++"],
        "Web3": ["React", "TypeScript"],
        "区块链": ["React", "TypeScript"],
    }
    for kw, extra_skills in context_map.items():
        if kw in title_text:
            for s in extra_skills:
                if s not in found:
                    found.append(s)

    return found if found else ["JavaScript", "HTML/CSS"]  # 默认前端技能


def generate_inferred_jd(job: Dict[str, Any]) -> str:
    """JD 增强器 — 为无 JD 的岗位生成推断画像文本。

    基于 title + skills + company 信息推断可能的技术栈和考点。
    生成的文本可用于 interview_prep 分析。
    """
    title = job.get("title", "")
    company = job.get("company_name", "")
    skills_str = job.get("skills", "") or ""
    salary_text = job.get("salary_text", "") or ""
    experience = job.get("experience", "") or "经验不限"
    education = job.get("education", "") or "学历不限"
    company_size = job.get("company_size", "") or ""
    financing = job.get("financing_stage", "") or ""
    industry = job.get("industry", "") or ""

    # 解析已有技能
    skills = _parse_skills(skills_str)
    if not skills:
        skills = _infer_skills_from_text(title)

    # 推断技术栈方向
    title_lower = title.lower()
    desc_lower = (title + " " + skills_str).lower()

    # 推断考点
    exam_points = []
    if any(s in skills for s in ["React", "Vue", "Angular"]):
        framework = next(s for s in ["React", "Vue", "Angular"] if s in skills)
        exam_points.append(f"{framework} 框架原理（生命周期、响应式、虚拟DOM、性能优化）")
    if "TypeScript" in skills:
        exam_points.append("TypeScript 类型系统（泛型、类型推导、声明合并）")
    if "JavaScript" in skills:
        exam_points.append("JavaScript 核心（闭包、原型链、异步、ES6+）")
    if "Node.js" in skills or "全栈" in title or "BFF" in title:
        exam_points.append("Node.js 后端（Express/Koa、中间件、数据库交互）")
    if "小程序" in skills or "小程序" in title:
        exam_points.append("小程序开发（框架原理、跨端适配、性能优化）")
    if any(kw in desc_lower for kw in ["AI", "大模型", "智能化", "机器学习"]):
        exam_points.append("AI 相关（大模型接入、智能化交互、流式渲染）")
    if any(kw in title_lower for kw in ["架构", "高级", "资深", "专家"]):
        exam_points.append("架构设计（组件设计、状态管理、工程化、性能监控）")
    if not exam_points:
        exam_points.extend([
            "JavaScript 核心（闭包、原型链、异步、ES6+）",
            "前端框架原理（React/Vue 生命周期、响应式、虚拟DOM）",
            "工程化（Webpack/Vite、构建优化、CI/CD）",
            "性能优化（首屏加载、渲染优化、监控告警）",
        ])

    # 构建推断 JD
    lines = [
        f"岗位：{title}",
        f"公司：{company}",
        f"薪资：{salary_text}",
        f"经验要求：{experience}",
        f"学历要求：{education}",
    ]
    if company_size:
        lines.append(f"公司规模：{company_size}")
    if financing:
        lines.append(f"融资阶段：{financing}")
    if industry:
        lines.append(f"行业：{industry}")

    lines.append(f"\n技能要求：{', '.join(skills)}" if skills else "\n技能要求：JavaScript, HTML/CSS")

    # 3.0 增强：根据薪资水平+标题关键词生成更精准的职责和要求
    salary_avg = job.get("salary_avg", 0) or 0
    is_senior = any(kw in title_lower for kw in ["架构", "高级", "资深", "专家", "Lead", "负责人"])
    is_high_sal = salary_avg >= 25000
    is_mid_sal = 15000 <= salary_avg < 25000

    lines.append("\n岗位职责（AI 推断）：")
    if is_senior or is_high_sal:
        lines.append("  1. 负责前端架构设计和技术选型，制定开发规范和最佳实践")
        lines.append("  2. 主导核心模块开发，解决复杂技术问题和性能瓶颈")
        lines.append("  3. 推动前端工程化体系建设，包括构建工具、CI/CD、监控告警")
        lines.append("  4. 参与团队技术规划，指导初中级工程师，提升团队整体技术水平")
        if any(kw in desc_lower for kw in ["AI", "大模型", "智能化"]):
            lines.append("  5. 参与 AI 智能化功能的前端落地，探索大模型在前端场景的应用")
        elif any(kw in desc_lower for kw in ["低代码", "可视化", "大数据"]):
            lines.append("  5. 负责低代码/可视化平台的架构设计和核心能力建设")
        elif any(kw in title_lower for kw in ["国央企", "银行"]):
            lines.append("  5. 负责政企/金融类前端项目的方案设计和交付保障")
    elif is_mid_sal:
        lines.append("  1. 负责前端产品的开发和维护，确保代码质量和性能")
        lines.append("  2. 参与技术方案设计，推动前端工程化和组件化")
        lines.append("  3. 与产品、设计、后端协作，完成需求落地")
        lines.append("  4. 持续优化用户体验和页面性能")
        if any(kw in desc_lower for kw in ["AI", "大模型"]):
            lines.append("  5. 参与 AI 智能化功能的前端落地")
    else:
        lines.append("  1. 负责前端页面的开发和维护，按设计稿还原页面")
        lines.append("  2. 参与组件库建设，复用性和可维护性改进")
        lines.append("  3. 与后端协作完成接口对接和数据交互")
        lines.append("  4. 修复 Bug，优化页面性能和兼容性")

    lines.append("\n任职要求（AI 推断）：")
    lines.append(f"  1. {experience}前端开发经验，{education}及以上学历")
    top_skills = ', '.join(skills[:5]) if skills else 'JavaScript, HTML, CSS'
    lines.append(f"  2. 精通 {top_skills}")
    lines.append("  3. 熟悉前端工程化，了解 Webpack/Vite 等构建工具")
    lines.append("  4. 具备良好的沟通能力和团队协作精神")
    if is_senior or is_high_sal:
        lines.append("  5. 有架构设计经验，能主导技术方案，具备跨团队协作能力")
        lines.append("  6. 有大厂或复杂业务系统经验者优先")
    elif any(kw in title_lower for kw in ["国央企", "银行"]):
        lines.append("  5. 了解政企/金融行业规范，有相关项目经验者优先")
    elif any(kw in desc_lower for kw in ["AI", "大模型", "智能化"]):
        lines.append("  5. 对 AI/大模型技术有兴趣，有相关实践者优先")

    lines.append("\n⚠️ 以上为 AI 基于岗位标题和技能标签推断生成，建议到招聘网站查看完整 JD。")

    return "\n".join(lines)


def generate_ai_summary(
    job: Dict[str, Any],
    user_skills: List[str] = None,
    user_bonus_skills: List[str] = None,
    current_salary: float = 13000,
) -> str:
    """生成 3 句话 AI 岗位摘要（替代假装真实 JD）。

    格式：
    1. 做什么 — 基于标题+行业推断工作内容
    2. 要什么 — 基于技能+经验+薪资推断核心要求
    3. 为什么适合你 — 基于用户技能匹配+薪资涨幅+稀缺优势
    """
    user_skills = user_skills or ["JavaScript", "TypeScript", "React", "Vue", "HTML/CSS"]
    user_bonus = user_bonus_skills or ["Java", "Python", "深度学习"]
    current_salary = current_salary or 13000

    title = job.get("title", "")
    company = job.get("company_name", "")
    salary_avg = job.get("salary_avg", 0) or 0
    salary_text = job.get("salary_text", "")
    experience = job.get("experience", "") or "经验不限"
    education = job.get("education", "") or "学历不限"
    industry = job.get("industry", "") or ""
    skills_str = job.get("skills", "") or ""

    # 提取技能
    skills = _parse_skills(skills_str)
    if not skills:
        skills = _infer_skills_from_text(title)

    title_lower = title.lower()
    desc_lower = f"{title} {skills_str} {industry}".lower()

    # ── 第 1 句：做什么 ──
    role_type = "前端开发"
    if "架构" in title or "专家" in title:
        role_type = "前端架构设计"
    elif "全栈" in title:
        role_type = "全栈开发"
    elif any(kw in title_lower for kw in ["AI", "大模型", "智能化"]):
        role_type = "AI+前端"
    elif any(kw in title_lower for kw in ["可视化", "大数据"]):
        role_type = "数据可视化前端"
    elif any(kw in title_lower for kw in ["国央企", "银行", "金融"]):
        role_type = "政企/金融前端"

    domain = ""
    if "国央企" in title or "国央企" in industry:
        domain = "（国央企方向，看重稳定性和规范流程）"
    elif "银行" in title or "金融" in industry:
        domain = "（金融行业，安全合规要求高）"
    elif "通信" in industry:
        domain = "（通信行业）"
    elif any(kw in desc_lower for kw in ["AI", "大模型", "智能化"]):
        domain = "（AI 方向，稀缺交叉岗位）"

    sentence1 = f"📌 **{title}** @ {company}（{salary_text}）— 负责{role_type}工作{domain}"

    # ── 第 2 句：要什么 ──
    top_skills = skills[:4] if skills else ["JavaScript", "HTML/CSS"]
    is_senior = any(kw in title_lower for kw in ["架构", "高级", "资深", "专家", "Lead"])
    is_high_sal = salary_avg >= 25000

    req_level = "资深" if (is_senior or is_high_sal) else "中级"
    extra_req = ""
    if is_senior or is_high_sal:
        extra_req = "，需架构设计能力和团队指导经验"
    elif any(kw in desc_lower for kw in ["AI", "大模型"]):
        extra_req = "，有 AI 技术兴趣者优先"
    elif any(kw in title_lower for kw in ["全栈"]):
        extra_req = "，需后端/BFF 层开发能力"

    sentence2 = f"🎯 {experience}+{education}，核心栈 {', '.join(top_skills)}，定位{req_level}{extra_req}"

    # ── 第 3 句：为什么适合你 ──
    matched = [s for s in skills if s in user_skills or s in user_bonus]
    missing = [s for s in skills if s not in user_skills and s not in user_bonus]
    bonus_match = [s for s in user_bonus if s in skills or s in skills_str]

    # 薪资涨幅
    if salary_avg > 0:
        uplift = (salary_avg - current_salary) / current_salary * 100
        uplift_text = f"薪资涨幅 +{uplift:.0f}%" if uplift > 0 else "薪资与当前持平"
    else:
        uplift_text = "薪资未知"

    # 稀缺优势
    scarce_text = ""
    if bonus_match:
        scarce_text = f"，你的稀缺优势 {', '.join(bonus_match)} 命中市场需求"

    if matched and not missing:
        match_text = "技能 100% 匹配"
    elif matched and missing:
        match_text = f"匹配 {len(matched)}/{len(skills)} 项技能"
    else:
        match_text = "技能匹配度需评估"

    sentence3 = f"💡 {match_text}，{uplift_text}{scarce_text}"

    return f"{sentence1}\n{sentence2}\n{sentence3}"


def find_template_jd(
    job: Dict[str, Any],
    all_jobs: List[Dict[str, Any]],
    salary_band: int = 10000,
) -> Optional[Dict[str, Any]]:
    """JD 增强器 2.0 — 找同薪资段+同标题类型的真实 JD 做模板。

    Args:
        job: 目标岗位（无 JD 或占位符 JD）
        all_jobs: 全量岗位列表
        salary_band: 薪资匹配范围（±band）

    Returns:
        最匹配的真实 JD 岗位，或 None
    """
    target_salary = job.get("salary_avg", 0) or 0
    target_title = job.get("title", "").lower()

    # 高薪岗位放宽匹配范围
    actual_band = salary_band
    if target_salary > 25000:
        actual_band = 20000
    elif target_salary > 18000:
        actual_band = 15000

    # 提取标题关键词
    title_kw = []
    for kw in ["react", "vue", "angular", "typescript", "小程序", "全栈",
               "高级", "资深", "专家", "架构", "前端", "web"]:
        if kw in target_title:
            title_kw.append(kw)

    candidates = []
    for j in all_jobs:
        desc = j.get("description", "") or ""
        if not desc or len(desc) < 80:
            continue
        if is_placeholder_jd(desc):
            continue
        # 确保模板是 Web 前端岗位（非 IC/后端）
        if not is_web_frontend(j.get("title", ""), desc):
            continue

        # 薪资接近
        sal = j.get("salary_avg", 0) or 0
        if target_salary > 0 and abs(sal - target_salary) > actual_band:
            continue

        # 标题相似度
        j_title = j.get("title", "").lower()
        overlap = sum(1 for kw in title_kw if kw in j_title)

        candidates.append((overlap, abs(sal - target_salary), j))

    if not candidates:
        return None

    # 按 overlap 降序、薪资差升序排序
    candidates.sort(key=lambda x: (-x[0], x[1]))
    return candidates[0][2]


def generate_enhanced_jd(
    job: Dict[str, Any],
    all_jobs: List[Dict[str, Any]],
) -> str:
    """JD 增强器 2.0 — 结合模板 JD + 推断生成更真实的 JD 文本。

    如果找到同薪资段真实 JD，以其为模板融合目标岗位信息。
    否则回退到 generate_inferred_jd()。
    """
    template = find_template_jd(job, all_jobs)

    if not template:
        return generate_inferred_jd(job)

    # 提取模板 JD 的结构化内容
    template_desc = template.get("description", "")
    template_title = template.get("title", "")
    template_company = template.get("company_name", "")

    # 目标岗位信息
    title = job.get("title", "")
    company = job.get("company_name", "")
    skills_str = job.get("skills", "") or ""
    salary_text = job.get("salary_text", "") or ""
    experience = job.get("experience", "") or "经验不限"
    education = job.get("education", "") or "学历不限"

    skills = _parse_skills(skills_str)
    if not skills:
        skills = _infer_skills_from_text(title)

    # 从模板 JD 中提取岗位职责和任职要求段落
    lines = template_desc.split("\n")
    resp_lines = []
    req_lines = []
    current_section = None
    for line in lines:
        stripped = line.strip()
        if any(kw in stripped for kw in ["岗位职责", "工作职责", "职责描述", "工作内容"]):
            current_section = "resp"
            continue
        elif any(kw in stripped for kw in ["任职要求", "岗位要求", "任职资格", "要求"]):
            current_section = "req"
            continue
        elif stripped and current_section == "resp":
            resp_lines.append(stripped)
        elif stripped and current_section == "req":
            req_lines.append(stripped)

    # 如果没提取到结构化段落，直接用模板前 200 字
    if not resp_lines and not req_lines:
        # 截取模板 JD 的核心内容
        template_short = template_desc[:300]
        return (
            f"岗位：{title}\n"
            f"公司：{company}\n"
            f"薪资：{salary_text}\n"
            f"经验要求：{experience}\n"
            f"学历要求：{education}\n"
            f"\n技能要求：{', '.join(skills)}\n"
            f"\n参考 JD（来自相似岗位 {template_title} @ {template_company}）：\n"
            f"{template_short}\n"
            f"\n⚠️ 以上 JD 基于同薪资段相似岗位模板生成，仅供参考。"
        )

    # 融合生成
    result_lines = [
        f"岗位：{title}",
        f"公司：{company}",
        f"薪资：{salary_text}",
        f"经验要求：{experience}",
        f"学历要求：{education}",
        f"\n技能要求：{', '.join(skills)}",
        "\n岗位职责（基于相似岗位推断）：",
    ]
    for line in resp_lines[:6]:  # 最多 6 条
        result_lines.append(f"  {line}")

    result_lines.append("\n任职要求（基于相似岗位推断）：")
    for line in req_lines[:5]:  # 最多 5 条
        result_lines.append(f"  {line}")

    result_lines.append(
        f"\n📋 模板来源：{template_title} @ {template_company}"
    )
    result_lines.append(
        "⚠️ 以上 JD 基于同薪资段相似岗位模板 + AI 推断生成，仅供参考。"
    )

    return "\n".join(result_lines)


# ══════════════════════════════════════════════════════════════
# Phase 2.4: 投/不投建议引擎
# ══════════════════════════════════════════════════════════════

@dataclass
class JobRecommendation:
    """岗位投递建议。"""
    level: str          # "strong" | "worth" | "watch" | "skip"
    label: str          # "🟢 强烈推荐" | "🔵 值得尝试" | "🟡 可以关注" | "🔴 不建议"
    conclusion: str     # 一句话结论
    reasons: List[str]  # 理由列表
    risks: List[str]    # 风险提示


def generate_recommendation(
    score: JobScore,
    job: Dict[str, Any],
    user_skills: List[str],
    user_bonus_skills: List[str],
    current_salary: float = 13000,
    city: str = "成都",
) -> JobRecommendation:
    """基于评分和画像生成投/不投建议。

    决策逻辑：
    - strong (🟢): 总分>=70 + 匹配度>=80% + 有JD + 薪资提升>15%
    - worth (🔵): 总分>=60 + 匹配度>=50% + 薪资提升>0%
    - watch (🟡): 总分>=50 或 无JD但薪资有吸引力
    - skip (🔴): 总分<50 或 匹配度<20% 或 薪资低于当前
    """
    total = score.total_score
    match = score.skill_match
    uplift = score.salary_uplift
    has_jd = len(job.get("description", "") or "") > 100
    is_predicted = score.salary_source == "predicted"
    is_big_tech = score.is_big_tech
    has_ai = score.has_ai_component
    salary_avg = score.salary_avg

    reasons = []
    risks = []

    # 匹配度理由
    if match >= 0.8:
        reasons.append(f"技能匹配度 {match:.0%}，核心技能全部覆盖")
    elif match >= 0.5:
        reasons.append(f"技能匹配度 {match:.0%}，大部分技能匹配")
    else:
        reasons.append(f"技能匹配度仅 {match:.0%}，需要补齐 {len(score.missing_skills)} 项技能")

    # 薪资理由
    if salary_avg > 0:
        if uplift > 0.5:
            reasons.append(f"薪资 ¥{salary_avg:,.0f}，较当前提升 {uplift:.0%}")
        elif uplift > 0.15:
            reasons.append(f"薪资 ¥{salary_avg:,.0f}，较当前提升 {uplift:.0%}")
        elif uplift > 0:
            reasons.append(f"薪资 ¥{salary_avg:,.0f}，小幅提升 {uplift:.0%}")
        else:
            risks.append(f"薪资 ¥{salary_avg:,.0f} 低于当前 ¥{current_salary:,.0f}")

    # 成长性理由
    if is_big_tech:
        reasons.append("大厂平台，履历加分")
    if has_ai:
        reasons.append("AI 方向，符合转型趋势")

    # JD 质量风险
    if not has_jd:
        risks.append("无完整 JD，信息基于推断")
    if is_predicted:
        risks.append("薪资为模型预测，非真实数据")

    # 稀缺优势
    bonus_in_jd = [s for s in (user_bonus_skills or []) if s.lower() in 
                   ((job.get("description") or "") + (job.get("skills") or "") + (job.get("title") or "")).lower()]
    if bonus_in_jd:
        reasons.append(f"你的 {', '.join(bonus_in_jd)} 是稀缺加分项")

    # 决策
    if total >= 70 and match >= 0.5 and (uplift > 0.15 or is_big_tech):
        level = "strong"
        label = "🟢 强烈推荐"
        conclusion = f"值得优先投递。{score.matched_skills and '核心技能匹配' or '薪资有竞争力'}，{'大厂平台加分' if is_big_tech else '岗位质量不错'}。"
    elif total >= 55 and match >= 0.3:
        level = "worth"
        label = "🔵 值得尝试"
        conclusion = f"可以投递。匹配度 {match:.0%}，薪资 {'有提升' if uplift > 0 else '一般'}。"
    elif total >= 45 or (salary_avg > current_salary and not has_jd):
        level = "watch"
        label = "🟡 可以关注"
        conclusion = f"{'岗位信息不足，建议先查看完整 JD' if not has_jd else '匹配度一般，可作为备选'}。"
    else:
        level = "skip"
        label = "🔴 不建议"
        conclusion = f"{'薪资低于当前水平' if uplift <= 0 else '匹配度太低'}，不建议优先投递。"

    return JobRecommendation(
        level=level,
        label=label,
        conclusion=conclusion,
        reasons=reasons,
        risks=risks,
    )


# ══════════════════════════════════════════════════════════════
# Phase 2.5: 稀缺优势识别
# ══════════════════════════════════════════════════════════════

@dataclass
class SkillScarcity:
    """技能稀缺度分析。"""
    skill: str
    market_count: int      # 市场中要求此技能的岗位数
    market_total: int      # 总岗位数
    scarcity: float        # 稀缺度 0-1（越高越稀缺）
    user_has: bool         # 用户是否掌握
    value: str             # "🌟 稀缺" | "✅ 常规" | "⚠️ 缺失"


def identify_scarce_skills(
    all_jobs: List[Dict[str, Any]],
    user_skills: List[str],
    user_bonus_skills: List[str],
    city: str = "成都",
) -> List[SkillScarcity]:
    """识别用户技能在市场中的稀缺度。

    稀缺度 = 1 - (要求此技能的岗位数 / 总岗位数)
    越少岗位要求的技能，如果用户掌握了，就是稀缺优势。
    """
    total = len(all_jobs)
    if total == 0:
        return []

    # 统计每项技能的市场需求量
    skill_demand: Dict[str, int] = {}
    for job in all_jobs:
        skills_str = job.get("skills", "") or ""
        desc = (job.get("description", "") or "") + " " + job.get("title", "")
        job_skills = set(s.strip().lower() for s in _parse_skills(skills_str))
        # 也从描述推断
        for s in _infer_skills_from_text(desc):
            job_skills.add(s.lower())
        for s in job_skills:
            skill_demand[s] = skill_demand.get(s, 0) + 1

    # 分析用户的每项技能
    user_all = [s.lower() for s in user_skills + user_bonus_skills]
    results = []

    for skill in user_all:
        count = skill_demand.get(skill, 0)
        scarcity = 1 - (count / total) if total > 0 else 0
        user_has = True

        if count == 0:
            # 市场没要求但用户会 — 可能是跨领域优势
            value = "🌟 极稀缺"
        elif scarcity > 0.8:
            value = "🌟 稀缺"
        elif scarcity > 0.5:
            value = "✅ 有优势"
        else:
            value = "✅ 常规"

        results.append(SkillScarcity(
            skill=skill,
            market_count=count,
            market_total=total,
            scarcity=scarcity,
            user_has=user_has,
            value=value,
        ))

    # 按稀缺度降序
    results.sort(key=lambda x: x.scarcity, reverse=True)
    return results


# ══════════════════════════════════════════════════════════════
# Phase 2.6: 岗位变化追踪
# ══════════════════════════════════════════════════════════════


# ══════════════════════════════════════════════════════════════
# v5 Day 5: 交叉岗识别
# ══════════════════════════════════════════════════════════════

@dataclass
class CrossDisciplineJob:
    """交叉岗识别结果。"""
    job_id: int
    title: str
    company_name: str
    salary_avg: float
    cross_type: str       # "ai_frontend" | "fullstack" | "python_frontend" | "data_viz"
    cross_label: str      # "🤖 AI+前端" | "🔄 全栈" | "🐍 Python+前端" | "📊 数据可视化"
    reason: str           # 为什么这是交叉岗
    user_advantage: str   # 用户优势
    salary_uplift: float  # 相对当前薪资涨幅


def identify_cross_discipline_jobs(
    jobs: List[Dict[str, Any]],
    user_bonus_skills: List[str] = None,
    current_salary: float = 13000,
) -> List[CrossDisciplineJob]:
    """识别交叉岗——用户稀缺优势命中的岗位。

    检测四类交叉：
    1. AI+前端：标题含 AI/大模型/智能化 + 前端技能
    2. 全栈：标题含全栈 + 前端技能
    3. Python+前端：技能含 Python + 前端技能
    4. 数据可视化：标题含可视化/大数据 + 前端技能
    """
    user_bonus = user_bonus_skills or ["Java", "Python", "深度学习"]
    result = []

    for job in jobs:
        title = job.get("title", "")
        skills_str = job.get("skills", "") or ""
        desc = job.get("description", "") or ""
        salary_avg = job.get("salary_avg", 0) or 0
        job_id = job.get("id", 0)
        company = job.get("company_name", "")

        # 解析技能
        skills = _parse_skills(skills_str)
        skills_lower = skills_str.lower()
        title_lower = title.lower()
        all_text = f"{title} {skills_str} {desc[:200]}".lower()

        # 前端技能检测
        fe_skills = {"React", "Vue", "Angular", "JavaScript", "TypeScript", "HTML/CSS", "HTML", "CSS"}
        has_fe_skill = any(s in skills for s in fe_skills) or "前端" in title
        if not has_fe_skill:
            continue

        cross_type = None
        cross_label = None
        reason = None
        advantage = None

        # 1. AI+前端
        ai_keywords = ["ai", "大模型", "智能化", "机器学习", "深度学习"]
        ai_in_title = any(kw in title_lower for kw in ai_keywords)
        ai_in_skills = any(kw in skills_lower for kw in ["深度学习", "机器学习", "大模型"])
        ai_in_desc = any(kw in all_text for kw in ai_keywords)

        if ai_in_title or (ai_in_skills and has_fe_skill):
            cross_type = "ai_frontend"
            cross_label = "🤖 AI+前端"
            reason = "岗位涉及 AI/大模型 + 前端技术"
            advantage = "你的深度学习背景是稀缺优势"
        elif ai_in_desc and has_fe_skill and "ai" in all_text:
            cross_type = "ai_frontend"
            cross_label = "🤖 AI+前端"
            reason = "JD 中提到 AI 相关方向"
            advantage = "你的深度学习背景是稀缺优势"

        # 2. 全栈
        elif "全栈" in title or "fullstack" in title_lower or "full stack" in title_lower:
            cross_type = "fullstack"
            cross_label = "🔄 全栈"
            reason = "全栈岗位需要前端+后端能力"
            advantage = "你的 Java/Python 后端能力是加分项"

        # 3. Python+前端
        elif "Python" in skills or "python" in skills_lower or "python" in title_lower:
            cross_type = "python_frontend"
            cross_label = "🐍 Python+前端"
            reason = "岗位需要 Python + 前端技能"
            advantage = "你的 Python 能力是差异化优势"

        # 4. 数据可视化
        elif any(kw in title_lower for kw in ["可视化", "大数据", "数据看板"]):
            cross_type = "data_viz"
            cross_label = "📊 数据可视化"
            reason = "数据可视化方向需要前端+数据能力"
            advantage = "你的 Python+深度学习背景适合数据方向"

        # 5. 低代码
        elif "低代码" in title:
            cross_type = "ai_frontend"
            cross_label = "🤖 AI+前端"
            reason = "低代码平台通常涉及 AI/智能化方向"
            advantage = "你的深度学习背景有助于低代码智能化"

        if cross_type:
            uplift = (salary_avg - current_salary) / current_salary if salary_avg > 0 and current_salary > 0 else 0.0
            result.append(CrossDisciplineJob(
                job_id=job_id,
                title=title,
                company_name=company,
                salary_avg=salary_avg,
                cross_type=cross_type,
                cross_label=cross_label,
                reason=reason,
                user_advantage=advantage,
                salary_uplift=uplift,
            ))

    # 按薪资降序
    result.sort(key=lambda x: x.salary_avg, reverse=True)
    return result

@dataclass
class JobChange:
    """岗位变化记录。"""
    job_id: int
    title: str
    company_name: str
    change_type: str    # "new" | "salary_up" | "salary_down" | "expiring"
    change_label: str   # "🆕 新增" | "📈 薪资上调" | "📉 薪资下调" | "⏰ 即将过期"
    detail: str
    salary_avg: float
    detected_at: str


def track_job_changes(
    db_path: str | Path,
    city: str = "成都",
    days_threshold: int = 7,
) -> List[JobChange]:
    """检测岗位变化：新增、薪资变化、即将过期。

    Args:
        db_path: 数据库路径
        city: 城市
        days_threshold: 新增检测窗口（天）
    """
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    from datetime import datetime, timedelta
    now = datetime.now()
    week_ago = (now - timedelta(days=days_threshold)).strftime("%Y-%m-%d")
    month_ago = (now - timedelta(days=30)).strftime("%Y-%m-%d")

    changes: List[JobChange] = []

    # 新增岗位
    for r in c.execute("""
        SELECT id, title, company_name, salary_avg, crawl_time
        FROM jobs WHERE is_active=1 AND city=?
        AND (title LIKE '%前端%' OR title LIKE '%web%' OR title LIKE '%Frontend%')
        AND crawl_time >= ?
        ORDER BY crawl_time DESC
    """, (city, week_ago)).fetchall():
        changes.append(JobChange(
            job_id=r["id"], title=r["title"], company_name=r["company_name"],
            change_type="new", change_label="🆕 新增",
            detail=f"{days_threshold}天内新增",
            salary_avg=r["salary_avg"] or 0,
            detected_at=r["crawl_time"] or "",
        ))

    # 即将过期（发布超30天）
    for r in c.execute("""
        SELECT id, title, company_name, salary_avg, publish_time
        FROM jobs WHERE is_active=1 AND city=?
        AND (title LIKE '%前端%' OR title LIKE '%web%' OR title LIKE '%Frontend%')
        AND publish_time IS NOT NULL AND publish_time < ?
        AND salary_avg > 0
        ORDER BY salary_avg DESC
        LIMIT 10
    """, (city, month_ago,)).fetchall():
        changes.append(JobChange(
            job_id=r["id"], title=r["title"], company_name=r["company_name"],
            change_type="expiring", change_label="⏰ 即将过期",
            detail="发布超30天，可能已招满",
            salary_avg=r["salary_avg"] or 0,
            detected_at=r["publish_time"] or "",
        ))

    conn.close()
    return changes


# ══════════════════════════════════════════════════════════════
# 7. 公司背调
# ══════════════════════════════════════════════════════════════

# 大厂名单
BIG_TECH_COMPANIES_LIST = [
    "字节", "腾讯", "阿里巴巴", "阿里", "百度", "美团", "小米", "网易",
    "华为", "京东", "拼多多", "滴滴", "字节跳动", "bytedance",
    "快手", "bilibili", "b站", "蚂蚁", "菜鸟",
]

# 已知外包/派遣公司
OUTSOURCING_COMPANIES = [
    "法本", "中软", "软通", "博彦", "文思", "海辉", "神州数码",
    "外包", "派遣", "人力",
]

# 稳定型公司（国企/事业单位/银行系）
STABLE_COMPANIES = [
    "航天", "航空", "中核", "电子科技", "研究所", "事业单位",
    "银行", "电信", "移动", "联通", "国家电网", "中国电科",
]


@dataclass
class CompanyResearch:
    """公司背调结果。"""
    company_name: str
    is_big_tech: bool = False
    is_outsourcing: bool = False
    is_stable: bool = False
    financing_stage: str = ""
    company_size: str = ""
    industry: str = ""
    total_jobs: int = 0
    city_jobs: int = 0
    avg_salary: float = 0.0
    salary_range: str = ""
    first_seen: str = ""
    latest_seen: str = ""
    same_company_positions: List = None
    tags: List = None
    risks: List = None
    highlights: List = None

    def __post_init__(self):
        if self.same_company_positions is None:
            self.same_company_positions = []
        if self.tags is None:
            self.tags = []
        if self.risks is None:
            self.risks = []
        if self.highlights is None:
            self.highlights = []


def company_research(
    company_name: str,
    db_path = "data/processed/jobs.db",
    city: str = "成都",
) -> CompanyResearch:
    """公司背调：从数据库聚合公司信息，生成结构化背调卡片。"""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    company_lower = company_name.lower()

    is_big_tech = any(bt in company_lower for bt in [bc.lower() for bc in BIG_TECH_COMPANIES_LIST])
    is_outsourcing = any(oc in company_lower for oc in [oc.lower() for oc in OUTSOURCING_COMPANIES])
    is_stable = any(sc in company_lower for sc in [sc.lower() for sc in STABLE_COMPANIES])

    rows = c.execute("""
        SELECT id, title, city, salary_avg, salary_text, salary_min, salary_max,
               salary_predicted, experience, education, source, publish_time,
               description, skills, is_active
        FROM jobs WHERE company_name = ?
        ORDER BY salary_avg DESC
    """, (company_name,)).fetchall()

    total_jobs = len(rows)
    active_rows = [r for r in rows if r["is_active"]]
    city_rows = [r for r in active_rows if r["city"] == city]

    salaries = [r["salary_avg"] for r in city_rows if r["salary_avg"] and r["salary_avg"] > 0]
    avg_salary = sum(salaries) / len(salaries) if salaries else 0
    if salaries:
        min_sal = min(salaries)
        max_sal = max(salaries)
        salary_range = f"¥{min_sal:,.0f} - ¥{max_sal:,.0f}"
    else:
        salary_range = ""

    dates = [r["publish_time"] for r in rows if r["publish_time"]]
    dates.sort()
    first_seen = dates[0][:10] if dates else ""
    latest_seen = dates[-1][:10] if dates else ""

    same_company_positions = []
    for r in city_rows[:5]:
        same_company_positions.append({
            "id": r["id"],
            "title": r["title"],
            "salary_text": r["salary_text"] or "",
            "salary_avg": r["salary_avg"] or 0,
            "source": r["source"],
            "publish_time": (r["publish_time"] or "")[:10],
        })

    info_row = c.execute("""
        SELECT financing_stage, company_size, industry
        FROM jobs WHERE company_name = ?
        AND (financing_stage IS NOT NULL OR company_size IS NOT NULL)
        LIMIT 1
    """, (company_name,)).fetchone()

    financing = info_row["financing_stage"] if info_row and info_row["financing_stage"] else ""
    company_size = info_row["company_size"] if info_row and info_row["company_size"] else ""
    industry = info_row["industry"] if info_row and info_row["industry"] else ""

    tags = []
    if is_big_tech:
        tags.append("🏢 大厂")
    if is_outsourcing:
        tags.append("📋 外包/派遣")
    if is_stable:
        tags.append("🏛️ 国企/事业单位")
    if "已上市" in financing:
        tags.append("📈 已上市")
    if "C轮" in financing or "D轮" in financing or "E轮" in financing:
        tags.append("💰 融资C轮+")
    if company_size:
        tags.append(f"👥 {company_size}")
    if industry:
        tags.append(f"🏭 {industry}")

    risks = []
    if is_outsourcing:
        risks.append("外包/派遣公司，需确认用工性质（正式/外包/派遣）")
    if total_jobs > 0 and len(salaries) == 0:
        risks.append("该公司岗位均无薪资数据，薪资透明度低")
    if len(city_rows) == 0 and total_jobs > 0:
        risks.append(f"该公司在{city}无在招岗位，岗位在其他城市")
    if len(dates) >= 3:
        unique_dates = set(d[:10] for d in dates)
        if len(unique_dates) == 1:
            risks.append("所有岗位同一天发布，可能为批量招聘或代理公司")

    highlights = []
    if is_big_tech:
        highlights.append("知名大厂，平台背书强，简历含金量高")
    if is_stable:
        highlights.append("国企/事业单位，稳定性高，福利有保障")
    if len(city_rows) >= 3:
        highlights.append(f"在{city}有 {len(city_rows)} 个在招岗位，招聘规模大")
    if avg_salary > 20000:
        highlights.append(f"均薪 ¥{avg_salary:,.0f}，薪资水平高于市场均值")
    if "已上市" in financing:
        highlights.append("已上市企业，财务透明度高，经营稳定")
    if first_seen and latest_seen and first_seen != latest_seen:
        highlights.append(f"长期招聘（{first_seen} 至 {latest_seen}），持续有用人需求")

    conn.close()

    return CompanyResearch(
        company_name=company_name,
        is_big_tech=is_big_tech,
        is_outsourcing=is_outsourcing,
        is_stable=is_stable,
        financing_stage=financing,
        company_size=company_size,
        industry=industry,
        total_jobs=total_jobs,
        city_jobs=len(city_rows),
        avg_salary=avg_salary,
        salary_range=salary_range,
        first_seen=first_seen,
        latest_seen=latest_seen,
        same_company_positions=same_company_positions,
        tags=tags,
        risks=risks,
        highlights=highlights,
    )


# ══════════════════════════════════════════════════════════════
# 8. 投递时机建议
# ══════════════════════════════════════════════════════════════

from datetime import datetime, timedelta


@dataclass
class TimingAdvice:
    """投递时机建议。"""
    urgency: str  # "urgent" / "normal" / "relaxed" / "expiring"
    urgency_label: str  # "🔥 尽快投递" / "✅ 正常投递" / "💤 可观望" / "⏰ 即将截止"
    days_since_publish: int
    freshness_score: float  # 0-1, 越高越新鲜
    recommendation: str  # 一句话建议
    best_time: str  # 最佳投递时间建议
    reasons: List[str]  # 建议理由
    competition_level: str  # "低" / "中" / "高"
    tips: List[str]  # 投递技巧


def job_timing_advisor(
    job: Dict[str, Any],
    db_path = "data/processed/jobs.db",
    city: str = "成都",
) -> TimingAdvice:
    """投递时机顾问 — 基于发布时间、市场供需、招聘节奏给出投递建议。

    逻辑：
    1. 新鲜度评分：发布越近分越高（7天内=1.0, 14天=0.7, 30天=0.3, >30天=0.1）
    2. 紧迫度：>30天且仍活跃 → 即将截止；7-30天 → 正常；<7天 → 尽快
    3. 竞争度：同公司同周期招聘数量 → 多=高竞争
    4. 最佳投递时间：周二到周四上午（HR数据显示回复率最高）
    """
    publish_str = job.get("publish_time", "") or ""
    company = job.get("company_name", "")
    title = job.get("title", "")

    # 解析发布时间
    try:
        if "T" in publish_str:
            publish_date = datetime.fromisoformat(publish_str.replace("Z", "+00:00")).replace(tzinfo=None)
        else:
            publish_date = datetime.strptime(publish_str[:10], "%Y-%m-%d")
    except (ValueError, TypeError):
        publish_date = None

    now = datetime.now()
    days_since = (now - publish_date).days if publish_date else 0

    # 新鲜度评分
    if days_since <= 3:
        freshness = 1.0
    elif days_since <= 7:
        freshness = 0.9
    elif days_since <= 14:
        freshness = 0.7
    elif days_since <= 21:
        freshness = 0.5
    elif days_since <= 30:
        freshness = 0.3
    else:
        freshness = 0.1

    # 紧迫度
    if days_since > 30:
        urgency = "expiring"
        urgency_label = "⏰ 即将截止"
    elif days_since <= 3:
        urgency = "urgent"
        urgency_label = "🔥 尽快投递"
    elif days_since <= 14:
        urgency = "normal"
        urgency_label = "✅ 正常投递"
    else:
        urgency = "relaxed"
        urgency_label = "💤 可观望"

    # 竞争度：查同公司同期招聘数量
    conn = sqlite3.connect(str(db_path))
    c = conn.cursor()
    competition_count = 0
    if publish_date:
        week_ago = (publish_date - timedelta(days=7)).strftime("%Y-%m-%d")
        week_after = (publish_date + timedelta(days=7)).strftime("%Y-%m-%d")
        rows = c.execute("""
            SELECT COUNT(*) FROM jobs
            WHERE company_name = ? AND is_active=1
            AND publish_time IS NOT NULL
            AND publish_time >= ? AND publish_time <= ?
        """, (company, week_ago, week_after)).fetchone()
        competition_count = rows[0] if rows else 0

    # 同城同岗位数量（竞争激烈程度）
    same_role_count = c.execute("""
        SELECT COUNT(*) FROM jobs
        WHERE is_active=1 AND city=?
        AND (title LIKE ? OR title LIKE ?)
        AND publish_time IS NOT NULL
        AND publish_time >= ?
    """, (city, f"%{title[:4]}%", f"%前端%", publish_date.strftime("%Y-%m-%d") if publish_date else "2000-01-01")).fetchone()[0]

    conn.close()

    if competition_count >= 5:
        competition_level = "高"
    elif competition_count >= 2:
        competition_level = "中"
    else:
        competition_level = "低"

    # 最佳投递时间
    weekday = now.weekday()  # 0=周一
    hour = now.hour

    if weekday < 5 and 9 <= hour < 12:
        best_time = "现在就是最佳时间（工作日上午）"
    elif weekday < 5 and hour < 9:
        best_time = "今天上午 9-11 点（HR上班后第一波查看）"
    elif weekday < 5 and hour >= 12:
        best_time = "明天上午 9-11 点（工作日上午回复率最高）"
    elif weekday >= 5:
        best_time = "下周一上午 9-11 点（周末投递容易被淹没）"
    else:
        best_time = "工作日上午 9-11 点"

    # 建议
    reasons = []
    if days_since <= 3:
        reasons.append(f"刚发布 {days_since} 天，处于黄金投递窗口期")
    elif days_since <= 7:
        reasons.append(f"发布 {days_since} 天，仍在最佳投递期内")
    elif days_since <= 14:
        reasons.append(f"发布 {days_since} 天，建议尽快投递")
    elif days_since <= 30:
        reasons.append(f"发布 {days_since} 天，岗位可能已在筛选简历")
    else:
        reasons.append(f"发布已 {days_since} 天，可能即将截止或已招满")

    if competition_count >= 5:
        reasons.append(f"该公司同期在招 {competition_count} 个岗位，竞争激烈")
    elif competition_count >= 2:
        reasons.append(f"该公司同期在招 {competition_count} 个岗位，有一定竞争")
    else:
        reasons.append("该公司当前招聘节奏平稳，竞争压力小")

    if same_role_count > 10:
        reasons.append(f"同城同期有 {same_role_count} 个类似前端岗位在招，选择多但竞争也大")

    # 投递技巧
    tips = []
    if urgency == "urgent":
        tips.append("新发布岗位前 3 天投递，HR 关注度最高")
    if urgency == "expiring":
        tips.append("发布超 30 天，建议先电话确认是否还在招")
    if competition_level == "高":
        tips.append("竞争激烈，简历需突出差异化优势（如你的 Java/Python/深度学习）")
        tips.append("如果有内推渠道，优先走内推")
    if days_since > 14:
        tips.append("可以投递同时在 Boss/拉勾上搜索该公司 HR 主动打招呼")
    tips.append("周二到周四上午投递，HR 回复率比周一/周五高 30%+")
    tips.append("投递后 2-3 天未回复，可主动跟进一次")

    # 一句话建议
    if urgency == "urgent":
        recommendation = f"🔥 黄金窗口！刚发布 {days_since} 天，今天就投，上午 9-11 点最佳。"
    elif urgency == "normal":
        recommendation = f"✅ 正常投递，发布 {days_since} 天，本周内投出即可。"
    elif urgency == "relaxed":
        recommendation = f"💤 可稍作观望，发布 {days_since} 天，但别拖过两周。"
    else:
        recommendation = f"⏰ 尽快确认是否还在招！已发布 {days_since} 天，可能即将截止。"

    return TimingAdvice(
        urgency=urgency,
        urgency_label=urgency_label,
        days_since_publish=days_since,
        freshness_score=freshness,
        recommendation=recommendation,
        best_time=best_time,
        reasons=reasons,
        competition_level=competition_level,
        tips=tips,
    )


# ══════════════════════════════════════════════════════════════
# 1.5 数据可信度徽章
# ══════════════════════════════════════════════════════════════

from enum import Enum


class TrustLevel(Enum):
    """数据可信度等级。"""
    GOLD = "gold"      # 真实JD(>200字) + 真实薪资 + 技能≥3
    SILVER = "silver"  # 有JD(>50字) + 有薪资(可能预测) + 技能≥1
    BRONZE = "bronze"  # 有薪资但无JD/占位符JD
    NONE = "none"      # 缺关键字段


TRUST_META = {
    TrustLevel.GOLD:    {"label": "🥇 金标", "desc": "真实JD+真实薪资+技能标签", "color": "#f59e0b", "bg": "#fffbeb", "score": 1.0},
    TrustLevel.SILVER:  {"label": "🥈 银标", "desc": "有JD+有薪资+有技能",     "color": "#9ca3af", "bg": "#f9fafb", "score": 0.7},
    TrustLevel.BRONZE:  {"label": "🥉 铜标", "desc": "有薪资但无JD/占位符",    "color": "#b45309", "bg": "#fef3c7", "score": 0.4},
    TrustLevel.NONE:    {"label": "⚪ 无标", "desc": "缺关键字段",             "color": "#6b7280", "bg": "#f3f4f6", "score": 0.1},
}


def assess_trust_level(job: Dict[str, Any]) -> Tuple[TrustLevel, Dict[str, Any]]:
    """评估岗位数据可信度等级。

    返回 (TrustLevel, detail_dict)
    detail_dict 包含各维度评分明细，供 UI 展示。
    """
    description = job.get("description", "") or ""
    salary_avg = job.get("salary_avg", 0) or 0
    salary_predicted = job.get("salary_predicted", False)
    skills_raw = job.get("skills", "") or ""

    # JD 评估
    jd_len = len(description.strip())
    is_placeholder = is_placeholder_jd(description)
    if jd_len > 200 and not is_placeholder:
        jd_quality = "real"     # 真实 JD
    elif jd_len > 50 and not is_placeholder:
        jd_quality = "partial"  # 部分真实
    elif is_placeholder:
        jd_quality = "placeholder"
    else:
        jd_quality = "none"

    # 薪资评估
    if salary_avg > 0 and not salary_predicted:
        salary_quality = "real"
    elif salary_avg > 0 and salary_predicted:
        salary_quality = "predicted"
    else:
        salary_quality = "none"

    # 技能评估
    try:
        import json as _json
        skill_list = _json.loads(skills_raw) if skills_raw else []
    except (ValueError, TypeError):
        skill_list = [s.strip() for s in str(skills_raw).split(",") if s.strip()]
    skill_count = len(skill_list)

    # 置信度评分
    jd_score = {"real": 1.0, "partial": 0.6, "placeholder": 0.1, "none": 0.0}[jd_quality]
    sal_score = {"real": 1.0, "predicted": 0.5, "none": 0.0}[salary_quality]
    skill_score = min(skill_count / 3.0, 1.0)  # 3个技能即满分

    # 等级判定
    if jd_quality == "real" and salary_quality == "real" and skill_count >= 3:
        level = TrustLevel.GOLD
    elif jd_quality in ("real", "partial") and salary_quality in ("real", "predicted") and skill_count >= 1:
        level = TrustLevel.SILVER
    elif salary_quality in ("real", "predicted"):
        level = TrustLevel.BRONZE
    else:
        level = TrustLevel.NONE

    detail = {
        "level": level,
        "label": TRUST_META[level]["label"],
        "desc": TRUST_META[level]["desc"],
        "color": TRUST_META[level]["color"],
        "bg": TRUST_META[level]["bg"],
        "score": TRUST_META[level]["score"],
        "jd_quality": jd_quality,
        "jd_len": jd_len,
        "salary_quality": salary_quality,
        "skill_count": skill_count,
        "jd_score": jd_score,
        "sal_score": sal_score,
        "skill_score": skill_score,
        "is_placeholder": is_placeholder,
    }
    return level, detail


def trust_badge_html(detail: Dict[str, Any]) -> str:
    """生成可信度徽章的 HTML（用于 Streamlit markdown）。"""
    color = detail["color"]
    bg = detail["bg"]
    label = detail["label"]
    desc = detail["desc"]
    return (
        f'<span style="background:{bg}; color:{color}; border:1px solid {color}33; '
        f'padding:2px 10px; border-radius:12px; font-size:0.8em; font-weight:600;" '
        f'title="{desc}">{label}</span>'
    )


# ══════════════════════════════════════════════════════════════
# 面试 ROI 评估
# ══════════════════════════════════════════════════════════════

@dataclass
class InterviewROI:
    """面试 ROI 评估结果。"""
    job_id: int
    title: str
    company_name: str
    # 投入
    skill_gap_hours: float          # 补齐技能所需学习时间（小时）
    prep_hours: float              # 面试准备时间（小时）
    total_hours: float             # 总投入时间
    # 回报
    salary_uplift: float           # 年薪涨幅
    offer_probability: float       # 拿到 Offer 概率（0-1）
    expected_value: float          # 期望收益 = salary_uplift * offer_probability
    # ROI
    roi_ratio: float               # ROI = expected_value / (total_hours * hourly_cost)
    roi_label: str                 # 标签
    recommendation: str            # 建议
    # 明细
    missing_skills_critical: List[str]   # 关键缺失技能
    missing_skills_nice: List[str]       # 非关键缺失技能
    skill_gap_detail: List[Dict[str, str]]  # 技能差距详情


# 技能学习时间估算（小时）
SKILL_LEARNING_HOURS = {
    "React": 20, "Vue": 15, "Angular": 30,
    "TypeScript": 15, "JavaScript": 10,
    "Node.js": 25, "Webpack": 10, "Vite": 5,
    "Docker": 15, "Kubernetes": 30,
    "Python": 20, "Java": 40, "Go": 30,
    "小程序": 10, "Electron": 20,
    "CSS": 5, "HTML": 5, "HTML/CSS": 5,
    "ECharts": 10, "Three.js": 25, "WebGL": 40,
    "SSR": 15, "微前端": 25, "工程化": 20,
    "Redux": 10, "Vuex": 8, "Git": 5,
    "CI/CD": 15, "Jest": 10,
}


def estimate_interview_roi(
    score: JobScore,
    job: Dict[str, Any],
    user_skills: List[str],
    user_bonus_skills: List[str],
    current_salary: float,
    city: str = "成都",
) -> InterviewROI:
    """评估面试 ROI。

    投入 = 报齐缺失技能时间 + 面试准备时间
    回报 = 年薪涨幅 * 拿到 Offer 概率
    ROI = 回报 / (总投入时间 * 时薪)
    """
    import math

    title = job.get("title", "")
    company = job.get("company_name", "")
    job_id = job.get("id", 0)

    # ── 投入：技能差距 ──
    missing = score.missing_skills
    user_all = set(user_skills + user_bonus_skills)

    # 区分关键缺失（JD 明确要求）和非关键缺失
    missing_critical = []
    missing_nice = []
    for sk in missing:
        hours = SKILL_LEARNING_HOURS.get(sk, 15)  # 默认 15 小时
        if sk in ["React", "Vue", "TypeScript", "JavaScript", "Node.js", "Webpack"]:
            missing_critical.append(sk)
        else:
            missing_nice.append(sk)

    skill_gap_hours = sum(SKILL_LEARNING_HOURS.get(sk, 15) for sk in missing)

    # 面试准备时间：根据 JD 质量和岗位级别
    jd_len = len(job.get("description", "") or "")
    is_senior = any(kw in title.lower() for kw in ["高级", "资深", "专家", "架构"])
    prep_hours = 8  # 基础准备
    if is_senior:
        prep_hours += 6  # 架构设计+系统设计
    if jd_len > 200:
        prep_hours += 4  # 有详细 JD 可针对性准备
    if score.skill_match < 0.5:
        prep_hours += 8  # 匹配度低需要更多准备

    total_hours = skill_gap_hours + prep_hours

    # ── 回报：年薪涨幅 ──
    salary_avg = score.salary_avg or 0
    monthly_uplift = salary_avg - current_salary
    annual_uplift = monthly_uplift * 12  # 年化涨幅

    # 拿到 Offer 概率：基于匹配度+竞争度
    base_prob = 0.3  # 基础概率
    # 匹配度加成
    base_prob += score.skill_match * 0.3
    # 缺失关键技能扣分
    base_prob -= len(missing_critical) * 0.08
    # 大厂加成（面试规范）
    if score.is_big_tech:
        base_prob += 0.05
    # 数据质量扣分（JD 质量差说明可能不是真招）
    if score.data_quality < 0.5:
        base_prob -= 0.1
    # 经验匹配加成
    exp = job.get("experience", "") or ""
    if "5-10" in exp or "3-5" in exp:
        base_prob += 0.05  # 经验匹配

    offer_prob = max(0.05, min(0.8, base_prob))
    expected_value = annual_uplift * offer_prob

    # ── ROI 计算 ──
    # 假设时薪 = 当前月薪 / 22 / 8（约 ¥74/h for ¥13K）
    hourly_cost = max(50, current_salary / 22 / 8)
    total_cost = total_hours * hourly_cost
    roi_ratio = expected_value / total_cost if total_cost > 0 else 0

    # ROI 标签
    if roi_ratio > 20:
        roi_label = "🟢 高 ROI"
        recommendation = "强烈建议投入时间准备，预期回报远超投入"
    elif roi_ratio > 8:
        roi_label = "🔵 中等 ROI"
        recommendation = "值得准备，回报合理"
    elif roi_ratio > 2:
        roi_label = "🟡 低 ROI"
        recommendation = "可以尝试，但投入产出比不高"
    else:
        roi_label = "🔴 负 ROI"
        recommendation = "投入时间可能不划算，建议优先考虑其他岗位"

    # 技能差距详情
    skill_gap_detail = []
    for sk in missing:
        hours = SKILL_LEARNING_HOURS.get(sk, 15)
        is_critical = sk in missing_critical
        skill_gap_detail.append({
            "skill": sk,
            "hours": str(hours),
            "priority": "🔴 关键" if is_critical else "🟡 加分",
            "advice": f"重点补齐 {sk}（约 {hours}h）" if is_critical else f"有余力时学习 {sk}（约 {hours}h）",
        })

    return InterviewROI(
        job_id=job_id, title=title, company_name=company,
        skill_gap_hours=skill_gap_hours, prep_hours=prep_hours, total_hours=total_hours,
        salary_uplift=annual_uplift, offer_probability=offer_prob, expected_value=expected_value,
        roi_ratio=roi_ratio, roi_label=roi_label, recommendation=recommendation,
        missing_skills_critical=missing_critical, missing_skills_nice=missing_nice,
        skill_gap_detail=skill_gap_detail,
    )
