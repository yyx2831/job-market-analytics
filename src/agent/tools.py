"""
tools.py — Agent 可调用的工具集

每个工具:
1. 有清晰的 docstring（LLM 据此决定是否调用）
2. 输入/输出都是结构化的
3. 直接查询 SQLite，不需要 RAG
"""
import sqlite3
import json
import numpy as np
from typing import Dict, List, Optional
from collections import Counter
from pathlib import Path

# 复用项目数据库
DB_PATH = "/Users/yangyuxiao/codes/job-market-analytics/data/processed/jobs.db"


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ============================================================
# 工具 1：搜索岗位
# ============================================================
def search_jobs(
    city: str = "",
    keyword: str = "",
    experience: str = "",
    education: str = "",
    limit: int = 20,
) -> str:
    """
    搜索岗位，支持多条件筛选。

    Args:
        city: 城市名，如 "成都"。空字符串表示所有城市。
        keyword: 关键词，匹配岗位名称或技能。空字符串表示不限。
        experience: 经验要求筛选，如 "3-5年"。空字符串表示不限。
        education: 学历要求筛选，如 "本科"。空字符串表示不限。
        limit: 返回条数，默认 20。
    """
    conn = _get_conn()
    cur = conn.cursor()

    query = """
        SELECT title, company_name, city, salary_avg, salary_text,
               experience, education, skills, source, publish_time
        FROM jobs WHERE is_active = 1
    """
    params: list = []

    if city:
        query += " AND city = ?"
        params.append(city)
    if keyword:
        query += " AND (title LIKE ? OR skills LIKE ?)"
        kw = f"%{keyword}%"
        params.extend([kw, kw])
    if experience:
        query += " AND experience = ?"
        params.append(experience)
    if education:
        query += " AND education = ?"
        params.append(education)

    query += " ORDER BY salary_avg DESC LIMIT ?"
    params.append(limit)

    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()

    if not rows:
        return f"未找到匹配岗位 (city={city or '全国'}, keyword={keyword or '不限'})"

    results = []
    for r in rows:
        results.append(
            f"【{r['company_name']}】{r['title']} | "
            f"城市：{r['city']} | 薪资：{r['salary_text'] or '面议'} "
            f"(¥{r['salary_avg'] or 0:,.0f}/月) | "
            f"经验：{r['experience'] or '不限'} | "
            f"学历：{r['education'] or '不限'} | "
            f"技能：{(r['skills'] or '')[:80]} | "
            f"来源：{r['source'] or ''}"
        )

    return f"找到 {len(rows)} 条岗位：\n" + "\n".join(results)


# ============================================================
# 工具 2：薪资统计
# ============================================================
def salary_stats(city: str = "", keyword: str = "") -> str:
    """
    统计指定城市和关键词的岗位薪资分布。

    Args:
        city: 城市名，如 "成都"。空字符串表示全国。
        keyword: 关键词，如 "Python"。空字符串表示不限。
    """
    conn = _get_conn()
    cur = conn.cursor()

    query = "SELECT salary_avg FROM jobs WHERE is_active = 1 AND salary_avg > 0"
    params: list = []

    if city:
        query += " AND city = ?"
        params.append(city)
    if keyword:
        query += " AND (title LIKE ? OR skills LIKE ?)"
        kw = f"%{keyword}%"
        params.extend([kw, kw])

    cur.execute(query, params)
    salaries = [r[0] for r in cur.fetchall()]
    conn.close()

    if not salaries:
        return f"无薪资数据 (city={city or '全国'}, keyword={keyword or '不限'})"

    arr = np.array(salaries)
    return (
        f"薪资统计（{len(salaries)} 条, city={city or '全国'}, keyword={keyword or '不限'}）：\n"
        f"  平均：¥{np.mean(arr):,.0f}/月\n"
        f"  中位：¥{np.median(arr):,.0f}/月\n"
        f"  P25：¥{np.percentile(arr, 25):,.0f}/月\n"
        f"  P75：¥{np.percentile(arr, 75):,.0f}/月\n"
        f"  P90：¥{np.percentile(arr, 90):,.0f}/月\n"
        f"  范围：¥{np.min(arr):,.0f} ~ ¥{np.max(arr):,.0f}/月"
    )


