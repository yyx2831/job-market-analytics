"""面试准备工坊 — 测试。"""

import pytest
from src.analytics.interview_prep import InterviewPrep, UserProfile, CANNED_TEMPLATES, ALL_INTERVIEW_QUESTIONS


# ══════════════════════════════════════════════════════════════
# Fixtures
# ══════════════════════════════════════════════════════════════

@pytest.fixture
def prep():
    return InterviewPrep(db_path="data/processed/jobs.db")


@pytest.fixture
def user_profile():
    return UserProfile(
        name="测试用户",
        years_of_exp="5-6年",
        current_role="前端开发工程师",
        current_salary=13000,
        skills=["JavaScript", "TypeScript", "React", "Vue", "HTML", "CSS"],
        bonus_skills=["Java", "Python", "深度学习"],
    )


@pytest.fixture
def bytedance_jd():
    return """
岗位：前端高级开发工程师 - 存储ToB
公司：字节跳动

岗位职责：
1、支持火山引擎云存储业务，实现功能快速对齐，完成产品矩阵填充；
2、负责存储产品(数据库/中间件/文件存储)控制面维护迭代，不断为企业客户提供更新更好用的功能和体验；
3、致力于打造性能卓越、质量可靠、体验丝滑的PC端使用体验，从工程化、设计模式、端到端、全链路等各个维度追求业内最佳实践。

岗位要求：
1、本科及以上学历，计算机、通信和电子信息科学等相关理工科专业优先；
2、熟练运用TypeScript、Node.js、React、Vue等主流前端技术，具备足够扎实的前端技术基础，了解业界流行的中台系统前端架构方案细节；
3、具备丰富的PC端业务开发经验，能够迅速切换融入团队，熟悉多人协作开发流程；
4、具备超强的执行力和Ownership，从团队视角和业务视角出发，主动为团队和业务的质量、效率、体验负责；
5、熟悉或从事过云业务者优先，有DDD实践经验者优先，工程化经验丰富者优先。
"""


# ══════════════════════════════════════════════════════════════
# 1. JD 深度解读
# ══════════════════════════════════════════════════════════════

class TestJDDeepAnalysis:
    """JD 深度解读测试。"""

    def test_extract_explicit_skills(self, prep, bytedance_jd):
        result = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        skills = result["explicit_skills"]
        assert "TypeScript" in skills
        assert "React" in skills
        assert "Vue" in skills
        assert "Node.js" in skills
        assert len(skills) >= 4

    def test_infer_implicit_skills(self, prep, bytedance_jd):
        result = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        implicit = result["implicit_skills"]
        # 存储ToB应该推断出中后台/工程化等
        assert len(implicit) >= 1

    def test_detect_red_flags(self, prep):
        jd_with_flags = "需要抗压能力强，能接受加班和快速迭代"
        result = prep.analyze_jd_deep(jd_with_flags)
        flags = result["red_flags"]
        assert len(flags) >= 2
        keywords = [f["keyword"] for f in flags]
        assert "抗压" in keywords
        assert "加班" in keywords

    def test_no_red_flags(self, prep, bytedance_jd):
        result = prep.analyze_jd_deep(bytedance_jd)
        # 字节 JD 中没有明显的红旗词
        assert len(result["red_flags"]) == 0

    def test_exam_focus(self, prep, bytedance_jd):
        result = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        focus = result["exam_focus"]
        assert len(focus) >= 3
        categories = [f["category"] for f in focus]
        assert "技术深度" in categories
        assert "行为面" in categories

    def test_extract_experience(self, prep, bytedance_jd):
        result = prep.analyze_jd_deep(bytedance_jd)
        # JD 中没有明确年限要求，可能返回空字符串
        assert isinstance(result["experience"], str)

    def test_extract_education(self, prep, bytedance_jd):
        result = prep.analyze_jd_deep(bytedance_jd)
        assert result["education"] == "本科"

    def test_quality_assessment(self, prep, bytedance_jd):
        result = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        q = result["quality"]
        assert q["score"] >= 50
        assert q["level"] in ("高", "中", "低")

    def test_empty_jd(self, prep):
        result = prep.analyze_jd_deep("")
        assert "error" in result

    def test_company_lookup(self, prep, bytedance_jd):
        result = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        if result.get("company_info"):
            assert "company_size" in result["company_info"]

    def test_implicit_skills_for_ai_direction(self, prep):
        jd = "负责豆包AI大模型前端交互开发"
        result = prep.analyze_jd_deep(jd, "字节跳动", "前端开发")
        implicit = result["implicit_skills"]
        assert "Python" in implicit or "流式输出" in implicit

    def test_all_skills_combined(self, prep, bytedance_jd):
        result = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        all_skills = result["all_skills"]
        assert len(all_skills) >= len(result["explicit_skills"])


