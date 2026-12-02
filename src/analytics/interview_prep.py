"""面试准备工坊 — 以岗位为中心的面试准备引擎。

JD 深度解读 + 面试题预测 + 话术罐头 + 匹配度报告。
"""

from __future__ import annotations

import re
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field

# ══════════════════════════════════════════════════════════════
# 知识库
# ══════════════════════════════════════════════════════════════

# 前端专项技能面试题（补充 career_copilot 缺失的）
FRONTEND_INTERVIEW_QUESTIONS: Dict[str, List[Tuple[str, str]]] = {
    "JavaScript": [
        ("JS 的数据类型有哪些？类型判断的方式？", "基础"),
        ("闭包是什么？常见的应用场景？", "基础"),
        ("原型链和继承的实现方式？", "基础"),
        ("事件循环 (Event Loop) 机制？宏任务 vs 微任务？", "中级"),
        ("Promise 的原理？async/await 的底层实现？", "中级"),
        ("this 指向的规则？箭头函数的 this？", "基础"),
        ("深拷贝 vs 浅拷贝？如何实现深拷贝？", "基础"),
        ("JS 防抖和节流的实现和应用场景？", "中级"),
        ("Proxy 和 Reflect 的作用？有哪些应用？", "高级"),
        ("V8 引擎的垃圾回收机制？", "高级"),
    ],
    "TypeScript": [
        ("TypeScript 相比 JavaScript 的优势？", "基础"),
        ("interface vs type 的区别？", "基础"),
        ("泛型的使用场景？如何约束泛型？", "中级"),
        ("TS 的工具类型有哪些？Partial/Required/Pick/Omit？", "中级"),
        ("装饰器在 TS 中的使用？", "高级"),
        ("TS 的模块系统？declare 的作用？", "中级"),
        ("如何为第三方库编写类型声明？", "中级"),
        ("条件类型和映射类型？infer 关键字？", "高级"),
    ],
    "React": [
        ("React 的虚拟 DOM 是什么？Diff 算法？", "基础"),
        ("React 生命周期？函数组件的 Hooks？", "基础"),
        ("useState vs useReducer？什么时候用哪个？", "基础"),
        ("useEffect 的依赖数组？如何正确处理副作用？", "中级"),
        ("React 的性能优化手段？memo/useMemo/useCallback？", "中级"),
        ("React Router 的原理？路由守卫？", "中级"),
        ("Redux 的数据流？中间件机制？", "中级"),
        ("React 18 的新特性？并发模式？Suspense？", "高级"),
        ("React Server Components 的原理？", "高级"),
        ("自定义 Hook 的设计思路？举例说明", "中级"),
    ],
    "Vue": [
        ("Vue 的响应式原理？Vue 2 vs Vue 3 的区别？", "基础"),
        ("Vue 的生命周期钩子？", "基础"),
        ("computed vs watch vs watchEffect？", "基础"),
        ("Vue 3 的 Composition API vs Options API？", "中级"),
        ("Vue 的组件通信方式有哪些？", "基础"),
        ("Vue Router 的原理？导航守卫？", "中级"),
        ("Pinia vs Vuex？状态管理方案选择？", "中级"),
        ("Vue 的 keep-alive 原理？", "中级"),
        ("Vue 3 的编译优化？静态提升？PatchFlag？", "高级"),
        ("Vue 的自定义指令和插件机制？", "中级"),
    ],
    "CSS": [
        ("CSS 盒模型？标准盒模型 vs 怪异盒模型？", "基础"),
        ("Flex 布局的属性和使用？", "基础"),
        ("Grid 布局的优势和使用场景？", "中级"),
        ("CSS 动画的性能优化？will-change？", "中级"),
        ("BFC 是什么？如何创建？有什么用？", "中级"),
        ("CSS 选择器优先级？层叠上下文？", "基础"),
        ("响应式设计的方案？rem/em/vw/vh？", "基础"),
        ("CSS 变量的使用和兼容性？", "中级"),
    ],
    "HTML": [
        ("HTML5 的新特性？语义化标签的作用？", "基础"),
        ("DOCTYPE 的作用？标准模式 vs 怪异模式？", "基础"),
        ("meta 标签的常见用法？", "基础"),
        ("Canvas vs SVG 的区别和选择？", "中级"),
        ("Web Accessibility (a11y) 的实践？", "中级"),
    ],
    "Node.js": [
        ("Node.js 的事件循环和浏览器的区别？", "中级"),
        ("Node.js 的模块系统？CommonJS vs ES Modules？", "基础"),
        ("Express vs Koa vs NestJS 的区别？", "中级"),
        ("Node.js 的流 (Stream) 机制？", "高级"),
        ("BFF 架构是什么？前端为什么需要 BFF？", "高级"),
        ("Serverless 的原理？前端如何利用 Serverless？", "高级"),
    ],
    "Webpack": [
        ("Webpack 的核心概念？Entry/Output/Loader/Plugin？", "基础"),
        ("Webpack 的构建流程？", "中级"),
        ("如何优化 Webpack 构建速度？", "中级"),
        ("Tree Shaking 的原理？", "中级"),
        ("Vite vs Webpack？为什么 Vite 更快？", "中级"),
    ],
    "小程序": [
        ("小程序的双线程模型？", "中级"),
        ("小程序的生命周期？", "基础"),
        ("小程序的性能优化方案？", "中级"),
        ("小程序 vs H5 vs RN 的选择？", "中级"),
    ],
    "工程化": [
        ("前端工程化的理解？模块化/组件化/自动化？", "中级"),
        ("Monorepo 的管理方案？pnpm workspace？", "高级"),
        ("CI/CD 在前端实践？GitHub Actions？", "中级"),
        ("前端监控体系：性能/错误/用户行为？", "高级"),
        ("微前端架构方案？qiankun/Module Federation？", "高级"),
    ],
    "性能优化": [
        ("前端性能指标？FCP/LCP/CLS/INP？", "中级"),
        ("首屏加载优化方案有哪些？", "基础"),
        ("图片优化：懒加载/WebP/CDN/响应式图片？", "基础"),
        ("JS 性能优化：防抖节流/Web Worker/虚拟列表？", "中级"),
        ("如何做前端性能监控和瓶颈分析？", "高级"),
    ],
}