# ============================================================
# 工具 3：技能需求分析
# ============================================================
def skill_analysis(city: str = "", keyword: str = "", top_n: int = 20) -> str:
    """
    分析指定城市和关键词的技能需求排名。

    Args:
        city: 城市名。空字符串表示全国。
        keyword: 关键词。空字符串表示不限。
        top_n: 返回前 N 个技能，默认 20。
    """
    conn = _get_conn()
    cur = conn.cursor()

    query = "SELECT skills FROM jobs WHERE is_active = 1 AND skills IS NOT NULL AND skills != '' AND skills != '[]'"
    params: list = []

    if city:
        query += " AND city = ?"
        params.append(city)
    if keyword:
        query += " AND (title LIKE ? OR skills LIKE ?)"
        kw = f"%{keyword}%"
        params.extend([kw, kw])

    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()

    all_skills: List[str] = []
    for r in rows:
        raw = r[0]
        try:
            skills = json.loads(raw)
            if isinstance(skills, list):
                all_skills.extend(skills)
            else:
                all_skills.append(str(skills))
        except (json.JSONDecodeError, TypeError):
            all_skills.extend([s.strip() for s in raw.split(",") if s.strip()])

    if not all_skills:
        return "无技能数据"

    top = Counter(all_skills).most_common(top_n)

    result = f"技能需求 TOP {top_n}（city={city or '全国'}, keyword={keyword or '不限'}）：\n"
    for i, (skill, count) in enumerate(top):
        result += f"  {i+1}. {skill}：{count} 次\n"

    return result.rstrip()


# ============================================================
# 工具 4：城市对比
# ============================================================
def city_comparison(keyword: str = "") -> str:
    """
    对比各城市的岗位数量和薪资水平。

    Args:
        keyword: 关键词筛选。空字符串表示所有岗位。
    """
    conn = _get_conn()
    cur = conn.cursor()

    query = """
        SELECT city, COUNT(*) as count, AVG(salary_avg) as avg_salary,
               MAX(salary_avg) as max_salary, MIN(salary_avg) as min_salary
        FROM jobs WHERE is_active = 1 AND salary_avg > 0
    """
    params: list = []

    if keyword:
        query += " AND (title LIKE ? OR skills LIKE ?)"
        kw = f"%{keyword}%"
        params.extend([kw, kw])

    query += " GROUP BY city HAVING count >= 5 ORDER BY avg_salary DESC LIMIT 15"

    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()

    if not rows:
        return "无城市对比数据"

    result = "城市薪资对比（按均薪降序）：\n"
    result += f"{'城市':<8} {'岗位数':>6} {'均薪':>10} {'最高':>10} {'最低':>10}\n"
    result += "-" * 50 + "\n"
    for r in rows:
        result += (
            f"{r['city']:<8} {r['count']:>6} "
            f"¥{r['avg_salary']:>9,.0f} "
            f"¥{r['max_salary']:>9,.0f} "
            f"¥{r['min_salary']:>9,.0f}\n"
        )

    return result.rstrip()


