"""求职助手 — JD 智能解读 + 简历定制建议 + 面试准备。

能力:
  1. JD 智能解读 — 输入 JD 文本 → 提取核心要求/加分项/面试方向
  2. 简历定制建议 — 输入简历+JD → 生成针对性修改建议
  3. 面试题生成 — 从 JD 技能组合生成可能的面试题 + 参考方向
  4. 技能差距分析 — 简历技能 vs JD 要求的差距 + 补齐建议

用法:
  from src.analytics.career_copilot import CareerCopilot
  copilot = CareerCopilot()
  result = copilot.analyze_jd(jd_text="...")
  result = copilot.optimize_resume(resume_text="...", jd_text="...")
  result = copilot.generate_interview_questions(jd_text="...", skills=["Python"])
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Optional

import numpy as np

from src.analytics.salary_advisor import SalaryAdvisor


# ── 技能别名词典 ──────────────────────────────────────────────
SKILL_ALIASES = {
    # Python 生态
    "python3": "Python", "py": "Python",
    "django": "Django", "flask": "Flask", "fastapi": "FastAPI",
    "pandas": "Pandas", "numpy": "NumPy", "scikit-learn": "Scikit-learn",
    "tensorflow": "TensorFlow", "pytorch": "PyTorch", "keras": "Keras",
    # 前端
    "javascript": "JavaScript", "js": "JavaScript", "typescript": "TypeScript", "ts": "TypeScript",
    "react": "React", "vue": "Vue", "angular": "Angular",
    "html5": "HTML", "css3": "CSS",
    # 后端
    "java": "Java", "spring": "Spring", "springboot": "Spring Boot", "spring boot": "Spring Boot",
    "mybatis": "MyBatis", "go": "Go", "golang": "Go",
    "node": "Node.js", "nodejs": "Node.js",
    # 数据库
    "mysql": "MySQL", "postgresql": "PostgreSQL", "postgres": "PostgreSQL",
    "redis": "Redis", "mongodb": "MongoDB", "elasticsearch": "Elasticsearch",
    "sql": "SQL", "nosql": "NoSQL",
    # 运维/云
    "docker": "Docker", "kubernetes": "Kubernetes", "k8s": "Kubernetes",
    "aws": "AWS", "aliyun": "阿里云", "azure": "Azure",
    "nginx": "Nginx", "tomcat": "Tomcat",
    "ci/cd": "CI/CD", "jenkins": "Jenkins", "gitlab": "GitLab",
    # 大数据
    "hadoop": "Hadoop", "hive": "Hive", "spark": "Spark", "kafka": "Kafka", "flink": "Flink",
    # AI/ML
    "machine learning": "机器学习", "ml": "机器学习",
    "deep learning": "深度学习", "dl": "深度学习",
    "nlp": "NLP", "自然语言处理": "NLP",
    "cv": "计算机视觉", "计算机视觉": "计算机视觉",
    "llm": "大语言模型", "大模型": "大语言模型",
    "rag": "RAG", "agent": "Agent",
    # 通用
    "linux": "Linux", "git": "Git",
    "微服务": "微服务架构", "microservice": "微服务架构",
    "高并发": "高并发", "分布式": "分布式系统",
}

# ── 面试题库模板 ──────────────────────────────────────────────
INTERVIEW_QUESTIONS = {
    "Python": [
        ("Python 的 GIL 是什么？如何绕过 GIL 限制？", "基础"),
        ("Python 中多线程 vs 多进程 vs 协程的适用场景？", "基础"),
        ("装饰器的原理和应用场景，写一个带参数的装饰器", "中级"),
        ("Python 内存管理和垃圾回收机制？", "中级"),
        ("asyncio 的事件循环原理？async/await 的底层实现？", "高级"),
        ("元类 (metaclass) 的作用和应用场景？", "高级"),
        ("描述 Python 的 MRO (方法解析顺序)？C3 线性化算法？", "高级"),
    ],
    "Docker": [
        ("Docker 的核心原理：namespace 和 cgroup？", "中级"),
        ("Dockerfile 最佳实践：多阶段构建、缓存优化？", "中级"),
        ("Docker 网络模式有哪些？如何选择？", "中级"),
        ("Docker volume vs bind mount 的区别？", "基础"),
        ("如何优化 Docker 镜像大小？", "中级"),
    ],
    "Kubernetes": [
        ("K8s 的核心组件有哪些？各自的作用？", "中级"),
        ("Pod 的生命周期？Init Container 的作用？", "中级"),
        ("Service 的类型有哪些？Ingress 的原理？", "中级"),
        ("HPA (水平 Pod 自动扩缩容) 的原理和配置？", "高级"),
        ("K8s 调度器如何工作？节点亲和性和污点/容忍？", "高级"),
    ],
    "FastAPI": [
        ("FastAPI 相比 Flask/Django 的优势？", "基础"),
        ("FastAPI 的依赖注入系统？", "中级"),
        ("Pydantic 模型验证的原理？v2 有什么改进？", "中级"),
        ("FastAPI 中间件的实现和执行顺序？", "中级"),
        ("如何做 FastAPI 的异步数据库操作？", "高级"),
    ],
    "SQL": [
        ("SQL JOIN 的几种类型？LEFT JOIN vs RIGHT JOIN？", "基础"),
        ("索引的原理？什么时候该建索引？", "中级"),
        ("SQL 执行计划怎么看？如何优化慢查询？", "高级"),
        ("事务隔离级别？MVCC 的原理？", "高级"),
        ("如何处理 SQL 注入？ORM vs 原生 SQL 的选择？", "中级"),
    ],
    "Redis": [
        ("Redis 的数据结构有哪些？各自的应用场景？", "基础"),
        ("Redis 持久化：RDB vs AOF？如何选择？", "中级"),
        ("Redis 的过期策略和内存淘汰策略？", "中级"),
        ("Redis 集群方案：主从 vs 哨兵 vs Cluster？", "高级"),
        ("缓存雪崩、缓存穿透、缓存击穿的区别和解决方案？", "高级"),
    ],
    "机器学习": [
        ("过拟合和欠拟合的区别？如何解决？", "基础"),
        ("常见的激活函数有哪些？ReLU 的优缺点？", "中级"),
        ("梯度消失和梯度爆炸的原因和解决方案？", "高级"),
        ("BatchNorm 的原理和作用？", "高级"),
        ("Adam 优化器相比 SGD 的优势？", "中级"),
    ],
    "深度学习": [
        ("CNN 的基本结构？卷积层的作用？", "中级"),
        ("RNN vs LSTM vs Transformer 的区别？", "高级"),
        ("Attention 机制的原理？Self-Attention？", "高级"),
        ("Transformer 架构详解？为什么比 RNN 好？", "高级"),
        ("预训练模型 fine-tuning 的策略？LoRA/QLoRA？", "高级"),
    ],
    "大语言模型": [
        ("LLM 的基本架构？Decoder-only vs Encoder-only？", "高级"),
        ("RAG 系统的架构？如何评估 RAG 质量？", "高级"),
        ("Prompt Engineering 的最佳实践？", "中级"),
        ("LLM 幻觉问题如何缓解？", "高级"),
        ("Agent 系统设计：工具调用、规划、记忆？", "高级"),
    ],
    "微服务架构": [
        ("微服务 vs 单体架构的优缺点？", "基础"),
        ("服务注册与发现的原理？", "中级"),
        ("API 网关的作用？", "中级"),
        ("分布式事务的处理方案？Saga？TCC？", "高级"),
        ("微服务的熔断、降级、限流？", "高级"),
    ],
    "高并发": [
        ("高并发系统的设计原则？", "中级"),
        ("消息队列在高并发中的作用？", "中级"),
        ("如何保证接口的幂等性？", "高级"),
        ("分库分表的策略？", "高级"),
        ("秒杀系统的设计思路？", "高级"),
    ],
    "分布式系统": [
        ("CAP 定理？BASE 理论？", "中级"),
        ("分布式锁的实现方案？", "高级"),
        ("一致性哈希的原理？", "高级"),
        ("Raft 共识算法？", "高级"),
        ("分布式系统的幂等性保证？", "高级"),
    ],
    "Go": [
        ("Go 的 goroutine 和 channel 原理？", "中级"),
        ("Go 的 GC 机制？", "高级"),
        ("Go 的接口设计哲学？隐式实现？", "中级"),
        ("Go 的并发模式：Worker Pool、Fan-in/Fan-out？", "高级"),
        ("Go context 的使用和原理？", "中级"),
    ],
    "Java": [
        ("JVM 内存模型？GC 算法？", "高级"),
        ("Spring IOC 和 AOP 的原理？", "中级"),
        ("HashMap 的实现原理？JDK 1.7 vs 1.8？", "中级"),
        ("Java 并发包：synchronized vs ReentrantLock？", "高级"),
        ("JVM 调优经验和工具？", "高级"),
    ],
    "Linux": [
        ("Linux 常用命令？如何排查 CPU 高？", "基础"),
        ("Linux 文件权限和用户管理？", "基础"),
        ("Shell 脚本编写经验？", "中级"),
        ("Linux 网络配置和排查？tcpdump？", "中级"),
        ("Systemd 服务管理？", "中级"),
    ],
    "Git": [
        ("Git 的基本工作流？", "基础"),
        ("Git rebase vs merge？", "中级"),
        ("Git stash、cherry-pick 的使用场景？", "中级"),
        ("如何处理 Git 冲突？", "基础"),
        ("Git hooks 的使用？", "高级"),
    ],
}


class CareerCopilot:
    """求职助手 — JD 解读 + 简历优化 + 面试准备。"""

    def __init__(self, db_path: str | Path = "data/processed/jobs.db"):
        self.db_path = Path(db_path)
        self._conn: Optional[sqlite3.Connection] = None
        self._skill_aliases = SKILL_ALIASES

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.row_factory = sqlite3.Row
        return self._conn

    # ═══════════════════════════════════════
    # 1. JD 智能解读
    # ═══════════════════════════════════════

    def analyze_jd(self, jd_text: str) -> dict[str, Any]:
        """智能解读 JD 文本。

        提取：
        - 核心技能要求（必须掌握）
        - 加分技能（nice to have）
        - 软技能要求
        - 工作内容标签
        - 学历/经验要求
        - 薪资范围（如果 JD 中提及）
        - 面试可能方向
        """
        text = jd_text.strip()
        if not text:
            return {"error": "JD 文本为空"}

        text_lower = text.lower()

        # 1. 技能提取
        found_skills = set()
        for alias, canonical in self._skill_aliases.items():
            if alias in text_lower:
                found_skills.add(canonical)

        # 也检查中文技能名
        cn_skills = ["数据分析", "数据挖掘", "数据结构", "算法", "系统设计",
                     "项目管理", "用户研究", "产品设计", "测试", "运维"]
        for s in cn_skills:
            if s in text:
                found_skills.add(s)

        # 区分核心 vs 加分
        bonus_section = re.search(
            r"(加分项|优先|nice to have|plus|preferred|optional)(.*?)(?:$|。|\n\n)",
            text, re.IGNORECASE | re.DOTALL
        )
        bonus_skills = set()
        if bonus_section:
            bonus_text = bonus_section.group(2).lower()
            for alias, canonical in self._skill_aliases.items():
                if alias in bonus_text:
                    bonus_skills.add(canonical)
                    found_skills.discard(canonical)

        # 2. 软技能
        soft_skills = []
        soft_keywords = {
            "沟通能力": ["沟通", "协作", "团队合作", "跨部门"],
            "学习能力": ["学习", "自驱", "自我驱动", "好奇心"],
            "责任心": ["负责", "责任心", "owner", "担当"],
            "抗压能力": ["抗压", "压力", "高强度", "快节奏"],
            "解决问题": ["解决问题", "分析问题", "排查", "debug"],
            "创新思维": ["创新", "主动", "创造性"],
            "结果导向": ["结果导向", "目标导向", "交付"],
            "领导力": ["领导", "带领", "管理团队", "mentor"],
        }
        for skill, keywords in soft_keywords.items():
            if any(kw in text_lower for kw in keywords):
                soft_skills.append(skill)

        # 3. 工作内容
        work_tags = []
        work_keywords = {
            "后端开发": ["后端", "backend", "服务端", "API开发"],
            "前端开发": ["前端", "frontend", "页面", "UI"],
            "数据分析": ["数据分析", "数据报表", "BI", "数据看板"],
            "架构设计": ["架构", "系统设计", "技术方案"],
            "性能优化": ["性能优化", "调优", "加速"],
            "CI/CD": ["CI/CD", "持续集成", "自动化部署", "流水线"],
            "线上运维": ["运维", "线上", "故障排查", "监控告警"],
            "需求分析": ["需求分析", "需求拆解", "PRD"],
            "技术文档": ["文档", "技术文档", "wiki"],
            "代码审查": ["code review", "代码审查", "CR"],
            "团队管理": ["团队管理", "人员培养", "绩效考核"],
            "项目管理": ["项目管理", "进度跟踪", "风险控制"],
            "数据处理": ["数据处理", "ETL", "数据清洗", "数据管道"],
            "模型训练": ["模型训练", "fine-tuning", "训练", "微调"],
            "系统搭建": ["搭建", "从0到1", "从零开始", "系统建设"],
        }
        for tag, keywords in work_keywords.items():
            if any(kw in text_lower for kw in keywords):
                work_tags.append(tag)

        # 4. 学历/经验
        education = "不限"
        edu_patterns = [(r"博士", "博士"), (r"硕士", "硕士"), (r"本科", "本科"), (r"大专", "大专")]
        for pattern, level in edu_patterns:
            if re.search(pattern, text):
                education = level
                break

        experience = "不限"
        exp_patterns = [
            (r"(\d+)\s*年以上", lambda m: f"{m.group(1)}年及以上"),
            (r"(\d+)-(\d+)\s*年", lambda m: f"{m.group(1)}-{m.group(2)}年"),
            (r"应届", lambda m: "应届"),
        ]
        for pattern, formatter in exp_patterns:
            match = re.search(pattern, text)
            if match:
                experience = formatter(match)
                break

        # 5. 薪资
        salary_range = None
        sal_match = re.search(r"(\d+)\s*[kK]?\s*[-~]\s*(\d+)\s*[kK]", text)
        if sal_match:
            salary_range = {"min": int(sal_match.group(1)) * 1000,
                            "max": int(sal_match.group(2)) * 1000}

        # 6. 面试可能方向
        interview_directions = self._predict_interview_directions(found_skills | bonus_skills)

        # 7. JD 质量评估
        quality = self._assess_jd_quality(text, found_skills, soft_skills, work_tags)

        return {
            "core_skills": sorted(found_skills),
            "bonus_skills": sorted(bonus_skills),
            "soft_skills": soft_skills,
            "work_tags": work_tags,
            "education": education,
            "experience": experience,
            "salary_range": salary_range,
            "interview_directions": interview_directions,
            "quality": quality,
            "jd_length": len(text),
        }

    # ═══════════════════════════════════════
    # 2. 简历定制建议
    # ═══════════════════════════════════════

    def optimize_resume(
        self, resume_text: str, jd_text: str
    ) -> dict[str, Any]:
        """分析简历与 JD 的匹配度，给出优化建议。

        不直接生成简历，而是给出：
        - 技能匹配分析（已有/缺失/额外）
        - 关键词密度检查
        - 具体修改建议
        - 亮点提炼方向
        """
        if not resume_text.strip() or not jd_text.strip():
            return {"error": "简历或 JD 文本为空"}

        # 解析 JD
        jd_analysis = self.analyze_jd(jd_text)
        jd_skills = set(jd_analysis.get("core_skills", []))
        bonus_skills = set(jd_analysis.get("bonus_skills", []))

        # 解析简历中的技能
        resume_lower = resume_text.lower()
        resume_skills = set()
        for alias, canonical in self._skill_aliases.items():
            if alias in resume_lower:
                resume_skills.add(canonical)
        cn_skills = ["数据分析", "数据挖掘", "数据结构", "算法", "系统设计",
                     "项目管理", "用户研究", "产品设计", "测试", "运维"]
        for s in cn_skills:
            if s in resume_text:
                resume_skills.add(s)

        # 匹配分析
        matched = jd_skills & resume_skills
        missing = jd_skills - resume_skills
        extra = resume_skills - jd_skills - bonus_skills
        bonus_matched = bonus_skills & resume_skills

        # 关键词密度
        keyword_density = {}
        for skill in list(jd_skills)[:10]:
            count = resume_lower.count(skill.lower())
            if count > 0:
                keyword_density[skill] = count

        # 匹配度评分
        if jd_skills:
            match_score = round(len(matched) / len(jd_skills) * 100, 1)
        else:
            match_score = 0

        if bonus_skills:
            bonus_score = round(len(bonus_matched) / len(bonus_skills) * 100, 1)
        else:
            bonus_score = 0

        total_score = round(match_score * 0.7 + bonus_score * 0.3, 1) if bonus_skills else match_score

        # 修改建议
        suggestions = []

        if missing:
            suggestions.append(
                f"⚠️ **技能差距**: JD 要求但简历未提及的技能: {', '.join(sorted(missing))}。"
                f"如果有相关经验，务必在简历中补充；如果没有，考虑是否需要在面试前快速学习。"
            )

        if matched:
            suggestions.append(
                f"✅ **已匹配技能**: {', '.join(sorted(matched))}。"
                f"建议在项目经历中重点展开这些技能的应用场景和成果。"
            )

        if bonus_matched:
            suggestions.append(
                f"🌟 **加分项已覆盖**: {', '.join(sorted(bonus_matched))}。"
                f"这些是 JD 的加分项，你已有优势，建议突出展示。"
            )

        if bonus_skills - resume_skills:
            suggestions.append(
                f"💡 **可补充的加分项**: {', '.join(sorted(bonus_skills - resume_skills))}。"
                f"如果有相关经验（即使不是深入使用），也可以简要提及。"
            )

        # 关键词密度建议
        low_density = {k: v for k, v in keyword_density.items() if v < 2}
        if low_density:
            suggestions.append(
                f"📝 **关键词密度不足**: {', '.join(f'{k}({v}次)' for k, v in low_density.items())}。"
                f"建议在简历中增加这些关键词的出现频次（至少 2-3 次），但不要堆砌。"
            )

        # 简历长度建议
        resume_len = len(resume_text)
        if resume_len < 300:
            suggestions.append("📏 **简历偏短**: 建议补充项目细节，特别是技术方案和量化成果。")
        elif resume_len > 3000:
            suggestions.append("📏 **简历偏长**: 建议精简到 1-2 页，突出与 JD 最相关的经历。")

        # 亮点建议
        highlight_directions = []
        if "Python" in matched and any(s in matched for s in ["Docker", "Kubernetes", "FastAPI"]):
            highlight_directions.append("Python 全栈能力：后端框架 + 容器化部署")
        if "机器学习" in matched or "深度学习" in matched or "大语言模型" in matched:
            highlight_directions.append("AI/ML 工程能力：模型训练/部署经验")
        if "高并发" in matched or "分布式系统" in matched:
            highlight_directions.append("高可用系统设计能力")
        if "SQL" in matched and "数据分析" in matched:
            highlight_directions.append("数据驱动能力：数据查询 + 分析 + 可视化")
        if not highlight_directions:
            highlight_directions.append("项目量化成果：用数字说明影响（如 QPS 提升 X%、延迟降低 Yms）")

        return {
            "match_score": match_score,
            "bonus_score": bonus_score,
            "total_score": total_score,
            "matched_skills": sorted(matched),
            "missing_skills": sorted(missing),
            "extra_skills": sorted(extra),
            "bonus_matched": sorted(bonus_matched),
            "keyword_density": keyword_density,
            "suggestions": suggestions,
            "highlight_directions": highlight_directions,
            "resume_length": resume_len,
            "jd_analysis": {
                "core_skills": jd_analysis.get("core_skills", []),
                "bonus_skills": jd_analysis.get("bonus_skills", []),
                "soft_skills": jd_analysis.get("soft_skills", []),
                "education": jd_analysis.get("education"),
                "experience": jd_analysis.get("experience"),
            },
        }

    # ═══════════════════════════════════════
    # 3. 面试题生成
    # ═══════════════════════════════════════

    def generate_interview_questions(
        self, jd_text: str = "", skills: list[str] | None = None,
        focus_level: str = "mixed",
    ) -> dict[str, Any]:
        """从 JD/技能列表生成面试题。

        Args:
            jd_text: JD 文本（可选，与 skills 二选一）
            skills: 技能列表（可选）
            focus_level: "基础" | "中级" | "高级" | "mixed"
        """
        if jd_text:
            jd_analysis = self.analyze_jd(jd_text)
            all_skills = set(jd_analysis.get("core_skills", []))
        else:
            all_skills = set(skills or [])

        # 生成面试题
        questions = []
        for skill in all_skills:
            if skill in INTERVIEW_QUESTIONS:
                for q, level in INTERVIEW_QUESTIONS[skill]:
                    if focus_level == "mixed" or level == focus_level:
                        questions.append({
                            "skill": skill,
                            "question": q,
                            "level": level,
                        })

        # 按等级排序
        level_order = {"基础": 0, "中级": 1, "高级": 2}
        questions.sort(key=lambda x: level_order.get(x["level"], 1))

        # 如果题目太多，限制数量
        if len(questions) > 30:
            # 保留核心技能的题目
            core_skill_questions = [q for q in questions if q["skill"] in list(all_skills)[:5]]
            other_questions = [q for q in questions if q["skill"] not in list(all_skills)[:5]]
            questions = core_skill_questions + other_questions[:30 - len(core_skill_questions)]

        # 按技能分组统计
        by_skill = {}
        for q in questions:
            by_skill.setdefault(q["skill"], []).append(q)

        # 常见非技术面试题
        behavioral = [
            "请做一个自我介绍（2 分钟）",
            "说说你最有成就感的一个项目",
            "遇到过最大的技术挑战是什么？怎么解决的？",
            "你平时怎么学习新技术？最近在学什么？",
            "为什么选择我们公司？你对这个岗位的理解？",
            "你的职业规划是什么？3-5 年的目标？",
            "你有什么想问我们的？",
        ]

        return {
            "total_questions": len(questions),
            "technical_questions": questions,
            "by_skill": {k: len(v) for k, v in by_skill.items()},
            "behavioral_questions": behavioral,
            "focus_level": focus_level,
        }

    # ═══════════════════════════════════════
    # 4. 技能差距分析
    # ═══════════════════════════════════════

    def analyze_skill_gap(
        self, resume_text: str, jd_text: str, city: str = "成都"
    ) -> dict[str, Any]:
        """分析简历技能与 JD 要求的差距，并给出补齐建议。"""
        optimize_result = self.optimize_resume(resume_text, jd_text)
        missing = optimize_result.get("missing_skills", [])

        if not missing:
            return {
                "gap_analysis": "无技能差距",
                "missing_skills": [],
                "suggestions": ["技能完全匹配 JD 要求，建议重点准备面试题和项目细节"],
            }

        # 从数据库查缺失技能的市场需求
        conn = self._get_conn()
        market_info = []
        for skill in missing:
            count = conn.execute(
                "SELECT count(*) FROM jobs WHERE is_active=1 AND city=? AND skills LIKE ?",
                (city, f"%{skill}%")
            ).fetchone()[0]
            avg_sal = conn.execute(
                "SELECT ROUND(AVG(salary_avg),0) FROM jobs WHERE is_active=1 AND city=? AND skills LIKE ? AND salary_avg > 0",
                (city, f"%{skill}%")
            ).fetchone()[0] or 0
            market_info.append({
                "skill": skill,
                "market_demand": count,
                "avg_salary": avg_sal,
                "priority": "高" if count > 100 else "中" if count > 30 else "低",
            })

        # 学习建议
        learn_suggestions = self._generate_learning_suggestions(missing)

        return {
            "missing_skills": missing,
            "market_info": market_info,
            "learn_suggestions": learn_suggestions,
            "match_score": optimize_result["match_score"],
            "summary": f"缺少 {len(missing)} 个技能 ({', '.join(missing[:5])})，匹配度 {optimize_result['match_score']}%",
        }

    # ═══════════════════════════════════════
    # 辅助方法
    # ═══════════════════════════════════════

    def _predict_interview_directions(self, skills: set[str]) -> list[str]:
        """根据技能组合预测面试可能方向。"""
        directions = []

        if {"Python", "FastAPI"} & skills or {"Python", "Django"} & skills:
            directions.append("Python 后端：框架原理、异步编程、性能优化")
        if {"Docker", "Kubernetes"} & skills:
            directions.append("容器化部署：K8s 调度、服务网格、CI/CD 流水线")
        if {"MySQL", "Redis"} & skills:
            directions.append("数据存储：SQL 优化、缓存策略、数据一致性")
        if {"机器学习", "深度学习"} & skills:
            directions.append("ML/DL：模型训练、评估指标、过拟合处理")
        if "大语言模型" in skills or "RAG" in skills:
            directions.append("LLM 工程：RAG 架构、Prompt 设计、Agent 系统")
        if {"高并发", "分布式系统"} & skills:
            directions.append("系统设计：高可用架构、负载均衡、容灾")
        if "数据分析" in skills:
            directions.append("数据分析：数据建模、可视化、业务理解")
        if not directions:
            directions.append("项目经验深挖：准备 2-3 个有深度的项目故事")

        return directions

    def _assess_jd_quality(
        self, text: str, skills: set, soft_skills: list, work_tags: list
    ) -> dict[str, Any]:
        """评估 JD 质量。"""
        score = 0
        issues = []

        if len(text) > 500:
            score += 20
        elif len(text) > 200:
            score += 10
        else:
            issues.append("JD 过短，信息量不足")

        if len(skills) >= 3:
            score += 20
        elif len(skills) >= 1:
            score += 10
        else:
            issues.append("未提取到明确技能要求")

        if soft_skills:
            score += 15

        if work_tags:
            score += 15

        # 检查是否有薪资
        if re.search(r"\d+[kK]", text):
            score += 15
        else:
            issues.append("未提及薪资范围")

        # 检查是否有学历/经验要求
        if re.search(r"本科|硕士|大专|博士", text):
            score += 10
        if re.search(r"\d+\s*年", text):
            score += 10

        if not issues:
            issues.append("JD 质量良好")

        return {
            "score": min(score, 100),
            "level": "高" if score >= 70 else "中" if score >= 40 else "低",
            "issues": issues,
        }

    def _generate_learning_suggestions(self, missing_skills: list[str]) -> list[dict[str, str]]:
        """为缺失技能生成学习建议。"""
        learning_paths = {
            "Python": "基础语法 → 面向对象 → 装饰器/生成器 → asyncio → 源码阅读",
            "Docker": "基础命令 → Dockerfile → 多阶段构建 → Docker Compose → 网络与存储",
            "Kubernetes": "Pod/Service 概念 → Deployment → ConfigMap/Secret → Ingress → Helm",
            "FastAPI": "路由定义 → Pydantic 模型 → 依赖注入 → 异步数据库 → 中间件",
            "Redis": "数据结构 → 持久化 → 主从复制 → 哨兵 → Cluster",
            "MySQL": "SQL 基础 → 索引优化 → 事务隔离 → 执行计划 → 分库分表",
            "机器学习": "数学基础 → Scikit-learn → 特征工程 → 模型评估 → 调参",
            "深度学习": "PyTorch 基础 → CNN/RNN → Transformer → 预训练模型 → fine-tuning",
            "大语言模型": "Prompt Engineering → RAG → LangChain → Agent → fine-tuning",
            "Go": "基础语法 → goroutine/channel → 标准库 → Web 框架 → 性能调优",
            "Java": "基础语法 → 集合框架 → 并发 → JVM → Spring 生态",
            "微服务架构": "单体到微服务拆分 → 服务注册发现 → API 网关 → 分布式事务 → 可观测性",
            "高并发": "缓存策略 → 消息队列 → 限流降级 → 数据库优化 → 集群部署",
            "分布式系统": "CAP/BASE → 分布式锁 → 一致性哈希 → 共识算法 → 分布式事务",
        }
        return [
            {
                "skill": skill,
                "path": learning_paths.get(skill, f"查找 {skill} 的官方文档和实战教程，从基础到项目实践"),
            }
            for skill in missing_skills
        ]

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None