# ══════════════════════════════════════════════════════════════
# 2. 面试题预测
# ══════════════════════════════════════════════════════════════

class TestQuestionGeneration:
    """面试题预测测试。"""

    def test_generate_technical_questions(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        questions = prep.generate_questions(jd_analysis, user_profile)
        assert len(questions["technical"]) > 0
        # 应该包含 React/Vue/TypeScript 的题
        skills_in_questions = {q["skill"] for q in questions["technical"]}
        assert "React" in skills_in_questions or "Vue" in skills_in_questions

    def test_user_has_skill_flag(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        questions = prep.generate_questions(jd_analysis, user_profile)
        # 用户会 React，应该标记为 True
        react_qs = [q for q in questions["technical"] if q["skill"] == "React"]
        if react_qs:
            assert react_qs[0]["user_has_skill"] == True

    def test_weak_area_flag(self, prep, user_profile):
        # JD 要求 Docker 但用户不会
        jd = "需要 Docker 和 Kubernetes 经验，熟悉微服务架构"
        jd_analysis = prep.analyze_jd_deep(jd)
        questions = prep.generate_questions(jd_analysis, user_profile)
        docker_qs = [q for q in questions["technical"] if q["skill"] == "Docker"]
        if docker_qs:
            assert docker_qs[0]["user_has_skill"] == False
            assert docker_qs[0]["advice"] == "重点准备"

    def test_project_questions(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        questions = prep.generate_questions(jd_analysis, user_profile)
        assert len(questions["project"]) >= 2

    def test_behavioral_questions(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        questions = prep.generate_questions(jd_analysis, user_profile)
        assert len(questions["behavioral"]) >= 5
        # 应该有自我介绍
        intros = [q for q in questions["behavioral"] if "自我介绍" in q["question"]]
        assert len(intros) >= 1

    def test_reverse_questions(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        questions = prep.generate_questions(jd_analysis, user_profile)
        assert len(questions["reverse"]) >= 3

    def test_stats(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        questions = prep.generate_questions(jd_analysis, user_profile)
        stats = questions["stats"]
        assert stats["total"] > 0
        assert stats["tech_count"] > 0
        assert stats["weak_areas"] >= 0

    def test_frontend_specific_questions(self, prep):
        """验证前端专项题库存在。"""
        assert "JavaScript" in ALL_INTERVIEW_QUESTIONS
        assert "TypeScript" in ALL_INTERVIEW_QUESTIONS
        assert "React" in ALL_INTERVIEW_QUESTIONS
        assert "Vue" in ALL_INTERVIEW_QUESTIONS
        assert "CSS" in ALL_INTERVIEW_QUESTIONS
        assert "Node.js" in ALL_INTERVIEW_QUESTIONS
        # 确保有足够的题
        assert len(ALL_INTERVIEW_QUESTIONS["React"]) >= 8
        assert len(ALL_INTERVIEW_QUESTIONS["JavaScript"]) >= 8


# ══════════════════════════════════════════════════════════════
# 3. 话术罐头
# ══════════════════════════════════════════════════════════════

class TestCannedAnswers:
    """话术罐头测试。"""

    def test_self_intro(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        canned = prep.generate_canned_answers(jd_analysis, user_profile)
        intro = canned["self_intro"]
        assert "5-6年" in intro
        assert "前端" in intro
        assert "字节跳动" in intro

    def test_star_template(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd)
        canned = prep.generate_canned_answers(jd_analysis, user_profile)
        assert "Situation" in canned["star_template"]
        assert "Task" in canned["star_template"]
        assert "Action" in canned["star_template"]
        assert "Result" in canned["star_template"]

    def test_leave_reasons(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd)
        canned = prep.generate_canned_answers(jd_analysis, user_profile)
        assert len(canned["leave_reasons"]) == 3
        # 至少第一个模板应该包含年限信息
        assert "5-6年" in canned["leave_reasons"][0] or "前端" in canned["leave_reasons"][0]

    def test_salary_talk(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd)
        canned = prep.generate_canned_answers(jd_analysis, user_profile)
        salary = canned["salary_talk"]
        assert "13" in salary  # 当前薪资 13K
        assert "弹性" in salary

    def test_why_company(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        canned = prep.generate_canned_answers(jd_analysis, user_profile)
        why = canned["why_company"]
        assert "字节跳动" in why


# ══════════════════════════════════════════════════════════════
# 4. 匹配度报告
# ══════════════════════════════════════════════════════════════

class TestMatchReport:
    """匹配度报告测试。"""

    def test_match_rate(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        report = prep.match_report(jd_analysis, user_profile)
        assert 0 <= report["match_rate"] <= 1
        # 用户会 React/Vue/TS/JS，匹配度应该不错
        assert report["match_rate"] >= 0.3

    def test_matched_skills(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        report = prep.match_report(jd_analysis, user_profile)
        assert "React" in report["matched_skills"] or "Vue" in report["matched_skills"]
        assert "TypeScript" in report["matched_skills"]

    def test_missing_skills(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        report = prep.match_report(jd_analysis, user_profile)
        # Node.js 用户不会
        if "Node.js" in report["missing_skills"]:
            remedies = [g for g in report["gap_remedies"] if g["skill"] == "Node.js"]
            assert len(remedies) >= 1

    def test_extra_skills(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        report = prep.match_report(jd_analysis, user_profile)
        # Java/Python/深度学习 是用户的额外优势
        assert "Java" in report["extra_skills"] or "Python" in report["extra_skills"]

    def test_recommendation(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        report = prep.match_report(jd_analysis, user_profile)
        assert report["recommendation"] in (
            "强烈推荐投递", "值得投递", "可以尝试", "谨慎评估"
        )

    def test_gap_remedies_not_empty(self, prep, user_profile):
        """用户不会 Docker，应该有补救话术。"""
        jd = "需要 Docker 经验"
        jd_analysis = prep.analyze_jd_deep(jd)
        report = prep.match_report(jd_analysis, user_profile)
        if report["missing_skills"]:
            assert len(report["gap_remedies"]) > 0

    def test_highlights(self, prep, user_profile, bytedance_jd):
        jd_analysis = prep.analyze_jd_deep(bytedance_jd, "字节跳动", "前端高级开发工程师")
        report = prep.match_report(jd_analysis, user_profile)
        # 用户有复合背景，应该有亮点
        assert len(report["highlights"]) >= 1


# ══════════════════════════════════════════════════════════════
# 5. 数据库查询
# ══════════════════════════════════════════════════════════════

class TestDatabaseQuery:
    """数据库查询测试。"""

    def test_search_jobs(self, prep):
        results = prep.search_jobs_for_prep(keyword="前端", city="成都", limit=5)
        assert len(results) > 0
        assert "title" in results[0]
        assert "id" in results[0]

    def test_get_job_from_db(self, prep):
        # 先搜一个再加载
        results = prep.search_jobs_for_prep(keyword="前端", city="成都", limit=1)
        if results:
            job = prep.get_job_from_db(results[0]["id"])
            assert job is not None
            assert "title" in job
            assert "description" in job

    def test_get_nonexistent_job(self, prep):
        job = prep.get_job_from_db(999999)
        assert job is None

    def test_market_median(self, prep):
        median = prep._get_market_median("成都")
        assert median > 0


# ══════════════════════════════════════════════════════════════
# 6. UserProfile
# ══════════════════════════════════════════════════════════════

class TestUserProfile:
    """用户画像测试。"""

    def test_default_profile(self):
        p = UserProfile()
        assert p.years_of_exp == "5-6年"
        assert p.current_salary == 13000
        assert "JavaScript" in p.skills
        assert "Java" in p.bonus_skills

    def test_all_skills(self, user_profile):
        all_s = user_profile.all_skills
        assert "React" in all_s
        assert "Python" in all_s
        assert "Java" in all_s

    def test_tech_stack_str(self, user_profile):
        ts = user_profile.tech_stack_str
        assert "JavaScript" in ts
        assert "Java" in ts or "Python" in ts
