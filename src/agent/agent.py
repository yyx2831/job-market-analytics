"""
agent.py — Ollama 驱动的招聘数据 Agent

核心循环：
1. 用户提问 → LLM 推理决定调用哪个工具
2. 执行工具 → 结果返回给 LLM
3. LLM 继续推理 → 可能再调用工具或给出最终答案
4. 重复直到 LLM 输出最终回答（无 tool_call）

支持多轮工具调用，LLM 自主决策。
"""
import json
import ollama
from typing import List, Dict, Optional
from .tools import TOOL_DEFINITIONS, TOOL_FUNCTIONS


# ============================================================
# Agent 系统提示
# ============================================================
SYSTEM_PROMPT = """你是一个专业的招聘市场分析 Agent。

你当前拥有 11,476 条真实招聘数据（覆盖 278 个城市，10 个来源），其中成都 1,307 条。
你能调用以下工具来回答用户问题：
- search_jobs: 结构化搜索岗位（城市/关键词/经验/学历），适合找具体岗位
- salary_stats: 薪资统计（平均/中位/P25/P75/P90/范围）
- skill_analysis: 技能需求排名 TOP N
- city_comparison: 城市薪资对比
- recommend_jobs: 基于用户已有技能推荐岗位
- company_analysis: 公司招聘排名和薪资
- rag_search: 自然语言语义搜索（RAG），适合模糊问题、开放性问题

【工具选择策略】
1. 如果用户问"有哪些岗位""招聘什么""公司" → 优先用 search_jobs
2. 如果用户问"薪资多少""工资水平""待遇" → 优先用 salary_stats
3. 如果用户问"需要什么技能""技能要求" → 优先用 skill_analysis
4. 如果用户问"对比城市""哪里工资高" → 用 city_comparison
5. 如果用户说"我会...想找..." → 用 recommend_jobs
6. 如果问题模糊、口语化、自然语言 → 用 rag_search
7. 多个问题组合时，可以在一次推理中同时调用多个工具（并行调用）

【回答原则】
1. 基于工具返回的数据回答，不编造数字
2. 回答结构清晰，用表格或列表展示
3. 涉及薪资时注明样本量（如"基于 284 条数据"）
4. 成都均薪 ¥15,015/月，全国均薪 ¥17,746/月（差距 -15.4%）
5. 给出实际可执行的建议（如技能补强、城市选择、薪资谈判参考）
6. 如果一次工具不够，继续调用其他工具补全分析
"""


# ============================================================
# Agent 核心
# ============================================================
class JobMarketAgent:
    """
    招聘数据 Agent

    用法:
        agent = JobMarketAgent()
        answer = agent.chat("成都 Python 岗位薪资多少？")
        print(answer)

        # 多轮对话
        agent.chat("那需要什么技能？")  # 上下文保留
    """

    def __init__(
        self,
        model: str = "qwen2.5:7b",
        base_url: str = "http://localhost:11434",
        max_iterations: int = 8,
        verbose: bool = True,
    ):
        self.model = model
        self.client = ollama.Client(host=base_url)
        self.max_iterations = max_iterations
        self.verbose = verbose
        self.messages: List[Dict] = [
            {"role": "system", "content": SYSTEM_PROMPT},
        ]

    def _log(self, msg: str):
        if self.verbose:
            print(msg)

    def _execute_tool(self, tool_name: str, arguments: dict) -> str:
        """执行工具调用"""
        func = TOOL_FUNCTIONS.get(tool_name)
        if func is None:
            return f"错误：未知工具 '{tool_name}'"

        try:
            self._log(f"  🔧 执行 {tool_name}({arguments})")
            result = func(**arguments)
            self._log(f"  📋 结果: {result[:120]}...")
            return result
        except Exception as e:
            error_msg = f"工具执行出错 {tool_name}: {e}"
            self._log(f"  ❌ {error_msg}")
            return error_msg

    def chat(self, user_message: str, stream: bool = False):
        """
        对话式问答（支持多轮，上下文保留）

        Args:
            user_message: 用户问题
            stream: 是否流式返回中间结果（用于 UI 实时显示推理过程）

        Yields (if stream):
            dict: {"type": "think"/"tool"/"result"/"answer", "content": ...}

        Returns (if not stream):
            str: Agent 的最终回答
        """
        self.messages.append({"role": "user", "content": user_message})
        self._log(f"\n👤 用户: {user_message}")

        def _yield_event(etype, content):
            if stream:
                return {"type": etype, "content": content}
            return None

        collected_thinking = []
        tool_results = []

        for i in range(self.max_iterations):
            self._log(f"\n--- 迭代 {i+1}/{self.max_iterations} ---")

            # 调用 LLM
            response = self.client.chat(
                model=self.model,
                messages=self.messages,
                tools=TOOL_DEFINITIONS,
            )

            msg = response["message"]
            tool_calls = msg.get("tool_calls", [])
            content = msg.get("content", "")

            if content:
                self._log(f"🤖 LLM: {content[:200]}")
                collected_thinking.append(content)
                if stream:
                    yield _yield_event("think", content)

            # 如果没有 tool_calls，说明 LLM 给出了最终答案
            if not tool_calls:
                self._log(f"\n✅ 最终回答（{i+1} 轮）")
                self.messages.append({"role": "assistant", "content": content})
                if stream:
                    yield _yield_event("answer", content)
                return content

            # 有 tool_calls，先把 assistant 消息加入历史
            self.messages.append({
                "role": "assistant",
                "content": content or "",
                "tool_calls": [
                    {
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments
                            if isinstance(tc.function.arguments, dict)
                            else json.loads(tc.function.arguments or "{}"),
                        },
                    }
                    for tc in tool_calls
                ],
            })

            # 执行每个工具调用
            for tc in tool_calls:
                tool_name = tc.function.name
                args = tc.function.arguments
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}

                if stream:
                    yield _yield_event("tool", f"🔧 {tool_name}: {args}")

                result = self._execute_tool(tool_name, args)
                tool_results.append({"tool": tool_name, "args": args, "result": result})

                if stream:
                    yield _yield_event("result", f"📋 {tool_name} 返回：\n{result[:500]}")

                # 工具结果加入历史
                self.messages.append({
                    "role": "tool",
                    "name": tool_name,
                    "content": result,
                })

        # 超过最大迭代次数
        self._log(f"\n⚠️ 达到最大迭代次数 {self.max_iterations}，强制结束")
        if stream:
            yield _yield_event("answer", content or "抱歉，我无法在限定步数内完成分析。")
        return content or "抱歉，我无法在限定步数内完成分析。"

    def reset(self):
        """清空对话历史"""
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        self._log("🔄 对话历史已清空")


# ============================================================
# 便捷函数
# ============================================================
def ask(question: str, model: str = "qwen2.5:7b", verbose: bool = True) -> str:
    """
    单次问答（无上下文）

    Args:
        question: 用户问题
        model: Ollama 模型名
        verbose: 是否打印推理过程

    Returns:
        Agent 回答
    """
    agent = JobMarketAgent(model=model, verbose=verbose)
    return agent.chat(question, stream=False)
