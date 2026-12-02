"""简历-JD 热力图引擎测试。"""

import pytest

from src.analytics.resume_heatmap import ResumeHeatmapEngine, build_heatmap_matrix


@pytest.fixture
def engine():
    return ResumeHeatmapEngine()


class TestSkillExtraction:
    """技能提取测试。"""

    def test_extract_js_ts_react(self, engine):
        resume = "熟练使用 JavaScript、TypeScript 和 React 开发 Web 应用。"
        skills = engine.extract_resume_skills(resume)
        assert "JavaScript" in skills
        assert "TypeScript" in skills
        assert "React" in skills

    def test_extract_aliases(self, engine):
        resume = "有 js/ts 开发经验，熟悉 vue3 和 nodejs。"
        skills = engine.extract_resume_skills(resume)
        assert "JavaScript" in skills
        assert "TypeScript" in skills
        assert "Vue" in skills
        assert "Node.js" in skills

    def test_assess_resume_skill_level(self, engine):
        resume = "负责公司核心交易系统前端开发，使用 React 重构了旧版后台。"
        skills = engine.extract_resume_skills(resume)
        # React 在"负责""重构"附近，应该是 level 2
        assert skills.get("React") == 2

    def test_extract_jd_core_skill(self, engine):
        jd = "精通 React，熟练掌握 TypeScript，有 Node.js 项目经验优先。"
        skills = engine.extract_jd_skills(jd)
        assert skills.get("React") == 2  # 精通
        assert skills.get("TypeScript") == 1  # 熟练掌握
        assert skills.get("Node.js") == 1  # 优先（加分项）


class TestHeatmapAnalysis:
    """热力图分析测试。"""

    def test_matched_missing_partial(self, engine):
        resume = "熟练使用 React、TypeScript、Webpack。"
        jd = "精通 React，熟练掌握 TypeScript，必须有 Node.js 经验，了解 Vue。"
        result = engine.analyze(resume, jd)

        assert "React" in result.matched
        assert "TypeScript" in result.matched
        assert "Node.js" in result.missing
        assert "Vue" in result.missing
        # Webpack 你会但 JD 没要求，是 partial
        assert "Webpack" in result.partial

    def test_match_score_calculation(self, engine):
        resume = "熟练使用 React、TypeScript。"
        jd = "精通 React（核心），熟练使用 TypeScript（一般），必须有 Node.js（核心）。"
        result = engine.analyze(resume, jd)

        # React 核心匹配=2，TS 一般匹配=1，Node 核心缺失=0，总权重=2+1+2=5，得分=3/5=0.6
        assert 0.55 <= result.match_score <= 0.65

    def test_empty_inputs(self, engine):
        result = engine.analyze("", "")
        assert result.match_score == 0.0
        assert result.heatmap == []

    def test_suggestions_generated(self, engine):
        resume = "会 React。"
        jd = "精通 React，必须有 Node.js，熟悉 TypeScript。"
        result = engine.analyze(resume, jd)

        assert len(result.suggestions) >= 3
        assert any("匹配度" in s for s in result.suggestions)
        assert any("缺失" in s for s in result.suggestions)

    def test_missing_with_advice(self, engine):
        resume = "会 React。"
        jd = "必须有 Node.js 和 TypeScript。"
        result = engine.analyze(resume, jd)

        advice_skills = {item["skill"] for item in result.missing_with_advice}
        assert "Node.js" in advice_skills
        assert "TypeScript" in advice_skills

        node_advice = next(item for item in result.missing_with_advice if item["skill"] == "Node.js")
        assert "Node.js" in node_advice["advice"]


class TestHeatmapMatrix:
    """热力图矩阵构建测试。"""

    def test_build_matrix(self, engine):
        resume = "熟练使用 React、TypeScript。"
        jd = "精通 React，熟练使用 TypeScript。"
        result = engine.analyze(resume, jd)
        skills, categories, matrix = build_heatmap_matrix(result.heatmap)

        assert len(skills) == len(categories) == len(matrix)
        assert "React" in skills
        assert "TypeScript" in skills
        # matrix 每行 2 列：简历掌握度 / JD 要求度
        assert all(len(row) == 2 for row in matrix)


class TestRealWorldScenario:
    """真实场景测试。"""

    def test_byte_frontend_storage_tob(self, engine):
        """字节跳动存储 ToB 前端岗位 + 用户简历。"""
        resume = """
        5 年前端开发经验，熟练使用 JavaScript、TypeScript、React、Vue、HTML/CSS。
        自学 Java、Python 和深度学习，有机器学习项目经验。
        负责公司核心后台系统开发，使用 React + TypeScript 重构旧版系统，性能优化 30%。
        了解 Node.js，能独立完成简单后端接口。
        """
        jd = """
        前端高级开发工程师 - 存储ToB
        1、本科及以上学历，计算机、通信和电子信息科学等相关理工科专业优先；
        2、熟练运用TypeScript、Node.js、React、Vue等主流前端技术，具备足够扎实的前端技术基础；
        3、具备丰富的PC端业务开发经验，能够迅速切换融入团队，熟悉多人协作开发流程；
        4、具备超强的执行力和Ownership，从团队视角和业务视角出发；
        5、熟悉或从事过云业务者优先，有DDD实践经验者优先，工程化经验丰富者优先。
        """
        result = engine.analyze(resume, jd)

        assert result.match_score > 0.5
        assert "React" in result.matched
        assert "TypeScript" in result.matched
        assert "Node.js" in result.matched or "Node.js" in result.missing
        assert "Python" in result.partial or "Python" in result.matched
        assert "深度学习" in result.partial or "深度学习" in result.matched

        # 应该有缺失技能建议
        assert len(result.missing_with_advice) > 0
