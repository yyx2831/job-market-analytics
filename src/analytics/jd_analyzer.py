"""JD 深度分析引擎 — 从岗位描述中提取隐藏技能、软技能、工作内容。

功能:
  1. JD 文本预处理（清洗/分句）
  2. 技能实体提取（词典匹配 + TF-IDF 候选发现）
  3. 软技能识别
  4. 工作内容标签化
  5. 技能共现矩阵 → 职业路径推理
  6. 技能缺口分析（从初级到高级的技能演进路径）

用法:
  from src.analytics.jd_analyzer import JDAnalyzer
  analyzer = JDAnalyzer(db_path)
  result = analyzer.analyze_jd(job_id=12345)
  path = analyzer.career_path("Python", current_skills=["Python","MySQL","Docker"])
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd

# ── 扩展技能词典 ──────────────────────────────────────────────────────

# 从 JD 中发现的隐藏技能（补充 skill_extractor.py 的 KNOWN_SKILLS）
EXTENDED_SKILLS: dict[str, list[str]] = {
    # 编程语言
    "Python": ["python", "py3", "cpython"],
    "Java": ["java", "jdk", "jvm"],
    "Go": ["go", "golang", "go语言"],
    "C++": ["c++", "cpp", "c/c++"],
    "Rust": ["rust", "rust语言"],
    "Kotlin": ["kotlin"],
    "Scala": ["scala"],
    "TypeScript": ["typescript", "ts"],
    "JavaScript": ["javascript", "js", "es6"],
    "PHP": ["php", "laravel", "thinkphp"],
    "Shell": ["shell", "bash", "sh脚本"],
    "SQL": ["sql", "t-sql", "pl/sql"],
    # 前端
    "React": ["react", "reactjs", "react.js", "hooks"],
    "Vue": ["vue", "vue.js", "vue3", "vuex", "pinia"],
    "Angular": ["angular", "ng"],
    "Next.js": ["next.js", "nextjs", "next"],
    "HTML/CSS": ["html", "css", "html5", "css3", "sass", "less", "tailwind"],
    "Webpack": ["webpack", "vite", "rollup"],
    "Node.js": ["node.js", "nodejs", "node", "express", "koa", "nest.js", "nestjs"],
    "小程序": ["小程序", "微信小程序", "uni-app", "taro"],
    # 后端框架
    "Spring": ["spring", "spring boot", "springboot", "spring cloud", "springcloud", "ioc", "aop"],
    "Django": ["django", "drf", "django rest"],
    "FastAPI": ["fastapi", "fast api"],
    "Flask": ["flask"],
    "MyBatis": ["mybatis", "mybatis-plus"],
    "gRPC": ["grpc", "protobuf", "proto"],
    "GraphQL": ["graphql", "apollo"],
    "RESTful": ["restful", "rest api", "restful api"],
    # 数据库
    "MySQL": ["mysql", "innodb"],
    "PostgreSQL": ["postgresql", "postgres", "pg"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis", "缓存"],
    "Elasticsearch": ["elasticsearch", "es", "elastic"],
    "ClickHouse": ["clickhouse", "ck"],
    "Oracle": ["oracle", "plsql"],
    "TiDB": ["tidb"],
    "Doris": ["doris", "apache doris"],
    "HBase": ["hbase"],
    "Neo4j": ["neo4j", "图数据库"],
    # 大数据
    "Hadoop": ["hadoop", "hdfs", "mapreduce"],
    "Spark": ["spark", "pyspark", "spark sql"],
    "Flink": ["flink", "flink sql"],
    "Kafka": ["kafka", "消息队列"],
    "Hive": ["hive", "hql"],
    "Airflow": ["airflow", "dag"],
    "Pulsar": ["pulsar"],
    "数据仓库": ["数据仓库", "数仓", "olap", "oltp", "维度建模"],
    "ETL": ["etl", "数据清洗", "数据集成"],
    # AI/ML
    "深度学习": ["深度学习", "deep learning", "神经网络", "cnn", "rnn", "lstm"],
    "机器学习": ["机器学习", "machine learning", "ml"],
    "NLP": ["nlp", "自然语言处理", "文本分类", "命名实体识别", "ner", "文本生成"],
    "CV": ["cv", "计算机视觉", "目标检测", "图像识别", "ocr", "图像分割"],
    "PyTorch": ["pytorch", "torch"],
    "TensorFlow": ["tensorflow", "tf", "tf2"],
    "Keras": ["keras"],
    "Transformer": ["transformer", "attention", "bert", "gpt", "self-attention"],
    "LLM": ["llm", "大模型", "大语言模型", "chatgpt", "gpt-4", "glm", "llama"],
    "RAG": ["rag", "检索增强", "检索增强生成"],
    "AIGC": ["aigc", "生成式ai", "生成式人工智能"],
    "LangChain": ["langchain", "langchain.ai"],
    "向量数据库": ["向量数据库", "chroma", "pinecone", "milvus", "weaviate", "faiss"],
    "推荐系统": ["推荐系统", "协同过滤", "召回", "排序", "ctr"],
    "强化学习": ["强化学习", "reinforcement learning", "rl", "rlhf", "ppo"],
    # DevOps/云
    "Docker": ["docker", "容器化", "容器"],
    "Kubernetes": ["kubernetes", "k8s", "helm", "istio", "服务网格"],
    "CI/CD": ["ci/cd", "jenkins", "gitlab ci", "github actions", "流水线"],
    "Terraform": ["terraform", "iac"],
    "AWS": ["aws", "ec2", "s3", "lambda", "eks"],
    "阿里云": ["阿里云", "ecs", "oss", "ack", "ram"],
    "Azure": ["azure", "aks"],
    "GCP": ["gcp", "gke"],
    "Prometheus": ["prometheus", "grafana", "监控"],
    "Nginx": ["nginx", "负载均衡"],
    "Linux": ["linux", "shell脚本", "centos", "ubuntu"],
    # 数据分析
    "数据分析": ["数据分析", "数据洞察", "商业分析"],
    "数据挖掘": ["数据挖掘", "data mining"],
    "数据可视化": ["数据可视化", "tableau", "power bi", "superset", "echarts"],
    "BI": ["bi", "商业智能", "finebi", "finereport"],
    "Pandas": ["pandas", "dataframe"],
    "NumPy": ["numpy", "ndarray"],
    "Scikit-learn": ["scikit-learn", "sklearn", "机器学习框架"],
    "Statsmodels": ["statsmodels", "统计建模"],
    # 测试
    "自动化测试": ["自动化测试", "selenium", "appium", "playwright", "cypress"],
    "性能测试": ["性能测试", "jmeter", "loadrunner", "压测"],
    "pytest": ["pytest", "unittest", "mock"],
    # 项目管理
    "项目管理": ["项目管理", "pmp", "prince2"],
    "敏捷开发": ["敏捷", "scrum", "kanban", "敏捷开发"],
    "需求分析": ["需求分析", "需求管理", "prd"],
    # 其他
    "微服务": ["微服务", "microservice", "service mesh"],
    "高并发": ["高并发", "高可用", "高吞吐"],
    "分布式": ["分布式", "分布式系统", "一致性", "cap"],
    "算法": ["算法", "数据结构", "leetcode"],
    "网络安全": ["网络安全", "渗透测试", "waf", "ids/ips"],
}

# 软技能词典
SOFT_SKILLS: dict[str, list[str]] = {
    "沟通能力": ["沟通", "表达", "协作", "团队合作", "跨部门"],
    "学习能力": ["学习能力", "快速学习", "自驱", "自我驱动", "好奇心"],
    "问题解决": ["问题解决", "排查", "定位", "分析问题", "解决问题"],
    "责任心": ["责任心", "负责", "担当", "owner"],
    "抗压能力": ["抗压", "压力", "高强度", "deadline"],
    "创新思维": ["创新", "创新性", "创造性", "创新思维"],
    "领导力": ["领导", "带领团队", "管理团队", "团队建设", "梯队建设"],
    "逻辑思维": ["逻辑", "逻辑思维", "抽象", "结构化思维"],
    "结果导向": ["结果导向", "目标导向", "交付", "落地"],
    "文档能力": ["文档", "技术文档", "撰写", "专利", "论文"],
}

# 工作内容标签
JOB_ACTIVITIES: dict[str, list[str]] = {
    "系统设计": ["系统设计", "架构设计", "技术方案", "概要设计", "详细设计"],
    "编码开发": ["编码", "开发", "实现", "编写代码", "功能开发"],
    "性能优化": ["性能优化", "调优", "性能调优", "慢查询", "优化响应"],
    "代码审查": ["代码审查", "code review", "cr"],
    "技术选型": ["技术选型", "技术评估", "方案对比"],
    "需求评审": ["需求评审", "需求分析", "需求拆解"],
    "线上运维": ["运维", "线上", "故障", "值班", "oncall", "on-call"],
    "数据建模": ["数据建模", "维度建模", "数据模型", "表设计"],
    "模型训练": ["模型训练", "训练", "微调", "fine-tune", "fine tune", "对齐"],
    "数据采集": ["数据采集", "爬虫", "数据抓取", "爬取"],
    "数据清洗": ["数据清洗", "数据预处理", "特征工程"],
    "报表开发": ["报表", "dashboard", "看板", "bi报表"],
    "接口开发": ["接口", "api", "接口文档", "swagger"],
    "测试保障": ["测试", "质量保障", "qa", "缺陷"],
    "项目管理": ["项目管理", "进度", "里程碑", "排期", "风险管理"],
    "技术分享": ["技术分享", "培训", "指导", "mentor", "导师"],
    "跨团队协作": ["跨团队", "跨部门", "协作"],
    "文档编写": ["文档", "技术文档", "设计文档", "用户文档"],
}


class JDAnalyzer:
    """JD 深度分析引擎。"""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self._cooccurrence: Optional[dict[str, dict[str, int]]] = None
        self._skill_freq: Optional[Counter] = None

    # ── 单条 JD 分析 ──────────────────────────────────────────────

    def analyze_jd(self, job_id: int) -> dict[str, Any]:
        """分析单条岗位的 JD。"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        conn.close()

        if not row:
            return {"error": f"Job {job_id} not found"}

        job = dict(row)
        desc = job.get("description") or ""
        title = job.get("title") or ""
        skills_raw = job.get("skills") or ""

        # 解析已有技能
        try:
            existing_skills = json.loads(skills_raw) if skills_raw else []
        except (json.JSONDecodeError, TypeError):
            existing_skills = [s.strip() for s in skills_raw.split(",") if s.strip()]

        # 从 JD 中提取技能
        text = f"{title} {desc}"
        found_skills = self._extract_skills_from_text(text)
        soft_skills = self._extract_soft_skills(text)
        activities = self._extract_activities(text)

        # 合并技能（已有 + JD 发现的）
        all_skills = set(existing_skills)
        new_skills = []
        for skill in found_skills:
            if skill not in all_skills:
                new_skills.append(skill)
                all_skills.add(skill)

        # 薪资信息
        salary = job.get("salary_text") or ""
        if not salary and job.get("salary_avg"):
            salary = f"¥{job['salary_avg']/1000:.0f}K/月"

        return {
            "job_id": job_id,
            "title": title,
            "company": job.get("company_name", ""),
            "city": job.get("city", ""),
            "salary": salary,
            "experience": job.get("experience", ""),
            "education": job.get("education", ""),
            "existing_skills": existing_skills,
            "jd_extracted_skills": found_skills,
            "new_skills_from_jd": new_skills,
            "all_skills": sorted(all_skills),
            "soft_skills": soft_skills,
            "activities": activities,
            "jd_length": len(desc),
            "jd_summary": self._summarize_jd(desc),
        }

    # ── 批量分析 ──────────────────────────────────────────────────

    def batch_analyze(self, city: str | None = None, source: str | None = None,
                      limit: int = 500) -> dict[str, Any]:
        """批量分析 JD，构建技能共现矩阵。"""
        conn = sqlite3.connect(str(self.db_path))

        clauses = ["is_active=1", "description IS NOT NULL AND description != ''"]
        params: list[Any] = []
        if city:
            clauses.append("city = ?")
            params.append(city)
        if source:
            clauses.append("source = ?")
            params.append(source)

        sql = f"""
            SELECT id, title, description, skills, city, salary_avg, experience, education
            FROM jobs WHERE {' AND '.join(clauses)}
            ORDER BY crawl_time DESC LIMIT ?
        """
        params.append(limit)

        rows = conn.execute(sql, params).fetchall()
        conn.close()

        # 提取所有 JD 的技能
        all_skills_per_job: list[set[str]] = []
        all_activities: Counter = Counter()
        all_soft_skills: Counter = Counter()
        skill_counter: Counter = Counter()

        for row in rows:
            text = f"{row[1]} {row[2]}"
            skills = set(self._extract_skills_from_text(text))

            # 合并已有技能
            try:
                existing = json.loads(row[3]) if row[3] else []
                skills.update(s.strip() for s in existing if s.strip())
            except (json.JSONDecodeError, TypeError):
                pass

            all_skills_per_job.append(skills)
            for s in skills:
                skill_counter[s] += 1

            for act in self._extract_activities(text):
                all_activities[act] += 1

            for ss in self._extract_soft_skills(text):
                all_soft_skills[ss] += 1

        # 构建共现矩阵
        cooccurrence: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for skills_set in all_skills_per_job:
            skills_list = sorted(skills_set)
            for i, s1 in enumerate(skills_list):
                for s2 in skills_list[i+1:]:
                    cooccurrence[s1][s2] += 1
                    cooccurrence[s2][s1] += 1

        self._cooccurrence = {k: dict(v) for k, v in cooccurrence.items()}
        self._skill_freq = skill_counter

        # TOP 技能
        top_skills = skill_counter.most_common(50)

        # 薪资-技能关联
        skill_salary: dict[str, list[float]] = defaultdict(list)
        conn = sqlite3.connect(str(self.db_path))
        for row in rows:
            skills = set(self._extract_skills_from_text(f"{row[1]} {row[2]}"))
            try:
                existing = json.loads(row[3]) if row[3] else []
                skills.update(s.strip() for s in existing if s.strip())
            except (json.JSONDecodeError, TypeError):
                pass

            salary = row[5]
            if salary and salary > 0:
                for s in skills:
                    skill_salary[s].append(salary)
        conn.close()

        skill_avg_salary = {
            s: round(np.mean(sals), 0)
            for s, sals in skill_salary.items()
            if len(sals) >= 5  # 至少 5 个样本
        }
        top_salary_skills = sorted(skill_avg_salary.items(), key=lambda x: x[1], reverse=True)[:20]

        return {
            "total_analyzed": len(rows),
            "skill_frequency": top_skills,
            "skill_cooccurrence": {k: dict(sorted(v.items(), key=lambda x: x[1], reverse=True)[:10])
                                    for k, v in list(cooccurrence.items())[:50]},
            "top_activities": all_activities.most_common(15),
            "top_soft_skills": all_soft_skills.most_common(10),
            "top_salary_skills": top_salary_skills,
        }

    # ── 职业路径规划 ──────────────────────────────────────────────

    def career_path(self, direction: str = "Python",
                    current_skills: list[str] | None = None,
                    target_salary: int = 0) -> dict[str, Any]:
        """基于技能共现矩阵推理职业路径。

        Args:
            direction: 方向关键词（如 "Python", "数据", "前端"）
            current_skills: 当前已有技能
            target_salary: 目标月薪（0=不限）

        Returns:
            职业路径建议
        """
        if current_skills is None:
            current_skills = []

        # 如果没有预计算的共现矩阵，现场计算
        if self._cooccurrence is None or self._skill_freq is None:
            self.batch_analyze(city="成都", limit=1000)

        current_set = {s.lower() for s in current_skills}

        # 找到方向相关的高频技能
        # 1. 先找直接包含方向关键词的技能
        direction_skills = []
        for skill, freq in self._skill_freq.most_common(200):
            if direction.lower() in skill.lower():
                direction_skills.append((skill, freq))

        # 2. 通过共现矩阵扩展：找到与方向技能共现最强的技能
        if direction_skills:
            expanded = set(s[0] for s in direction_skills)
            for skill, _ in direction_skills[:5]:
                if skill in self._cooccurrence:
                    for related, cnt in sorted(self._cooccurrence[skill].items(),
                                               key=lambda x: x[1], reverse=True)[:15]:
                        expanded.add(related)
            # 从全局频率中取这些扩展技能的频率
            for skill in expanded:
                if skill not in dict(direction_skills) and skill in self._skill_freq:
                    direction_skills.append((skill, self._skill_freq[skill]))

        # 3. 如果还是太少，用全局 TOP 技能补全
        if len(direction_skills) < 10:
            existing = set(s[0] for s in direction_skills)
            for skill, freq in self._skill_freq.most_common(30):
                if skill not in existing:
                    direction_skills.append((skill, freq))
                    existing.add(skill)

        # 分类：已有 vs 缺失
        have = []
        missing = []
        for skill, freq in direction_skills:
            if skill.lower() in current_set:
                have.append({"skill": skill, "frequency": freq})
            else:
                # 找共现最高的技能
                related = []
                if skill in self._cooccurrence:
                    related = sorted(self._cooccurrence[skill].items(),
                                     key=lambda x: x[1], reverse=True)[:5]
                missing.append({
                    "skill": skill,
                    "frequency": freq,
                    "co_occurs_with": related,
                })

        # 推荐学习路径（按共现强度排序）
        learning_path = []
        for m in missing[:10]:
            # 计算与已有技能的共现强度
            overlap_score = 0
            for h in current_skills:
                if h in self._cooccurrence and m["skill"] in self._cooccurrence[h]:
                    overlap_score += self._cooccurrence[h][m["skill"]]
            learning_path.append({
                "skill": m["skill"],
                "frequency": m["frequency"],
                "overlap_with_current": overlap_score,
                "priority": "高" if overlap_score > 5 else ("中" if overlap_score > 0 else "低"),
            })

        learning_path.sort(key=lambda x: (x["overlap_with_current"], x["frequency"]), reverse=True)

        return {
            "direction": direction,
            "current_skills": current_skills,
            "market_top_skills": direction_skills[:15],
            "skills_you_have": have,
            "skills_to_learn": learning_path[:8],
            "total_market_skills": len(direction_skills),
            "coverage_pct": round(len(have) / max(len(direction_skills), 1) * 100, 1),
        }

    # ── 内部方法 ──────────────────────────────────────────────────

    def _extract_skills_from_text(self, text: str) -> list[str]:
        """从文本中提取技能。"""
        text_lower = text.lower()
        found = set()

        for canonical, aliases in EXTENDED_SKILLS.items():
            for alias in aliases:
                if alias.lower() in text_lower:
                    found.add(canonical)
                    break

        return sorted(found)

    def _extract_soft_skills(self, text: str) -> list[str]:
        """识别软技能。"""
        text_lower = text.lower()
        found = set()

        for canonical, keywords in SOFT_SKILLS.items():
            for kw in keywords:
                if kw in text or kw.lower() in text_lower:
                    found.add(canonical)
                    break

        return sorted(found)

    def _extract_activities(self, text: str) -> list[str]:
        """识别工作内容标签。"""
        text_lower = text.lower()
        found = set()

        for label, keywords in JOB_ACTIVITIES.items():
            for kw in keywords:
                if kw in text or kw.lower() in text_lower:
                    found.add(label)
                    break

        return sorted(found)

    def _summarize_jd(self, desc: str, max_sentences: int = 3) -> str:
        """简单 JD 摘要（提取前几句）。"""
        if not desc:
            return ""

        # 按句号/分号/换行分句
        sentences = re.split(r'[。；;\n]', desc)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 10]

        return " | ".join(sentences[:max_sentences])