# ============================================================
# 工具 5：岗位推荐
# ============================================================
def recommend_jobs(skills: str, city: str = "成都", top_n: int = 10) -> str:
    """
    基于用户技能推荐匹配岗位。

    Args:
        skills: 逗号分隔的技能列表，如 "Python,SQL,机器学习"
        city: 目标城市，默认 "成都"
        top_n: 返回条数，默认 10
    """
    conn = _get_conn()
    cur = conn.cursor()

    skill_list = [s.strip() for s in skills.split(",") if s.strip()]

    query = """
        SELECT id, title, company_name, city, district, salary_avg, salary_text,
               salary_min, salary_max, salary_months, experience, education,
               industry, company_size, financing_stage, skills, description,
               source, source_url, publish_time
        FROM jobs WHERE city = ? AND is_active = 1
        AND salary_avg > 0 AND skills IS NOT NULL AND skills != ''
    """
    cur.execute(query, (city,))
    rows = cur.fetchall()
    conn.close()

    if not rows:
        return f"{city} 无岗位数据"

    scored = []
    for r in rows:
        try:
            job_skills = set(json.loads(r["skills"])) if r["skills"] else set()
        except (json.JSONDecodeError, TypeError):
            job_skills = {s.strip() for s in (r["skills"] or "").split(",") if s.strip()}

        user_skills = set(skill_list)
        overlap = len(user_skills & job_skills)
        only_user = len(user_skills - job_skills)
        only_job = len(job_skills - user_skills)
        total_union = len(user_skills | job_skills)

        if total_union == 0:
            match_score = 0.0
        else:
            jaccard = overlap / total_union
            missing_penalty = (only_job / len(job_skills) * 0.3) if job_skills else 0
            match_score = max(0.0, jaccard - missing_penalty)

        salary_norm = min(r["salary_avg"], 50000) / 50000 if r["salary_avg"] else 0
        attractiveness = match_score * 0.7 + salary_norm * 0.3

        scored.append({
            "job_id": r["id"],
            "title": r["title"],
            "company": r["company_name"],
            "city": r["city"],
            "district": r["district"],
            "salary": r["salary_avg"],
            "salary_min": r["salary_min"],
            "salary_max": r["salary_max"],
            "salary_text": r["salary_text"],
            "salary_months": r["salary_months"],
            "experience": r["experience"],
            "education": r["education"],
            "industry": r["industry"],
            "company_size": r["company_size"],
            "financing_stage": r["financing_stage"],
            "skills": r["skills"],
            "description": r["description"],
            "source": r["source"],
            "source_url": r["source_url"],
            "publish_time": r["publish_time"],
            "match": match_score,
            "overlap": overlap,
            "only_job": only_job,
            "only_user": only_user,
            "attractiveness": attractiveness,
        })

    # 按综合吸引力排序
    scored.sort(key=lambda x: (x["match"], x["attractiveness"]), reverse=True)

    # 构造最佳推荐岗位分析
    best = scored[0] if scored else None
    others = scored[1:top_n] if scored else []

    result = f"基于技能 [{skills}] 的 {city} 岗位推荐：\n"
    result += "=" * 60 + "\n"

    if best:
        result += "🏆 最佳推荐岗位\n"
        result += "=" * 60 + "\n"
        result += f"  岗位名称：{best['title']}\n"
        result += f"  公司名称：{best['company']}\n"
        result += f"  工作地点：{best['city']}{best['district'] or ''}\n"
        result += f"  薪资范围：{best['salary_text']}\n"
        result += f"  平均月薪：¥{best['salary']:,.0f}/月\n"
        if best['salary_months']:
            result += f"  薪资月数：{best['salary_months']} 薪\n"
        result += f"  经验要求：{best['experience'] or '不限'}\n"
        result += f"  学历要求：{best['education'] or '不限'}\n"
        result += f"  匹配度：{best['match']:.0%}（{best['overlap']} 个技能重合，{best['only_job']} 个待补技能）\n"
        result += f"  行业：{best['industry'] or '未标注'}\n"
        result += f"  公司规模：{best['company_size'] or '未标注'}\n"
        result += f"  融资阶段：{best['financing_stage'] or '未标注'}\n"
        result += f"  已具备技能：{', '.join(sorted(set(skill_list) & set(json.loads(best['skills']) if best['skills'] else []))) or '无'}\n"
        result += f"  岗位所需技能：{best['skills']}\n"
        result += f"  建议补强技能：{', '.join(sorted(set(json.loads(best['skills']) if best['skills'] else []) - set(skill_list))) or '无'}\n"
        result += f"  数据来源：{best['source'] or '未知'}\n"
        result += f"  发布时间：{best['publish_time'] or '未知'}\n"
        if best['source_url']:
            result += f"  职位链接：{best['source_url']}\n"
        if best['description']:
            desc = best['description'].replace('\n', ' ')[:300]
            result += f"  职位简介：{desc}{'...' if len(best['description']) > 300 else ''}\n"
        result += "\n"

    result += f"📋 其他推荐岗位 TOP {top_n}：\n"
    result += "-" * 60 + "\n"
    for i, job in enumerate(others[:top_n-1]):
        missing_info = f"（还需 {job['only_job']} 项）" if job['only_job'] > 0 else ""
        result += (
            f"  {i+1}. {job['title']} @ {job['company']}\n"
            f"     薪资：{job['salary_text']} (¥{job['salary']:,.0f}/月)\n"
            f"     匹配度：{job['match']:.0%}（{job['overlap']} 个技能重合{missing_info}）\n"
            f"     经验：{job['experience'] or '不限'} | 技能：{(job['skills'] or '')[:60]}\n"
        )

    return result.rstrip()