# 融合 career_copilot 的题库
from src.analytics.career_copilot import INTERVIEW_QUESTIONS as _BASE_QUESTIONS
ALL_INTERVIEW_QUESTIONS: Dict[str, List[Tuple[str, str]]] = {}
ALL_INTERVIEW_QUESTIONS.update(_BASE_QUESTIONS)
ALL_INTERVIEW_QUESTIONS.update(FRONTEND_INTERVIEW_QUESTIONS)

# 红旗词检测
RED_FLAGS: Dict[str, str] = {
    "抗压": "可能意味着高强度加班或频繁紧急需求",
    "996": "明确 996 工作制",
    "弹性工作": "可能意味着不固定的加班",
    "狼性": "强调狼性文化，通常竞争激烈",
    "创业阶段": "可能制度不完善，加班多",
    "紧急": "可能项目排期紧张",
    "出差": "需要频繁出差",
    "驻场": "需要客户现场办公",
    "加班": "明确提到加班",
    "单休": "单休制",
    "大小周": "大小周工作制",
    "快速迭代": "可能需求变更频繁",
    "多线并行": "可能同时负责多个项目",
    "全栈": "可能前端后端都要做，工作量大",
    "0-1": "可能需要从零搭建，工作量大",
}

# JD 中的隐含技能映射
IMPLICIT_SKILLS: Dict[str, List[str]] = {
    "ToB": ["TypeScript", "工程化", "组件库", "中后台"],
    "ToC": ["性能优化", "动画", "用户体验"],
    "中后台": ["React", "TypeScript", "组件库", "表格", "表单"],
    "低代码": ["React", "拖拽", "可视化", "AST"],
    "可视化": ["Canvas", "SVG", "WebGL", "D3.js", "ECharts"],
    "云业务": ["TypeScript", "Node.js", "工程化"],
    "AI": ["Python", "数据可视化", "流式输出"],
    "大模型": ["Python", "流式输出", "Markdown渲染"],
    "存储": ["TypeScript", "Node.js", "工程化"],
    "客服": ["WebSocket", "即时通讯", "小程序"],
    "增长": ["AB测试", "数据埋点", "性能优化"],
    "电商": ["React", "性能优化", "SSR", "SEO"],
    "架构": ["工程化", "微前端", "设计模式", "性能优化"],
    "DDD": ["TypeScript", "领域建模", "工程化"],
}

# 话术模板
CANNED_TEMPLATES: Dict[str, Dict[str, str]] = {
    "self_intro": {
        "template": """
我是{name}，{years}年前端开发经验，主要技术栈是{tech_stack}。

上一段经历在{prev_company}负责{prev_role}，核心做了{key_project}——{project_detail}。
技术上从0到1搭建了{tech_highlight}，把{metric_before}优化到{metric_after}。

我注意到贵司的{target_company}在{target_business}方向，和我的经验比较匹配。
特别是JD里提到的{jd_keyword}，我之前在{match_project}中有类似实践，可以快速上手。

我对这个方向很感兴趣，希望能深入聊聊。
""".strip(),
        "description": "自我介绍（2分钟版）— 填入你的信息自动生成",
    },
    "star_story": {
        "template": """
【背景 Situation】
{situation}

【任务 Task】
{task}

【行动 Action】
{action}

【结果 Result】
{result}

【反思 Reflection】
{reflection}
""".strip(),
        "description": "STAR 故事模板 — 把你的经历结构化",
    },
    "leave_reason": {
        "templates": [
            "我在当前公司已经{years}年了，技术上遇到了瓶颈。{current_company}的技术栈和业务相对稳定，我希望能到一个技术挑战更大的平台，在{target_direction}方向深入发展。",
            "当前公司的业务方向调整，前端团队的发展空间受限。我希望能加入一个更重视前端工程化的团队，在{target_direction}上有更多投入。",
            "我希望在职业生涯的下一个阶段，能接触到更大规模的业务和更复杂的技术挑战。贵司在{target_business}方向的布局让我很感兴趣。",
        ],
        "description": "离职原因话术 — 3个版本可选",
    },
    "salary_expectation": {
        "template": """
基于我对市场的了解和自身经验：

1. 我的预期是{expect_min}K-{expect_max}K，这是基于：
   - {years}年前端经验，技术栈覆盖{tech_count}个方向
   - 在{strong_skill}方向有深度实践
   - 市场同级别岗位中位薪在{market_median}K左右

2. 如果平台和成长空间很好，薪资可以有{flex_percent}%的弹性

3. 我目前薪资在{current}K，希望能有合理的涨幅

注意：不要先报数字，先问对方的 budget 范围。
""".strip(),
        "description": "薪资期望话术 — 基于市场数据生成",
    },
    "why_this_company": {
        "template": """
选择{company}有几个原因：

1. 业务方向：{business_direction}是我一直想深入的领域，特别是{specific_point}
2. 技术挑战：JD里提到的{tech_challenge}，和我之前做的{my_experience}有衔接
3. 团队和平台：{company_size}的规模能提供更好的工程实践和协作环境
4. 个人发展：希望在这个方向上长期深耕，不是短期跳板
""".strip(),
        "description": "为什么选我们公司 — 定制回答",
    },
}


