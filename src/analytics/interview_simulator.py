"""AI 面试模拟器 — 基于岗位 RAG + LLM 的对话式模拟面试。

能力:
  1. 对话式面试 — 多轮问答，AI 追问/评分/反馈
  2. 岗位定制 — 基于 RAG 检索真实岗位技能要求定制面试
  3. 多评分维度 — 技术深度/表达清晰度/准确度/完整性
  4. 面试报告 — 聚合评分 + 改进建议 + 参考答案

用法:
  from src.analytics.interview_simulator import InterviewSimulator
  sim = InterviewSimulator()
  session = sim.start_session(
    role="Python后端开发",
    skills=["Python","Django","MySQL"],
    mode="technical"
  )
  response = sim.ask(session_id, "我擅长用Django ORM做数据库优化...")
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "processed" / "jobs.db"
DEFAULT_CHROMA = Path(__file__).resolve().parents[2] / "data" / "chroma_db"


@dataclass
class InterviewSession:
    """单次模拟面试会话。"""
    session_id: str
    role: str
    skills: list[str]
    mode: str  # technical / behavioral / mixed
    jd_context: str = ""
    questions_asked: int = 0
    max_questions: int = 8
    scores: list[dict] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)
    current_question: str = ""
    created_at: str = ""

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "role": self.role,
            "skills": self.skills,
            "mode": self.mode,
            "jd_context": self.jd_context[:500],
            "questions_asked": self.questions_asked,
            "max_questions": self.max_questions,
            "scores": self.scores,
            "current_question": self.current_question,
            "created_at": self.created_at,
        }


class InterviewSimulator:
    """AI 面试模拟器 — 对话式多轮技术面试。"""

    # 评分标准
    SCORING_RUBRIC = {
        "technical_depth": {"name": "技术深度", "weight": 0.35, "max": 10},
        "accuracy": {"name": "准确度", "weight": 0.30, "max": 10},
        "completeness": {"name": "完整度", "weight": 0.20, "max": 10},
        "clarity": {"name": "表达清晰度", "weight": 0.15, "max": 10},
    }

    # 各模式下的提问策略
    MODE_STRATEGY = {
        "technical": {
            "focus": "技术原理、架构设计、性能优化、问题排查、代码实现",
            "follow_up_style": "深入追问技术细节，要求举例说明",
            "sample_questions": [
                "请解释 {skill} 的核心原理，并用一个实际项目举例",
                "在 {role} 中，你如何做性能优化？请具体说明",
                "如果遇到 {skill} 相关的生产问题，你如何排查和修复？",
                "请设计一个高并发场景下的架构方案，并解释你的设计思路",
            ],
        },
        "behavioral": {
            "focus": "团队协作、项目管理、冲突解决、职业规划",
            "follow_up_style": "追问具体情境和决策过程",
            "sample_questions": [
                "请分享一个你推动技术决策的真实案例，结果如何？",
                "当与同事有技术分歧时，你如何处理？",
                "描述一个你主导的复杂项目，最大的挑战是什么？",
                "你未来的职业规划是什么？你为此做了哪些准备？",
            ],
        },
        "mixed": {
            "focus": "技术 + 行为的综合评估",
            "follow_up_style": "技术问题追问深度，行为问题追问细节",
            "sample_questions": [],
        },
    }

    # 从真实岗位 JD 中提取的高频面试题方向
    JD_QUESTION_TEMPLATES = [
        "根据JD要求，你如何看待「{jd_skill}」在这个岗位中的重要性？",
        "JD中提到需要「{jd_skill}」，你在这个领域有哪些实践经验？",
        "我们团队目前正在搭建 {jd_skill} 相关的系统，你会如何设计？",
        "JD要求 {jd_skill} 经验，请描述你做过的最有挑战的相关项目",
    ]

    def __init__(self, db_path: str | Path = DEFAULT_DB, use_llm: bool = False):
        self.db_path = str(db_path)
        self._sessions: dict[str, InterviewSession] = {}
        self._rag_available = False
        self._llm_available = False

        # 可选加载 LLM
        if use_llm:
            try:
                from src.rag.llm_client import get_llm
                self._llm = get_llm()
                self._llm_available = True
            except Exception:
                self._llm = None

            try:
                from src.rag.retriever import get_retriever
                self._retriever = get_retriever()
                self._rag_available = True
            except Exception:
                self._retriever = None
        else:
            self._llm = None
            self._retriever = None

    # ── 会话管理 ──

    def start_session(
        self,
        role: str,
        skills: list[str],
        mode: str = "technical",
        jd_text: str = "",
        max_questions: int = 8,
    ) -> dict[str, Any]:
        """开始一次模拟面试会话。

        参数:
          role: 面试岗位类型
          skills: 面试考查的技能列表
          mode: technical / behavioral / mixed
          jd_text: 可选，JD文本用于定制面试方向
          max_questions: 面试问题数量

        返回 session 信息
        """
        sid = str(uuid.uuid4())[:8]

        session = InterviewSession(
            session_id=sid,
            role=role.strip(),
            skills=[s.strip().lower() for s in skills],
            mode=mode if mode in self.MODE_STRATEGY else "technical",
            jd_context=jd_text[:2000],
            max_questions=max_questions,
            created_at=datetime.now().isoformat(),
        )

        # 生成第一个问题
        first_q = self._generate_question(session)
        session.current_question = first_q
        self._sessions[sid] = session

        return session.to_dict()

    def ask(
        self, session_id: str, answer: str
    ) -> dict[str, Any]:
        """提交回答，获得评分 + 下一个问题。

        返回: {session, score, feedback, next_question, is_complete}
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"error": "会话不存在或已过期"}

        # 评分
        score = self._score_answer(session, session.current_question, answer)
        session.scores.append(score)
        session.history.append({
            "question": session.current_question,
            "answer": answer,
            "score": score,
        })
        session.questions_asked += 1

        # 检查是否结束
        if session.questions_asked >= session.max_questions:
            report = self._generate_report(session)
            return {
                "session": session.to_dict(),
                "score": score,
                "feedback": score["feedback"],
                "next_question": None,
                "is_complete": True,
                "report": report,
            }

        # 生成下一个问题
        next_q = self._generate_question(session)
        session.current_question = next_q

        return {
            "session": session.to_dict(),
            "score": score,
            "feedback": score["feedback"],
            "next_question": next_q,
            "is_complete": False,
        }

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        """获取会话状态。"""
        s = self._sessions.get(session_id)
        return s.to_dict() if s else None

    def end_session(self, session_id: str) -> dict[str, Any] | None:
        """提前结束并生成报告。"""
        s = self._sessions.get(session_id)
        if not s:
            return None
        return self._generate_report(s)

    # ── 内部方法 ──

    def _generate_question(self, session: InterviewSession) -> str:
        """智能生成面试问题。"""
        q_num = session.questions_asked + 1
        strategy = self.MODE_STRATEGY.get(session.mode, self.MODE_STRATEGY["technical"])

        # 尝试用 LLM 生成
        if self._llm_available and self._llm:
            try:
                llm_q = self._llm_generate_question(session, q_num)
                if llm_q and len(llm_q) > 10:
                    return llm_q
            except Exception:
                pass

        # fallback: 模板生成
        return self._template_question(session, q_num, strategy)

    def _llm_generate_question(self, session: InterviewSession, q_num: int) -> str | None:
        """用 Ollama 生成面试问题。"""
        from langchain_ollama import ChatOllama
        from src.rag.config import OLLAMA_BASE_URL

        llm = ChatOllama(
            model="qwen2.5:7b",
            base_url=OLLAMA_BASE_URL,
            temperature=0.7,
            max_tokens=200,
        )

        context_parts = [f"面试岗位: {session.role}", f"考察技能: {', '.join(session.skills)}"]
        if session.jd_context:
            context_parts.append(f"JD摘要: {session.jd_context[:500]}")

        # 加入 RAG 上下文
        if self._rag_available and self._retriever:
            try:
                rag_docs = self._retriever.search(
                    f"{session.role} {' '.join(session.skills)}", k=3
                )
                for doc in rag_docs:
                    context_parts.append(f"岗位: {doc.get('title','')} @ {doc.get('company','')}")
                    context_parts.append(f"描述: {doc.get('description','')[:300]}")
            except Exception:
                pass

        prompt = f"""你是一位资深技术面试官。请为以下候选人出一个面试问题。

{chr(10).join(context_parts)}

已问问题数: {q_num}
面试模式: {session.mode}
当前第 {q_num} 题

要求:
- 问题要有深度，考察实际能力而非背诵
- 如果是第1-2题，可以从基础开始
- 如果已到第 {q_num} 题，可以问更深入或开放性的问题
- 只输出问题，不要解释、不要称呼候选人

面试问题:"""

        resp = llm.invoke(prompt)
        return resp.content.strip() if hasattr(resp, "content") else str(resp).strip()

    def _template_question(self, session: InterviewSession, q_num: int,
                           strategy: dict) -> str:
        """模板生成兜底问题。"""
        import random

        sk = random.choice(session.skills or ["Python"]) if session.skills else "Python"

        # 前期基础，后期深入
        if q_num <= 2:
            templates = [
                f"请介绍一下你对 {sk} 的理解，以及在实际项目中是如何使用的？",
                f"在 {session.role} 中，{sk} 通常用来解决什么问题？请举例说明",
                f"说说你对 {sk} 最熟悉的一个特性或模块，它解决了什么实际问题？",
            ]
        elif q_num <= 5:
            templates = [
                f"如果 {sk} 相关的系统出现了性能瓶颈，你会从哪些方面排查和优化？",
                f"请对比 {sk} 与其他类似技术的优缺点，什么场景下你会选择 {sk}？",
                f"在团队中使用 {sk} 时，你遇到过最大的挑战是什么？是怎么解决的？",
                f"请设计一个用 {sk} 解决的实际架构方案，说明你的设计思路",
            ]
        else:
            # 综合性/开放性
            multi_skill = "、".join(session.skills[:3])
            templates = [
                f"结合 {multi_skill}，你认为一个优秀的 {session.role} 应该具备哪些核心能力？",
                f"如果你入职后负责一个新的 {session.role} 项目，从零开始你会如何规划和推进？",
                "请分享一个你认为自己做得很好的技术项目，遇到了哪些困难以及如何克服的？",
                "你认为未来2-3年，这个领域最关键的技术趋势是什么？你如何跟上潮流？",
            ]

        return random.choice(templates)

    def _score_answer(self, session: InterviewSession, question: str,
                      answer: str) -> dict[str, Any]:
        """对回答进行多维度评分。"""
        if not answer or len(answer) < 5:
            return self._empty_score()

        # 使用 LLM 评分
        if self._llm_available and self._llm:
            try:
                return self._llm_score(session, question, answer)
            except Exception:
                pass

        # 规则评分 fallback
        return self._rule_based_score(answer)

    def _llm_score(self, session: InterviewSession, question: str,
                   answer: str) -> dict:
        """LLM 评分。"""
        from langchain_ollama import ChatOllama
        from src.rag.config import OLLAMA_BASE_URL

        llm = ChatOllama(
            model="qwen2.5:7b",
            base_url=OLLAMA_BASE_URL,
            temperature=0.3,
            max_tokens=400,
        )

        prompt = f"""你是资深技术面试官。请对以下回答按4个维度打分(1-10分)。

岗位: {session.role}
考察技能: {', '.join(session.skills)}
问题: {question}

候选回答: {answer}

评分维度:
- technical_depth(技术深度): 回答是否体现深入的技术理解
- accuracy(准确度): 技术内容是否正确
- completeness(完整度): 回答是否全面
- clarity(表达清晰度): 表达是否清晰有条理

请用JSON格式返回，包含3行简短反馈:
{{"scores": {{"technical_depth": 7, "accuracy": 8, "completeness": 6, "clarity": 7}}, "feedback": "反馈内容", "improvement": "改进建议"}}

只返回JSON:"""

        resp = llm.invoke(prompt)
        content = resp.content.strip() if hasattr(resp, "content") else str(resp).strip()

        # 解析 JSON
        try:
            # 提取 JSON 块
            json_match = re.search(r'\{[\s\S]*\}', content)
            if json_match:
                data = json.loads(json_match.group())
                scores = data.get("scores", {})
                return {
                    "technical_depth": max(1, min(10, scores.get("technical_depth", 5))),
                    "accuracy": max(1, min(10, scores.get("accuracy", 5))),
                    "completeness": max(1, min(10, scores.get("completeness", 5))),
                    "clarity": max(1, min(10, scores.get("clarity", 5))),
                    "feedback": data.get("feedback", "回答已记录"),
                    "improvement": data.get("improvement", "建议准备更多实际案例"),
                }
        except (json.JSONDecodeError, KeyError, TypeError):
            pass

        return self._rule_based_score(answer)

    def _rule_based_score(self, answer: str) -> dict:
        """规则兜底评分。"""
        length = len(answer)
        has_code = bool(re.search(r'```|def |class |function|import |从|首先|然后|最后', answer))
        has_example = bool(re.search(r'举例|例如|比如|项目中|实际|案例|做过', answer))
        has_detail = bool(re.search(r'因为|所以|核心|原理|本质|基础|底层|架构', answer))

        tech = min(10, max(3, 3 + has_code * 3 + has_detail * 3))
        acc = min(10, max(3, 4 + has_code * 2 + has_detail * 2))
        comp = min(10, max(3, 3 + has_example * 3 + (min(length, 500) // 100)))
        clar = min(10, max(4, 5 + has_example * 1 + (min(length, 300) // 100)))

        tips = []
        if not has_code or "```" not in answer:
            tips.append("答案中缺少具体代码/技术细节")
        if not has_example:
            tips.append("建议补充实际项目案例")
        if length < 80:
            tips.append("回答偏短，建议展开详细描述")

        return {
            "technical_depth": tech,
            "accuracy": acc,
            "completeness": comp,
            "clarity": clar,
            "feedback": "；".join(tips) if tips else "回答结构清晰，建议补充更多技术细节",
            "improvement": "准备1-2个完整项目案例，包含背景/方案/结果",
        }

    def _empty_score(self) -> dict:
        return {
            "technical_depth": 1, "accuracy": 1, "completeness": 1, "clarity": 1,
            "feedback": "回答缺失或过短",
            "improvement": "请尝试回答，哪怕表达不完整也比沉默好",
        }

    def _generate_report(self, session: InterviewSession) -> dict[str, Any]:
        """生成面试报告。"""
        scores = session.scores
        if not scores:
            return {"message": "无评分记录"}

        avg_scores = {}
        for dim in self.SCORING_RUBRIC:
            dim_scores = [s[dim] for s in scores if dim in s]
            avg_scores[dim] = round(np.mean(dim_scores), 1) if dim_scores else 0

        # 加权总分
        weighted = sum(
            avg_scores.get(dim, 0) * info["weight"]
            for dim, info in self.SCORING_RUBRIC.items()
        )
        total = round(weighted, 1)

        # 评级
        if total >= 8.5:
            grade = "S"
            grade_text = "非常优秀 — 技术深度和表达都很出色"
        elif total >= 7.0:
            grade = "A"
            grade_text = "优秀 — 技术基础扎实，表达清晰"
        elif total >= 5.5:
            grade = "B"
            grade_text = "良好 — 有一定基础，需加强深度和案例"
        elif total >= 4.0:
            grade = "C"
            grade_text = "需要提升 — 建议系统性补强技术和项目经验"
        else:
            grade = "D"
            grade_text = "需要大幅提升 — 建议重新梳理基础知识和项目经历"

        # 逐题趋势
        trend = [s.get("technical_depth", 0) for s in scores]

        # 改进建议
        improvements = list(set(
            s.get("improvement", "") for s in scores if s.get("improvement")
        ))

        return {
            "session_id": session.session_id,
            "role": session.role,
            "mode": session.mode,
            "questions_asked": session.questions_asked,
            "total_score": total,
            "grade": grade,
            "grade_text": grade_text,
            "dimension_scores": avg_scores,
            "trend": trend,
            "trend_text": "持续上升 ⬆" if len(trend) >= 2 and trend[-1] > trend[0]
                          else "波动" if len(trend) >= 2 and trend[-1] != trend[0]
                          else "平稳",
            "improvements": improvements[:5],
            "detail_scores": scores,
        }