# ============================================================
# 工具 6：公司分析
# ============================================================
def company_analysis(city: str = "", top_n: int = 15) -> str:
    """
    分析哪些公司在招人最多，薪资水平如何。

    Args:
        city: 城市名。空字符串表示全国。
        top_n: 返回前 N 家公司，默认 15。
    """
    conn = _get_conn()
    cur = conn.cursor()

    query = """
        SELECT company_name, COUNT(*) as count,
               AVG(salary_avg) as avg_salary,
               GROUP_CONCAT(DISTINCT city) as cities
        FROM jobs WHERE is_active = 1
    """
    params: list = []

    if city:
        query += " AND city = ?"
        params.append(city)

    query += " GROUP BY company_name HAVING count >= 3 ORDER BY count DESC LIMIT ?"
    params.append(top_n)

    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()

    if not rows:
        return "无公司分析数据"

    result = f"招聘最多公司 TOP {top_n}（city={city or '全国'}）：\n"
    for i, r in enumerate(rows):
        avg_sal = f"¥{r['avg_salary']:,.0f}/月" if r['avg_salary'] and r['avg_salary'] > 0 else "面议"
        result += (
            f"  {i+1}. {r['company_name']}：{r['count']} 个岗位 | "
            f"均薪 {avg_sal} | 城市：{r['cities'] or '-'}\n"
        )

    return result.rstrip()


# ============================================================
# 工具 7：RAG 语义搜索
# ============================================================
def rag_search(question: str, city: str = "成都") -> str:
    """
    用自然语言语义搜索岗位（基于 RAG 向量检索）。
    适合模糊查询、自然语言提问，如 "有AI大模型经验的岗位"。

    Args:
        question: 自然语言问题，如 "有哪些招AI算法工程师的岗位？"
        city: 城市筛选，默认 "成都"。空字符串表示全国。
    """
    try:
        from src.rag.rag_chain import build_rag_chain

        chain = build_rag_chain(city=city or None)
        return chain.invoke(question)
    except Exception as e:
        return f"RAG 搜索暂时不可用：{e}"


# ============================================================
# 工具注册表 — Ollama tool calling 格式
# ============================================================
TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "search_jobs",
            "description": "搜索岗位，支持按城市、关键词、经验、学历筛选。返回岗位列表（公司、薪资、技能等）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "城市名，如 成都。空字符串=全国。"},
                    "keyword": {"type": "string", "description": "关键词，匹配岗位名称或技能。空字符串=不限。"},
                    "experience": {"type": "string", "description": "经验要求，如 3-5年。空字符串=不限。"},
                    "education": {"type": "string", "description": "学历要求，如 本科。空字符串=不限。"},
                    "limit": {"type": "integer", "description": "返回条数，默认 20。"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "salary_stats",
            "description": "统计指定城市和关键词的岗位薪资分布（平均、中位、P25/P75/P90、范围）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "城市名，如 成都。空字符串=全国。"},
                    "keyword": {"type": "string", "description": "关键词，如 Python。空字符串=不限。"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "skill_analysis",
            "description": "分析指定城市和关键词的技能需求排名（出现频次 TOP N）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "城市名。空字符串=全国。"},
                    "keyword": {"type": "string", "description": "关键词。空字符串=不限。"},
                    "top_n": {"type": "integer", "description": "返回前 N 个技能，默认 20。"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "city_comparison",
            "description": "对比各城市的岗位数量和薪资水平（按均薪降序排列）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "关键词筛选。空字符串=所有岗位。"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_jobs",
            "description": "基于用户技能推荐匹配岗位，按匹配度和薪资排序。",
            "parameters": {
                "type": "object",
                "properties": {
                    "skills": {"type": "string", "description": "逗号分隔的技能列表，如 Python,SQL,机器学习"},
                    "city": {"type": "string", "description": "目标城市，默认 成都。"},
                    "top_n": {"type": "integer", "description": "返回条数，默认 10。"},
                },
            },
            "required": ["skills"],
        },
    },
    {
        "type": "function",
        "function": {
            "name": "company_analysis",
            "description": "分析哪些公司招聘最多，薪资水平如何。",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "城市名。空字符串=全国。"},
                    "top_n": {"type": "integer", "description": "返回前 N 家公司，默认 15。"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rag_search",
            "description": "用自然语言语义搜索岗位（RAG 向量检索）。适合模糊查询，如 '有AI大模型经验的岗位'。",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string", "description": "自然语言问题。"},
                    "city": {"type": "string", "description": "城市筛选，默认 成都。空字符串=全国。"},
                },
            },
            "required": ["question"],
        },
    },
]

# 函数映射
TOOL_FUNCTIONS = {
    "search_jobs": search_jobs,
    "salary_stats": salary_stats,
    "skill_analysis": skill_analysis,
    "city_comparison": city_comparison,
    "recommend_jobs": recommend_jobs,
    "company_analysis": company_analysis,
    "rag_search": rag_search,
}