# ══════════════════════════════════════════════════════════════
# 用户画像
# ══════════════════════════════════════════════════════════════

@dataclass
class UserProfile:
    """用户画像 — 用于个性化面试准备。"""
    name: str = ""
    years_of_exp: str = "5-6年"
    current_role: str = "前端开发工程师"
    current_salary: float = 13000
    current_company: str = ""
    skills: List[str] = field(default_factory=lambda: [
        "JavaScript", "TypeScript", "React", "Vue", "HTML/CSS", "HTML", "CSS",
    ])
    bonus_skills: List[str] = field(default_factory=lambda: [
        "Java", "Python", "深度学习",
    ])
    highlight_projects: List[Dict[str, str]] = field(default_factory=list)
    preferred_cities: List[str] = field(default_factory=lambda: ["成都"])
    goals: List[str] = field(default_factory=lambda: [
        "薪资提升", "成长空间", "稳定", "大厂平台",
    ])

    @property
    def all_skills(self) -> Set[str]:
        return set(self.skills + self.bonus_skills)

    @property
    def tech_stack_str(self) -> str:
        main = "/".join(self.skills[:4])
        if self.bonus_skills:
            main += f"（另外会{'+'.join(self.bonus_skills[:3])}）"
        return main


# ══════════════════════════════════════════════════════════════
# 核心引擎
# ══════════════════════════════════════════════════════════════

