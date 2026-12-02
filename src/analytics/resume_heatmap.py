"""简历-JD 热力图引擎。

输入：简历文本 + JD 文本
输出：技能匹配热力图、关键词矩阵、简历优化建议
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set, Tuple

# 技能别名映射（统一简历和 JD 中的不同写法）
SKILL_ALIASES: Dict[str, str] = {
    "js": "JavaScript",
    "javascript": "JavaScript",
    "es6": "JavaScript",
    "es2015": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "react": "React",
    "react.js": "React",
    "reactjs": "React",
    "react hooks": "React",
    "vue": "Vue",
    "vue.js": "Vue",
    "vuejs": "Vue",
    "vue3": "Vue",
    "vue 3": "Vue",
    "angularjs": "Angular",
    "angular.js": "Angular",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "node": "Node.js",
    "html5": "HTML/CSS",
    "css3": "HTML/CSS",
    "html/css": "HTML/CSS",
    "html": "HTML/CSS",
    "css": "HTML/CSS",
    "sass": "CSS",
    "less": "CSS",
    "tailwind": "CSS",
    "tailwindcss": "CSS",
    "webpack": "Webpack",
    "vite": "Vite",
    "rollup": "工程化",
    "babel": "工程化",
    "eslint": "工程化",
    "prettier": "工程化",
    "ci/cd": "CI/CD",
    "cicd": "CI/CD",
    "docker": "Docker",
    "git": "Git",
    "github": "Git",
    "gitlab": "Git",
    "redux": "Redux",
    "vuex": "Vuex",
    "pinia": "Pinia",
    "mobx": "MobX",
    "react native": "React Native",
    "rn": "React Native",
    "flutter": "Flutter",
    "electron": "Electron",
    "小程序": "小程序",
    "微信小程序": "小程序",
    "taro": "Taro",
    "uni-app": "uni-app",
    "uniapp": "uni-app",
    "ssr": "SSR",
    "服务端渲染": "SSR",
    "next.js": "Next.js",
    "nuxt": "Nuxt.js",
    "pwa": "PWA",
    "seo": "SEO",
    "性能优化": "性能优化",
    "性能": "性能优化",
    "webgl": "WebGL",
    "three.js": "Three.js",
    "threejs": "Three.js",
    "canvas": "Canvas",
    "d3.js": "D3.js",
    "d3": "D3.js",
    "echarts": "ECharts",
    "ant design": "Ant Design",
    "antd": "Ant Design",
    "element ui": "Element UI",
    "element plus": "Element UI",
    "python": "Python",
    "django": "Python",
    "flask": "Python",
    "fastapi": "Python",
    "java": "Java",
    "spring": "Java",
    "springboot": "Java",
    "go": "Go",
    "golang": "Go",
    "深度学习": "深度学习",
    "机器学习": "机器学习",
    "ai": "AI",
    "人工智能": "AI",
    "nlp": "NLP",
    "llm": "LLM",
    "大模型": "LLM",
    "ddd": "DDD",
    "领域驱动设计": "DDD",
    "微前端": "微前端",
    "monorepo": "工程化",
    "typescript generic": "TypeScript",
    "数据结构": "数据结构",
    "算法": "算法",
    "测试": "测试",
    "jest": "测试",
    "vitest": "测试",
    "单元测试": "测试",
    "mock": "测试",
}

# 技能分类（用于热力图分组）
SKILL_CATEGORIES: Dict[str, str] = {
    "JavaScript": "核心技术",
    "TypeScript": "核心技术",
    "React": "框架",
    "Vue": "框架",
    "Angular": "框架",
    "HTML/CSS": "核心技术",
    "Node.js": "后端/全栈",
    "Python": "后端/全栈",
    "Java": "后端/全栈",
    "Go": "后端/全栈",
    "Webpack": "工程化",
    "Vite": "工程化",
    "工程化": "工程化",
    "CI/CD": "工程化",
    "Docker": "工程化",
    "Git": "工程化",
    "性能优化": "工程化",
    "SSR": "工程化",
    "测试": "工程化",
    "Redux": "状态管理",
    "Vuex": "状态管理",
    "Pinia": "状态管理",
    "MobX": "状态管理",
    "小程序": "跨端",
    "React Native": "跨端",
    "Flutter": "跨端",
    "Taro": "跨端",
    "uni-app": "跨端",
    "Electron": "跨端",
    "WebGL": "可视化",
    "Three.js": "可视化",
    "Canvas": "可视化",
    "D3.js": "可视化",
    "ECharts": "可视化",
    "Ant Design": "UI库",
    "Element UI": "UI库",
    "Next.js": "框架",
    "Nuxt.js": "框架",
    "PWA": "工程化",
    "SEO": "工程化",
    "DDD": "架构",
    "微前端": "架构",
    "数据结构": "基础",
    "算法": "基础",
    "深度学习": "AI",
    "机器学习": "AI",
    "AI": "AI",
    "NLP": "AI",
    "LLM": "AI",
}

# 高价值缺失技能的"补一句话"建议模板
MISSING_ADVICE_TEMPLATES: Dict[str, str] = {
    "Node.js": "在简历项目经验中补充：'使用 Node.js 搭建了 XX 后端服务/BFF 层，支持 XX 并发'。",
    "TypeScript": "强调 TypeScript 实践经验：'使用 TypeScript 重构了 XX 项目，通过严格类型检查减少线上 Bug XX%'。",
    "React": "突出 React 项目：'基于 React + Hooks 开发了 XX 系统，组件复用率提升 XX%'。",
    "Vue": "突出 Vue 项目：'基于 Vue3 + Composition API 开发了 XX 平台，性能优化后首屏加载减少 XX%'。",
    "工程化": "补充工程化经历：'主导搭建前端 CI/CD 流程，引入 ESLint/Prettier，代码提交规范率 100%'。",
    "性能优化": "补充性能数据：'通过懒加载/代码分割/缓存策略，将首屏时间从 Xs 优化到 Ys'。",
    "CI/CD": "补充 DevOps 经验：'使用 GitLab CI/Jenkins 实现自动化部署，发布效率提升 XX%'。",
    "Docker": "补充容器化经验：'使用 Docker 构建前端部署镜像，实现开发/测试/生产环境一致'。",
    "测试": "补充测试实践：'使用 Jest/Vitest 编写单元测试，核心模块覆盖率达到 XX%'。",
    "DDD": "补充复杂业务经验：'在 XX 项目中实践领域驱动设计，拆分了 XX 个限界上下文'。",
    "微前端": "补充微前端经验：'基于 qiankun/module-federation 搭建了微前端架构，支持 XX 个子应用独立部署'。",
    "SSR": "补充 SSR 经验：'使用 Next.js/Nuxt.js 实现服务端渲染，SEO 流量提升 XX%'。",
    "数据结构": "补充基础能力：'熟练掌握常见数据结构与算法，LeetCode 完成 XX 题'。",
    "算法": "补充基础能力：'熟练掌握常见数据结构与算法，LeetCode 完成 XX 题'。",
    "WebGL": "补充可视化经验：'使用 WebGL/Three.js 开发 XX 3D 可视化项目'。",
    "Three.js": "补充可视化经验：'使用 WebGL/Three.js 开发 XX 3D 可视化项目'。",
    "ECharts": "补充可视化经验：'使用 ECharts 开发了 XX 数据大屏，支持 XX 数据量实时渲染'。",
    "Python": "强调 Python 加成：'使用 Python 开发了 XX 脚本/数据分析工具，提升团队效率 XX%'。",
    "Java": "强调 Java 加成：'熟悉 Java 后端，能与后端团队高效协作，理解接口设计规范'。",
    "深度学习": "强调深度学习差异化优势：'有深度学习项目经验，理解模型训练/部署流程，适合 AI 业务前端岗位'。",
    "机器学习": "强调机器学习基础：'了解机器学习基本概念，能配合算法团队完成前端可视化与交互开发'。",
}


@dataclass
class HeatmapCell:
    """热力图单元格。"""

    skill: str
    category: str
    resume_level: int  # 0=未提及, 1=提及, 2=有项目/深入
    jd_level: int      # 0=JD未要求, 1=要求, 2=核心要求
    status: str        # "matched", "partial", "missing"


@dataclass
class ResumeJDHeatmap:
    """简历-JD 热力图分析结果。"""

    match_score: float
    matched: List[str] = field(default_factory=list)
    partial: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)
    heatmap: List[HeatmapCell] = field(default_factory=list)
    resume_skills: List[str] = field(default_factory=list)
    jd_skills: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)
    missing_with_advice: List[Dict[str, str]] = field(default_factory=list)
    category_scores: Dict[str, float] = field(default_factory=dict)


class ResumeHeatmapEngine:
    """简历-JD 热力图引擎。"""

    def __init__(self):
        self.skill_aliases = SKILL_ALIASES
        self.skill_categories = SKILL_CATEGORIES

    def _normalize_skill(self, word: str) -> str:
        """将技能别名标准化。"""
        key = word.lower().strip()
        return self.skill_aliases.get(key, word)

    def extract_resume_skills(self, resume_text: str) -> Dict[str, int]:
        """从简历提取技能及掌握深度。

        返回：{skill: level}，level=1（提及）或 2（有项目/深入）
        """
        text = resume_text.lower()
        found: Dict[str, int] = {}

        # 直接匹配标准化技能
        for alias, canonical in self.skill_aliases.items():
            if self._has_word(text, alias.lower()):
                level = self._assess_resume_skill_level(text, canonical)
                found[canonical] = max(found.get(canonical, 0), level)
                level = self._assess_resume_skill_level(text, canonical)
                found[canonical] = max(found.get(canonical, 0), level)

        # 额外检测一些中文技能词
        cn_skills = {
            "前端": "JavaScript",
            "web 前端": "JavaScript",
            "web前端": "JavaScript",
            "组件库": "工程化",
            "前端工程化": "工程化",
            "状态管理": "Redux",
            "响应式": "HTML/CSS",
            "移动端适配": "HTML/CSS",
            "跨端": "小程序",
            "大前端": "JavaScript",
        }
        for cn, canonical in cn_skills.items():
            if self._has_word(text, cn):
                level = self._assess_resume_skill_level(text, canonical)
                found[canonical] = max(found.get(canonical, 0), level)

        return found

    def _assess_resume_skill_level(self, text: str, skill: str) -> int:
        """判断简历中对技能的掌握深度。"""
        # 如果简历中有项目经验/负责/主导/优化等词，且离技能词不远，认为 level=2
        project_markers = ["负责", "主导", "搭建", "设计", "开发", "优化", "重构", "项目", "实践", "落地"]
        for marker in project_markers:
            # 在技能词附近 30 字符内查找项目 marker
            for match in re.finditer(re.escape(skill.lower()), text):
                start = max(0, match.start() - 30)
                end = min(len(text), match.end() + 30)
                context = text[start:end]
                if marker in context:
                    return 2
        return 1

    def extract_jd_skills(self, jd_text: str) -> Dict[str, int]:
        """从 JD 提取技能及重要程度。"""
        text = jd_text.lower()
        found: Dict[str, int] = {}

        for alias, canonical in self.skill_aliases.items():
            positions = self._find_word_positions(text, alias.lower())
            for pos in positions:
                level = self._assess_jd_skill_level(text, pos, alias.lower())
                found[canonical] = max(found.get(canonical, 0), level)

        return found

    def _has_word(self, text: str, word: str) -> bool:
        """检查 text 中是否包含 word。"""
        return bool(self._find_word_positions(text, word))

    def _find_word_positions(self, text: str, word: str) -> List[int]:
        """查找 word 在 text 中的所有位置（带边界）。"""
        positions = []
        escaped = re.escape(word)
        boundary = r"[\s\(\)\[\]\/\+\,\xB7\u3001\u3002\uff0c\uff1b\uff1a\u201c\u201d\u2018\u2019\u300a\u300b\uff08\uff09\u4e00-\u9fff]"
        # 特殊处理：js/ts 等短别名前不能是点号（避免匹配 node.js 中的 js）
        if word in ('js', 'ts', 'rn'):
            pattern = r"(?<![.\w])" + escaped + r"(?:$|" + boundary + r")"
        else:
            pattern = r"(?:^|" + boundary + r")" + escaped + r"(?:$|" + boundary + r")"
        for match in re.finditer(pattern, text):
            start = match.start()
            if start > 0:
                first = match.group(0)[0]
                if first != word[0] and re.match(boundary, first):
                    start += 1
            positions.append(start)
        return positions

    def _assess_jd_skill_level(self, text: str, pos: int, skill_word: str) -> int:
        """判断 JD 中某技能的重要性。"""
        # 只看技能词前面 6 字符的修饰语（中文 JD 修饰语紧贴前面）
        context = text[max(0, pos - 6):pos]
        strong_words = ["精通", "核心", "必须", "必备", "重点", "深入", "丰富经验", "扎实"]
        weak_words = ["了解", "熟悉", "优先", "加分", "接触过", "更佳", "熟练掌握", "熟练使用"]
        if any(w in context for w in strong_words):
            return 2
        if any(w in context for w in weak_words):
            return 1
        count = text.count(skill_word)
        return 2 if count >= 2 else 1

    def analyze(self, resume_text: str, jd_text: str) -> ResumeJDHeatmap:
        """分析简历和 JD 的匹配热力图。"""
        resume_skills = self.extract_resume_skills(resume_text)
        jd_skills = self.extract_jd_skills(jd_text)

        all_skills = sorted(set(resume_skills.keys()) | set(jd_skills.keys()))

        matched: List[str] = []
        partial: List[str] = []
        missing: List[str] = []
        heatmap: List[HeatmapCell] = []

        for skill in all_skills:
            r_level = resume_skills.get(skill, 0)
            j_level = jd_skills.get(skill, 0)
            category = self.skill_categories.get(skill, "其他")

            if r_level > 0 and j_level > 0:
                status = "matched"
                matched.append(skill)
            elif r_level > 0 and j_level == 0:
                status = "partial"  # 你会但 JD 没要求 → 额外优势
                partial.append(skill)
            elif r_level == 0 and j_level > 0:
                status = "missing"
                missing.append(skill)
            else:
                continue

            heatmap.append(HeatmapCell(
                skill=skill,
                category=category,
                resume_level=r_level,
                jd_level=j_level,
                status=status,
            ))

        # 计算匹配分数（只考虑 JD 要求的技能）
        jd_required = set(jd_skills.keys())
        if jd_required:
            matched_core = {s for s in matched if jd_skills.get(s, 0) == 2}
            matched_normal = {s for s in matched if jd_skills.get(s, 0) == 1}
            # 核心技能权重 2，普通技能权重 1
            total_weight = sum(2 if jd_skills[s] == 2 else 1 for s in jd_required)
            score_weight = sum(2 if s in matched_core else 1 for s in jd_required if s in matched)
            match_score = score_weight / total_weight if total_weight else 0.0
        else:
            match_score = 0.0

        # 分类得分
        category_scores: Dict[str, List[float]] = {}
        for cell in heatmap:
            if cell.status in ("matched", "missing"):
                cat = cell.category
                if cat not in category_scores:
                    category_scores[cat] = []
                weight = 2 if cell.jd_level == 2 else 1
                score = weight if cell.status == "matched" else 0
                category_scores[cat].append((score, weight))

        category_scores_final = {
            cat: (sum(s for s, _ in items) / sum(w for _, w in items) if items else 0.0)
            for cat, items in category_scores.items()
        }

        # 生成缺失技能建议
        missing_with_advice: List[Dict[str, str]] = []
        for skill in missing:
            level = jd_skills.get(skill, 1)
            advice = MISSING_ADVICE_TEMPLATES.get(
                skill,
                f"在简历中补充 {skill} 相关经验，哪怕是小项目或学习经历也可以写。"
            )
            missing_with_advice.append({
                "skill": skill,
                "level": "核心要求" if level == 2 else "一般要求",
                "advice": advice,
            })

        # 整体建议
        suggestions = self._generate_suggestions(
            match_score, matched, missing, partial, jd_skills
        )

        return ResumeJDHeatmap(
            match_score=match_score,
            matched=matched,
            partial=partial,
            missing=missing,
            heatmap=heatmap,
            resume_skills=list(resume_skills.keys()),
            jd_skills=list(jd_skills.keys()),
            suggestions=suggestions,
            missing_with_advice=missing_with_advice,
            category_scores=category_scores_final,
        )

    def _generate_suggestions(
        self,
        match_score: float,
        matched: List[str],
        missing: List[str],
        partial: List[str],
        jd_skills: Dict[str, int],
    ) -> List[str]:
        """生成简历优化建议。"""
        suggestions: List[str] = []

        if match_score >= 0.8:
            suggestions.append("🌟 匹配度很高，简历与 JD 高度契合，可以直接投递。")
        elif match_score >= 0.5:
            suggestions.append(f"✅ 基础匹配度 {match_score:.0%}，补充下面缺失技能后竞争力会显著提升。")
        else:
            suggestions.append(f"⚠️ 当前匹配度 {match_score:.0%}，差距较大，建议重点补齐核心技能或选择更匹配的岗位。")

        # 核心缺失技能
        core_missing = [s for s in missing if jd_skills.get(s, 0) == 2]
        if core_missing:
            suggestions.append(f"🔴 核心缺失技能（JD 重点要求）：{', '.join(core_missing[:5])}。")

        # 普通缺失技能
        normal_missing = [s for s in missing if jd_skills.get(s, 0) == 1]
        if normal_missing:
            suggestions.append(f"🟡 一般缺失技能：{', '.join(normal_missing[:5])}。")

        # 额外优势
        if partial:
            top_partial = partial[:5]
            suggestions.append(f"💎 你的差异化优势（JD 没明确要求但你会）：{', '.join(top_partial)}。面试时主动展示这些技能。")

        # 通用建议
        suggestions.append("📝 优化技巧：把技能从'会什么'改成'用 XX 做了 XX，达到 XX 效果'，量化结果更有说服力。")

        return suggestions


def build_heatmap_matrix(heatmap: List[HeatmapCell]) -> Tuple[List[str], List[str], List[List[int]]]:
    """构建 Plotly 热力图矩阵。

    返回：(skills, categories, matrix)
    matrix[i][0] = 简历掌握度, matrix[i][1] = JD 要求度
    """
    # 按分类分组排序
    sorted_cells = sorted(heatmap, key=lambda c: (c.category, c.skill))
    skills = [c.skill for c in sorted_cells]
    categories = [c.category for c in sorted_cells]
    matrix = [[c.resume_level, c.jd_level] for c in sorted_cells]
    return skills, categories, matrix