if __name__ == "__main__":
    # 测试
    import sys
    ROOT = Path(__file__).resolve().parents[2]
    db = ROOT / "data" / "processed" / "jobs.db"

    analyzer = JDAnalyzer(db)

    # 批量分析成都市场
    print("=" * 60)
    print("📊 成都 JD 批量分析")
    print("=" * 60)

    result = analyzer.batch_analyze(city="成都", limit=500)
    print(f"分析岗位: {result['total_analyzed']} 条")
    print(f"\nTOP 15 技能:")
    for skill, cnt in result["skill_frequency"][:15]:
        print(f"  {skill}: {cnt}")

    print(f"\nTOP 10 工作内容:")
    for act, cnt in result["top_activities"][:10]:
        print(f"  {act}: {cnt}")

    print(f"\nTOP 10 软技能:")
    for ss, cnt in result["top_soft_skills"][:10]:
        print(f"  {ss}: {cnt}")

    print(f"\nTOP 10 高薪技能:")
    for skill, salary in result["top_salary_skills"][:10]:
        print(f"  {skill}: ¥{salary:,.0f}/月")

    # 职业路径
    print("\n" + "=" * 60)
    print("🛤️ 职业路径规划: Python 方向")
    print("=" * 60)

    path = analyzer.career_path("Python", current_skills=["Python", "MySQL", "Linux"])
    print(f"当前技能: {path['current_skills']}")
    print(f"市场覆盖: {path['coverage_pct']}%")
    print(f"\n已有技能:")
    for s in path["skills_you_have"]:
        print(f"  ✅ {s['skill']} (市场出现 {s['frequency']} 次)")
    print(f"\n推荐学习路径:")
    for s in path["skills_to_learn"]:
        print(f"  📚 {s['skill']} (优先级: {s['priority']}, 市场出现 {s['frequency']} 次)")