class InterviewPrep:
    """面试准备工坊 — 以岗位为中心的面试准备引擎。"""

    # 技能别名映射（统一不同写法）
    SKILL_ALIASES: Dict[str, str] = {
        "js": "JavaScript", "javascript": "JavaScript",
        "ts": "TypeScript", "typescript": "TypeScript",
        "react.js": "React", "reactjs": "React",
        "vue.js": "Vue", "vuejs": "Vue",
        "nodejs": "Node.js", "node": "Node.js",
        "html5": "HTML", "html/css": "HTML",
        "css3": "CSS",
        "前端": "JavaScript",  # 前端作为泛技能映射到 JS
        "工程化": "工程化",
        "性能优化": "性能优化",
    }

    def __init__(self, db_path: str | Path = "data/processed/jobs.db"):
        self.db_path = Path(db_path)

    def _get_conn(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    # ────────────────────────────────────────────────────────
    # 1. JD 深度解读
    # ────────────────────────────────────────────────────────

    def analyze_jd_deep(
        self, jd_text: str, company: str = "", title: str = ""
    ) -> Dict[str, Any]:
        """JD 深度解读：技能提取 + 权重 + 隐含要求 + 红旗词 + 考点预测。"""
        text = jd_text.strip()
        if not text:
            return {"error": "JD 文本为空"}

        # 1. 提取显式技能
        explicit_skills = self._extract_skills(text)

        # 2. 推断隐含技能
        implicit_skills = self._infer_implicit_skills(text, title)

        # 3. 红旗词检测
        red_flags = self._detect_red_flags(text)

        # 4. 考点权重分析
        exam_focus = self._analyze_exam_focus(text, explicit_skills, implicit_skills, title)

        # 5. 经验/学历/薪资提取
        experience = self._extract_experience(text)
        education = self._extract_education(text)
        salary = self._extract_salary(text)

        # 6. JD 质量评估
        quality = self._assess_quality(text, explicit_skills, red_flags)

        # 7. 公司信息
        company_info = self._lookup_company(company) if company else None

        return {
            "company": company,
            "title": title,
            "explicit_skills": explicit_skills,
            "implicit_skills": implicit_skills,
            "all_skills": list(set(explicit_skills + implicit_skills)),
            "red_flags": red_flags,
            "exam_focus": exam_focus,
            "experience": experience,
            "education": education,
            "salary": salary,
            "quality": quality,
            "company_info": company_info,
            "jd_length": len(text),
        }

    def _extract_skills(self, text: str) -> List[str]:
        """从 JD 文本提取技能关键词。"""
        found: Set[str] = set()
        text_lower = text.lower()

        # 从题库技能名匹配
        for skill in ALL_INTERVIEW_QUESTIONS:
            if skill.lower() in text_lower:
                found.add(skill)
            # 别名
            for alias, canonical in self.SKILL_ALIASES.items():
                if canonical == skill and alias.lower() in text_lower:
                    found.add(skill)

        # 额外前端技能词
        extra_skills = [
            "React", "Vue", "Angular", "TypeScript", "JavaScript",
            "Node.js", "Webpack", "Vite", "小程序", "React Native",
            "HTML", "CSS", "Sass", "Less", "Tailwind",
            "Canvas", "WebGL", "Three.js", "D3.js",
            "Redux", "Vuex", "Pinia", "MobX",
            "SSR", "SEO", "PWA",
            "Flutter", "Electron",
            "Docker", "Git", "CI/CD",
            "Python", "Java", "Go",
        ]
        for skill in extra_skills:
            if skill.lower() in text_lower:
                found.add(skill)

        return sorted(found)

    def _infer_implicit_skills(self, text: str, title: str) -> List[str]:
        """根据 JD 中的业务关键词推断隐含技能要求。"""
        implicit: Set[str] = set()
        text_lower = text.lower() + " " + title.lower()

        for keyword, skills in IMPLICIT_SKILLS.items():
            if keyword.lower() in text_lower:
                for s in skills:
                    implicit.add(s)

        return sorted(implicit - set(self._extract_skills(text)))

    def _detect_red_flags(self, text: str) -> List[Dict[str, str]]:
        """检测 JD 中的红旗词。"""
        flags = []
        for keyword, warning in RED_FLAGS.items():
            if keyword in text:
                flags.append({"keyword": keyword, "warning": warning})
        return flags

    def _analyze_exam_focus(
        self, text: str, explicit: List[str], implicit: List[str], title: str
    ) -> List[Dict[str, Any]]:
        """分析考点权重。"""
        all_skills = explicit + implicit
        text_lower = text.lower()

        focus: List[Dict[str, Any]] = []

        # 技术深度考察
        tech_skills = [s for s in all_skills if s in ALL_INTERVIEW_QUESTIONS]
        if tech_skills:
            focus.append({
                "category": "技术深度",
                "weight": "高" if len(tech_skills) >= 4 else "中",
                "skills": tech_skills[:6],
                "description": f"预计重点考察 {', '.join(tech_skills[:4])} 的原理和实践",
            })

        # 项目经验
        if any(k in text_lower for k in ["项目", "经验", "实践", "负责", "架构"]):
            focus.append({
                "category": "项目经验",
                "weight": "高",
                "skills": [],
                "description": "会深挖项目细节：技术选型原因、遇到的挑战、解决方案、结果量化",
            })

        # 系统设计
        if any(k in text_lower for k in ["架构", "设计", "组件", "平台", "基建", "工程化"]):
            focus.append({
                "category": "系统设计",
                "weight": "高" if "架构" in text_lower else "中",
                "skills": [],
                "description": "可能考察前端架构设计：组件库设计、状态管理方案、工程化体系",
            })

        # 性能优化
        if any(k in text_lower for k in ["性能", "优化", "体验", "渲染"]):
            focus.append({
                "category": "性能优化",
                "weight": "中",
                "skills": ["性能优化"],
                "description": "可能考察首屏优化、渲染性能、性能监控指标",
            })

        # 业务理解
        if any(k in text_lower for k in ["业务", "产品", "用户", "商业"]):
            focus.append({
                "category": "业务理解",
                "weight": "中",
                "skills": [],
                "description": "会考察对业务方向的理解和思考，不只是纯技术",
            })

        # 行为面
        focus.append({
            "category": "行为面",
            "weight": "中",
            "skills": [],
            "description": "自我介绍、项目介绍、离职原因、团队协作、抗压能力",
        })

        return focus

    def _extract_experience(self, text: str) -> str:
        m = re.search(r'(\d+)[\s\-年以上]+', text)
        if m:
            years = int(m.group(1))
            if years >= 5:
                return f"{years}年以上"
            elif years >= 3:
                return f"{years}年"
            return f"{years}年"
        for kw in ["经验不限", "不限"]:
            if kw in text:
                return "经验不限"
        return ""

    def _extract_education(self, text: str) -> str:
        for kw in ["硕士", "研究生"]:
            if kw in text:
                return "硕士"
        for kw in ["本科", "统招本科"]:
            if kw in text:
                return "本科"
        for kw in ["大专", "专科"]:
            if kw in text:
                return "大专"
        if "学历不限" in text:
            return "学历不限"
        return ""

    def _extract_salary(self, text: str) -> Optional[Dict[str, Any]]:
        patterns = [
            r'(\d+)[\-~](\d+)\s*[kK万]\s*[·/]?\s*(\d+)?\s*薪?',
            r'(\d+)[\-~](\d+)\s*[kK]',
        ]
        for p in patterns:
            m = re.search(p, text)
            if m:
                sal_min = int(m.group(1))
                sal_max = int(m.group(2))
                months = int(m.group(3)) if m.group(3) else 12
                return {
                    "min": sal_min,
                    "max": sal_max,
                    "months": months,
                    "avg": (sal_min + sal_max) / 2 * months / 12,
                }
        return None

    def _assess_quality(self, text: str, skills: List[str], red_flags: List) -> Dict[str, Any]:
        score = 50
        issues = []
        highlights = []

        if len(text) > 300:
            score += 15
            highlights.append("JD 描述详细")
        elif len(text) < 100:
            score -= 15
            issues.append("JD 过于简短")

        if len(skills) >= 5:
            score += 15
            highlights.append(f"明确了 {len(skills)} 项技能要求")
        elif len(skills) < 2:
            score -= 10
            issues.append("技能要求不明确")

        if re.search(r'\d+\s*年', text):
            score += 5
        else:
            issues.append("未明确经验要求")

        if red_flags:
            score -= len(red_flags) * 5
            issues.append(f"检测到 {len(red_flags)} 个红旗词")

        level = "高" if score >= 75 else "中" if score >= 50 else "低"

        return {"score": max(0, min(100, score)), "level": level, "issues": issues, "highlights": highlights}

    def _lookup_company(self, company: str) -> Optional[Dict[str, Any]]:
        """从数据库查公司信息。"""
        try:
            conn = self._get_conn()
            c = conn.cursor()
            rows = c.execute("""
                SELECT company_size, financing_stage, industry, COUNT(*) as job_count,
                       AVG(salary_avg) as avg_salary
                FROM jobs WHERE is_active=1 AND company_name LIKE ?
                GROUP BY company_size, financing_stage, industry
                ORDER BY job_count DESC LIMIT 1
            """, (f"%{company}%",)).fetchone()
            conn.close()
            if rows:
                return {
                    "company_size": rows[0],
                    "financing_stage": rows[1],
                    "industry": rows[2],
                    "job_count": rows[3],
                    "avg_salary": round(rows[4], 0) if rows[4] else None,
                }
        except Exception:
            pass
        return None

    # ────────────────────────────────────────────────────────
    # 2. 面试题预测
    # ────────────────────────────────────────────────────────

    def generate_questions(
        self, jd_analysis: Dict[str, Any], user_profile: UserProfile,
        focus_level: str = "mixed",
    ) -> Dict[str, Any]:
        """基于 JD 分析 + 用户画像生成面试题预测。"""
        all_skills = jd_analysis.get("all_skills", [])
        exam_focus = jd_analysis.get("exam_focus", [])

        # 技术题
        tech_questions: List[Dict[str, Any]] = []
        for skill in all_skills:
            if skill in ALL_INTERVIEW_QUESTIONS:
                for q, level in ALL_INTERVIEW_QUESTIONS[skill]:
                    if focus_level == "mixed" or level == focus_level:
                        # 标注用户是否掌握该技能
                        user_has = skill in user_profile.all_skills
                        tech_questions.append({
                            "skill": skill,
                            "question": q,
                            "level": level,
                            "user_has_skill": user_has,
                            "advice": "重点准备" if not user_has else "温故知新",
                        })

        # 按级别排序
        level_order = {"基础": 0, "中级": 1, "高级": 2}
        tech_questions.sort(key=lambda x: (level_order.get(x["level"], 1), x["skill"]))

        # 限制数量
        if len(tech_questions) > 40:
            # 优先保留用户不会的技能
            weak = [q for q in tech_questions if not q["user_has_skill"]]
            strong = [q for q in tech_questions if q["user_has_skill"]]
            tech_questions = weak[:25] + strong[:15]

        # 项目深挖题
        project_questions = self._generate_project_questions(jd_analysis)

        # 行为面问题
        behavioral = self._generate_behavioral_questions(jd_analysis, user_profile)

        # 反问建议
        reverse_questions = self._generate_reverse_questions(jd_analysis)

        # 按技能分组统计
        by_skill: Dict[str, int] = {}
        for q in tech_questions:
            by_skill[q["skill"]] = by_skill.get(q["skill"], 0) + 1

        return {
            "technical": tech_questions,
            "project": project_questions,
            "behavioral": behavioral,
            "reverse": reverse_questions,
            "stats": {
                "total": len(tech_questions) + len(project_questions) + len(behavioral),
                "tech_count": len(tech_questions),
                "weak_areas": sum(1 for q in tech_questions if not q["user_has_skill"]),
            },
            "by_skill": by_skill,
        }

    def _generate_project_questions(self, jd_analysis: Dict) -> List[Dict[str, str]]:
        """基于 JD 生成项目深挖题。"""
        skills = jd_analysis.get("all_skills", [])
        title = jd_analysis.get("title", "")
        company = jd_analysis.get("company", "")
        questions: List[Dict[str, str]] = []

        # 通用项目深挖
        questions.append({
            "question": "介绍一个你最有挑战性的前端项目，技术选型的原因是什么？",
            "purpose": "考察项目深度和技术判断力",
        })
        questions.append({
            "question": "项目中遇到最大的技术难题是什么？怎么解决的？结果如何？",
            "purpose": "STAR 故事，看解决问题的能力",
        })

        # 基于技能的定制
        if "React" in skills or "Vue" in skills:
            framework = "React" if "React" in skills else "Vue"
            questions.append({
                "question": f"你在项目中如何组织 {framework} 的组件结构？有没有做过组件库？",
                "purpose": f"考察 {framework} 工程化经验",
            })
        if "TypeScript" in skills:
            questions.append({
                "question": "在 TypeScript 项目中，你是怎么做类型设计的？有没有遇到类型体操的场景？",
                "purpose": "考察 TS 深度",
            })
        if "工程化" in skills or "Webpack" in skills:
            questions.append({
                "question": "你们团队的工程化体系是怎样的？CI/CD 流程？构建优化做过哪些？",
                "purpose": "考察工程化实践经验",
            })
        if "性能优化" in skills:
            questions.append({
                "question": "你做过哪些前端性能优化？指标怎么衡量？优化前后对比？",
                "purpose": "考察性能优化的实际经验和量化思维",
            })
        if "Node.js" in skills:
            questions.append({
                "question": "有没有做过 BFF 或 Node.js 中间层？解决什么问题？",
                "purpose": "考察全栈视野",
            })

        # 基于业务方向
        jd_text = f"{title} {company}"
        if "ToB" in jd_text or "存储" in jd_text or "云" in jd_text:
            questions.append({
                "question": "ToB 产品和 ToC 产品在前端开发上有什么区别？你怎么看待 ToB 的用户体验？",
                "purpose": "考察对 ToB 业务的理解",
            })
        if "AI" in jd_text or "大模型" in jd_text or "豆包" in jd_text:
            questions.append({
                "question": "你做过 AI 相关的前端开发吗？比如流式输出、Markdown 渲染、对话交互？",
                "purpose": "考察 AI 方向前端经验",
            })

        return questions

    def _generate_behavioral_questions(
        self, jd_analysis: Dict, user_profile: UserProfile
    ) -> List[Dict[str, str]]:
        """生成行为面问题。"""
        company = jd_analysis.get("company", "")
        questions: List[Dict[str, str]] = [
            {"question": "请做一个自我介绍（2 分钟）", "purpose": "破冰，第一印象"},
            {"question": "说说你最有成就感的一个项目", "purpose": "了解技术热情和成就导向"},
            {"question": "遇到过最大的技术挑战是什么？怎么解决的？", "purpose": "STAR 故事"},
            {"question": "你平时怎么学习新技术？最近在学什么？", "purpose": "学习能力和技术热情"},
            {"question": "为什么想离开现在的公司？", "purpose": "离职动机"},
            {"question": "为什么选择我们公司？你对这个岗位的理解？", "purpose": "求职诚意和岗位匹配"},
            {"question": "你的职业规划是什么？3-5 年的目标？", "purpose": "稳定性和发展方向"},
        ]

        # 个性化
        if user_profile.bonus_skills:
            bonus = "+".join(user_profile.bonus_skills[:2])
            questions.append({
                "question": f"我看到你还接触过 {bonus}，能聊聊这方面的经历吗？为什么没有作为主方向？",
                "purpose": "考察复合背景的深度",
            })

        if "字节" in company or "ByteDance" in company:
            questions.append({
                "question": "你如何看待字节的工作强度？你期望的工作节奏是怎样的？",
                "purpose": "字节文化匹配度",
            })

        questions.append({"question": "你有什么想问我们的？", "purpose": "反问环节"})

        return questions

    def _generate_reverse_questions(self, jd_analysis: Dict) -> List[Dict[str, str]]:
        """生成反问建议。"""
        company = jd_analysis.get("company", "")
        questions: List[Dict[str, str]] = [
            {"question": "这个岗位是新增的还是替换的？团队目前多少人？", "purpose": "了解岗位背景"},
            {"question": "团队的技术栈和工程化现状？有没有技术债？", "purpose": "了解技术环境"},
            {"question": "入职后前三个月的主要工作目标是什么？", "purpose": "了解预期"},
            {"question": "团队的 Code Review 和技术分享文化怎么样？", "purpose": "了解团队氛围"},
        ]

        if company:
            questions.append({
                "question": f"{company}在业务方向上接下来的重点是什么？这个岗位在其中的角色？",
                "purpose": "展示对公司的了解和兴趣",
            })

        return questions

    # ────────────────────────────────────────────────────────
    # 3. 话术罐头
    # ────────────────────────────────────────────────────────

    def generate_canned_answers(
        self, jd_analysis: Dict[str, Any], user_profile: UserProfile
    ) -> Dict[str, Any]:
        """生成话术罐头。"""
        company = jd_analysis.get("company", "贵司")
        title = jd_analysis.get("title", "前端开发工程师")
        skills = jd_analysis.get("all_skills", [])

        # 自我介绍
        matched_skills = [s for s in skills if s in user_profile.all_skills]
        self_intro = CANNED_TEMPLATES["self_intro"]["template"].format(
            name=user_profile.name or "（你的名字）",
            years=user_profile.years_of_exp,
            tech_stack=user_profile.tech_stack_str,
            prev_company=user_profile.current_company or "上一家公司",
            prev_role=user_profile.current_role,
            key_project="（填入你的核心项目）",
            project_detail="（一句话描述项目价值和你的角色）",
            tech_highlight="（填入技术亮点，如组件库/性能优化方案）",
            metric_before="（优化前指标，如首屏 3s）",
            metric_after="（优化后指标，如首屏 1.2s）",
            target_company=company,
            target_business=title,
            jd_keyword=matched_skills[0] if matched_skills else "前端工程化",
            match_project="（填入你相关的项目经历）",
        )

        # STAR 故事模板
        star_template = CANNED_TEMPLATES["star_story"]["template"]

        # 离职原因
        leave_reasons = [
            t.format(
                years=user_profile.years_of_exp,
                current_company=user_profile.current_company or "现在公司",
                target_direction=matched_skills[0] if matched_skills else "前端工程化",
                target_business=title,
            )
            for t in CANNED_TEMPLATES["leave_reason"]["templates"]
        ]

        # 薪资期望
        market_median = self._get_market_median(user_profile.preferred_cities[0])
        expect_min = int(user_profile.current_salary * 1.3 / 1000)
        expect_max = int(user_profile.current_salary * 2 / 1000)
        salary_talk = CANNED_TEMPLATES["salary_expectation"]["template"].format(
            expect_min=expect_min,
            expect_max=expect_max,
            years=user_profile.years_of_exp,
            tech_count=len(user_profile.all_skills),
            strong_skill="+".join(user_profile.skills[:3]),
            market_median=market_median,
            flex_percent=10,
            current=int(user_profile.current_salary / 1000),
        )

        # 为什么选这家公司
        business_direction = title
        tech_challenge = matched_skills[0] if matched_skills else "前端工程化"
        my_experience = "相关项目"
        company_size = jd_analysis.get("company_info", {}).get("company_size", "贵司") if jd_analysis.get("company_info") else company
        why_company = CANNED_TEMPLATES["why_this_company"]["template"].format(
            company=company,
            business_direction=business_direction,
            specific_point=tech_challenge,
            tech_challenge=tech_challenge,
            my_experience=my_experience,
            company_size=company_size,
        )

        return {
            "self_intro": self_intro,
            "star_template": star_template,
            "leave_reasons": leave_reasons,
            "salary_talk": salary_talk,
            "why_company": why_company,
        }

    def _get_market_median(self, city: str = "成都") -> int:
        """获取市场薪资中位数。"""
        try:
            conn = self._get_conn()
            c = conn.cursor()
            row = c.execute("""
                SELECT AVG(salary_avg) FROM jobs
                WHERE is_active=1 AND city=? AND salary_avg > 0
            """, (city,)).fetchone()
            conn.close()
            return int(row[0] / 1000) if row and row[0] else 18
        except Exception:
            return 18

    # ────────────────────────────────────────────────────────
    # 4. 匹配度报告
    # ────────────────────────────────────────────────────────

    def match_report(
        self, jd_analysis: Dict[str, Any], user_profile: UserProfile
    ) -> Dict[str, Any]:
        """生成匹配度报告。"""
        jd_skills = set(jd_analysis.get("all_skills", []))
        user_skills = user_profile.all_skills

        matched = jd_skills & user_skills
        missing = jd_skills - user_skills
        extra = user_skills - jd_skills  # 用户有但 JD 没要求的

        # 匹配度
        if jd_skills:
            match_rate = len(matched) / len(jd_skills)
        else:
            match_rate = 0

        # 经验匹配
        jd_exp = jd_analysis.get("experience", "")
        if jd_exp == "经验不限":
            exp_match = True
            exp_advice = "经验不限，你的资历完全够"
        elif "5" in jd_exp or "6" in jd_exp or "10" in jd_exp:
            exp_match = True
            exp_advice = f"要求{jd_exp}，你有{user_profile.years_of_exp}经验，匹配"
        elif "3" in jd_exp:
            exp_match = True
            exp_advice = f"要求{jd_exp}，你超出要求"
        else:
            exp_match = False
            exp_advice = f"要求{jd_exp}，需要评估"

        # 差距补救话术
        gap_remedies: List[Dict[str, str]] = []
        for skill in missing:
            remedy = self._get_remedy(skill, user_profile)
            gap_remedies.append({
                "skill": skill,
                "remedy": remedy,
            })

        # 投递建议
        if match_rate >= 0.7 and exp_match:
            recommendation = "强烈推荐投递"
            reason = f"技能匹配 {match_rate:.0%}，经验匹配，{len(matched)} 项技能直接匹配"
        elif match_rate >= 0.5:
            recommendation = "值得投递"
            reason = f"技能匹配 {match_rate:.0%}，{len(missing)} 项差距可通过话术弥补"
        elif match_rate >= 0.3:
            recommendation = "可以尝试"
            reason = f"技能匹配 {match_rate:.0%}，差距较大但你的复合背景可能是差异化优势"
        else:
            recommendation = "谨慎评估"
            reason = f"技能匹配 {match_rate:.0%}，方向差距较大"

        # 亮点
        highlights: List[str] = []
        if extra:
            highlights.append(f"你会的 {', '.join(list(extra)[:3])} 在候选人中是稀缺优势")
        if len(matched) >= 5:
            highlights.append(f"核心技能 {len(matched)} 项全匹配")
        if user_profile.bonus_skills:
            highlights.append(f"复合背景：{'+'.join(user_profile.bonus_skills[:2])}，适合 AI/全栈方向岗位")

        return {
            "match_rate": match_rate,
            "matched_skills": sorted(matched),
            "missing_skills": sorted(missing),
            "extra_skills": sorted(extra),
            "exp_match": exp_match,
            "exp_advice": exp_advice,
            "gap_remedies": gap_remedies,
            "recommendation": recommendation,
            "reason": reason,
            "highlights": highlights,
        }

    def _get_remedy(self, skill: str, user_profile: UserProfile) -> str:
        """为缺失技能生成补救话术。"""
        remedies = {
            "React": "你有 Vue 经验，React 的组件化思路是相通的，可以快速迁移。面试时说「虽然主用 Vue，但对 React 的 JSX/Hooks 有理解，可以快速上手」",
            "Vue": "你有 React 经验，Vue 的模板语法更简单，上手很快。面试时说「React 的组件化思维让我能快速理解 Vue 的设计」",
            "TypeScript": "你有 JavaScript 基础，TS 是 JS 的超集，类型系统可以渐进式引入。面试时说「虽然项目主用 JS，但我对 TS 的类型系统有学习，了解泛型和工具类型」",
            "Node.js": "你有前端基础，Node.js 的 JS 运行时上手快。面试时说「了解 Node.js 的事件循环和模块系统，有 BFF 方向的学习计划」",
            "Webpack": "了解 Webpack 的核心概念，有 Vite/Rollup 使用经验可以类比。面试时说「了解构建工具的通用原理，Tree Shaking/HMR 等概念清晰」",
            "性能优化": "前端性能优化是通用技能，你有实际项目经验。面试时说「在项目中做过首屏优化、懒加载等实践，了解 Core Web Vitals 指标」",
            "Docker": "运维基础知识，面试时说「了解容器化概念和基本操作，有 CI/CD 的使用经验」",
            "Python": "你有 Python 自学经历！面试时说「有 Python 学习经历，了解数据分析和深度学习基础，适合 AI 方向的前端岗位」",
            "Java": "你有 Java 学习经历！面试时说「有 Java 后端学习经历，理解后端架构和接口设计，全栈沟通更顺畅」",
            "深度学习": "你有深度学习学习经历！面试时说「学过 CNN/Transformer 原理，理解 AI 产品的技术边界，适合 AI 方向前端」",
        }
        return remedies.get(skill, f"面试时说「对 {skill} 有了解，虽然不是主栈，但有学习计划可以快速补充」")

    # ────────────────────────────────────────────────────────
    # 从数据库加载岗位 JD
    # ────────────────────────────────────────────────────────

    def get_job_from_db(self, job_id: int) -> Optional[Dict[str, Any]]:
        """从数据库加载岗位信息。"""
        conn = self._get_conn()
        c = conn.cursor()
        row = c.execute("""
            SELECT id, title, company_name, city, salary_text, salary_avg,
                   salary_min, salary_max, salary_months, experience, education,
                   industry, company_size, financing_stage, skills, description,
                   source_url, district
            FROM jobs WHERE id = ?
        """, (job_id,)).fetchone()
        conn.close()
        if not row:
            return None
        return {
            "id": row[0], "title": row[1], "company_name": row[2], "city": row[3],
            "salary_text": row[4], "salary_avg": row[5], "salary_min": row[6],
            "salary_max": row[7], "salary_months": row[8], "experience": row[9],
            "education": row[10], "industry": row[11], "company_size": row[12],
            "financing_stage": row[13], "skills": row[14], "description": row[15],
            "source_url": row[16], "district": row[17],
        }

    def search_jobs_for_prep(
        self, keyword: str = "", city: str = "成都", limit: int = 20,
        role_hint: str = "",
    ) -> List[Dict[str, Any]]:
        """搜索可准备的岗位（有 JD 描述的优先排前）。"""
        conn = self._get_conn()
        c = conn.cursor()

        if keyword:
            # 有关键词：搜标题+公司名，有JD的排前面
            rows = c.execute("""
                SELECT id, title, company_name, salary_text, salary_avg,
                       experience, education, district, source,
                       LENGTH(description) as desc_len
                FROM jobs WHERE is_active=1 AND city=? 
                  AND (title LIKE ? OR company_name LIKE ?)
                ORDER BY (description IS NOT NULL AND LENGTH(description) > 50) DESC,
                         salary_avg DESC
                LIMIT ?
            """, (city, f"%{keyword}%", f"%{keyword}%", limit)).fetchall()
        else:
            # 无关键词：用角色提示词搜赛现方向
            kw_list = []
            if role_hint:
                # 从角色名提取关键词
                for w in ["前端", "后端", "全栈", "AI", "算法", "数据", "产品", "测试", "运维"]:
                    if w in role_hint:
                        kw_list.append(w)
            if not kw_list:
                kw_list = ["前端", "web", "Frontend"]

            # 构建动态 OR 条件
            conditions = " OR ".join(["title LIKE ?" for _ in kw_list])
            params = [city] + [f"%{kw}%" for kw in kw_list] + [limit]

            rows = c.execute(f"""
                SELECT id, title, company_name, salary_text, salary_avg,
                       experience, education, district, source,
                       LENGTH(description) as desc_len
                FROM jobs WHERE is_active=1 AND city=?
                  AND ({conditions})
                ORDER BY (description IS NOT NULL AND LENGTH(description) > 50) DESC,
                         salary_avg DESC
                LIMIT ?
            """, params).fetchall()
        conn.close()

        return [
            {
                "id": r[0], "title": r[1], "company_name": r[2],
                "salary_text": r[3], "salary_avg": r[4],
                "experience": r[5], "education": r[6],
                "district": r[7], "source": r[8], "desc_len": r[9] or 0,
            }
            for r in rows
        ]
