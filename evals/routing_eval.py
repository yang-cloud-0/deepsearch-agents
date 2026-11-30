"""
子智能体路由评测（二次开发新增）

多智能体系统最典型的错误不是“某个助手答错”，而是**主智能体派错了助手**：
该查数据库的去搜了网络，或者为了保险三个助手全叫一遍（原提示词里写着
“如果边界并不明确，则全部使用”），既慢又贵，还会把无关信息混进报告。

这个脚本用标注过“应该派给哪些助手”的问题来量化路由质量：
  - 精确命中：实际调用的助手集合 == 标注集合
  - 覆盖：标注的助手都被调用了（可能多叫）
  - 多派：调用了标注之外的助手，统计次数
  - 漏派：该叫的没叫
  - 同助手追加调用：每题实际调用总数减去不同助手数

为了只评测“路由”而不受外部服务影响，三个子智能体的工具换成了评测桩：
返回固定的占位资料，不访问 Tavily / MySQL / RAGFlow。主智能体的模型、
系统提示词、子智能体的 name / description / system_prompt 与线上完全一致。
因此只需要配置大模型的 key 就能跑：

    python -m evals.routing_eval --tag qwen-max
    python -m evals.routing_eval --tag qwen-max --only db1,mix4

结果写入 evals/results/<tag>.json，并打印汇总表。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from langchain_core.tools import BaseTool

ROOT = Path(__file__).resolve().parent
QUESTIONS_FILE = ROOT / "routing_questions.json"
RESULTS_DIR = ROOT / "results"
SUBAGENT_NAMES = ("网络搜索助手", "数据库查询助手", "RAGFlow助手")


@dataclass
class RoutingResult:
    id: str
    question: str
    expected: list[str]
    called: list[str] = field(default_factory=list)  # 按调用顺序，可重复
    error: str = ""
    seconds: float = 0.0
    dispatches: list[dict[str, str]] = field(default_factory=list)

    @property
    def called_set(self) -> set[str]:
        return set(self.called)

    @property
    def repeat_calls(self) -> int:
        return len(self.called) - len(self.called_set)

    @property
    def exact(self) -> bool:
        return not self.error and self.called_set == set(self.expected)

    @property
    def covered(self) -> bool:
        return not self.error and set(self.expected) <= self.called_set

    @property
    def extra(self) -> list[str]:
        return sorted(self.called_set - set(self.expected))

    @property
    def missing(self) -> list[str]:
        return sorted(set(self.expected) - self.called_set)


def load_questions(only: list[str] | None = None) -> list[dict]:
    qs = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    return [q for q in qs if not only or q["id"] in only]


def extract_subagent_calls(
    chunk: dict, dispatches: list[dict[str, str]] | None = None
) -> list[str]:
    """从 DeepAgents 的 astream 片段里取出主智能体本步派发的子智能体名。
    DeepAgents 派发子智能体时，主模型会产生名为 task 的工具调用，args 里有 subagent_type。"""
    names = []
    for node_name, state in (chunk or {}).items():
        if node_name != "model" or not state or "messages" not in state:
            continue
        messages = state["messages"]
        if not messages:
            continue
        last = messages[-1]
        for tc in getattr(last, "tool_calls", None) or []:
            if tc.get("name") == "task":
                args = tc.get("args", {})
                name = args.get("subagent_type", "?")
                names.append(name)
                if dispatches is not None:
                    dispatches.append({
                        "subagent": name,
                        "description": args.get("description", ""),
                    })
    return names


def summarize(results: list[RoutingResult]) -> dict:
    n = len(results)
    extra_counter = Counter(x for r in results for x in r.extra)
    by_group: dict[str, list[int]] = {}
    for r in results:
        g = "".join(ch for ch in r.id if ch.isalpha())
        by_group.setdefault(g, [0, 0])
        by_group[g][0] += r.exact
        by_group[g][1] += 1
    return {
        "questions": n,
        "exact": sum(r.exact for r in results),
        "exact_rate": round(sum(r.exact for r in results) / n, 3) if n else 0.0,
        "covered_rate": round(sum(r.covered for r in results) / n, 3) if n else 0.0,
        "over_dispatch_questions": sum(bool(r.extra) for r in results),
        "under_dispatch_questions": sum(bool(r.missing) for r in results),
        "repeat_dispatch_questions": sum(r.repeat_calls > 0 for r in results),
        "repeat_dispatch_calls": sum(r.repeat_calls for r in results),
        "avg_subagent_calls": round(sum(len(r.called) for r in results) / n, 2) if n else 0.0,
        "extra_by_agent": dict(extra_counter),
        "exact_by_group": {k: f"{v[0]}/{v[1]}" for k, v in by_group.items()},
        "errors": sum(bool(r.error) for r in results),
    }


def format_table(results: list[RoutingResult]) -> str:
    lines = ["| 题号 | 标注 | 实际调用 | 精确命中 | 多派 | 漏派 |", "|---|---|---|---|---|---|"]
    for r in results:
        lines.append(
            f"| {r.id} | {'、'.join(r.expected)} | {'、'.join(r.called) or (r.error or '无')} | "
            f"{'是' if r.exact else '否'} | {'、'.join(r.extra) or '-'} | {'、'.join(r.missing) or '-'} |"
        )
    s = summarize(results)
    lines += ["", (
        f"精确命中 {s['exact']}/{s['questions']}（{s['exact_rate']:.0%}），覆盖率 {s['covered_rate']:.0%}，"
        f"多派 {s['over_dispatch_questions']} 题，漏派 {s['under_dispatch_questions']} 题，"
        f"同助手追加调用 {s['repeat_dispatch_calls']} 次（{s['repeat_dispatch_questions']} 题），"
        f"平均每题调用子智能体 {s['avg_subagent_calls']} 次，分组：{s['exact_by_group']}"
    )]
    return "\n".join(lines)


# ------------------------------------------------------------------ 运行
def build_eval_agent(*, tool_overrides: dict[str, list[BaseTool]] | None = None):
    """与 main_agent 相同的模型、提示词和子智能体描述，但工具换成不出网的评测桩。"""
    from deepagents import create_deep_agent
    from langchain_core.tools import tool

    from app.agent.llm import model
    from app.agent.prompts import main_agent_content, sub_agents_content

    @tool
    def internet_search(query: str) -> str:
        """根据问题检索互联网公开信息。"""
        return f"[评测桩] 关于「{query}」的公开网页摘要若干条。"

    @tool
    def list_sql_tables() -> str:
        """查询当前数据库中所有可用表。"""
        return "可用的表有：drugs, inventory, sales_records"

    @tool
    def execute_sql_query(query: str) -> str:
        """执行只读 SQL 查询。"""
        return "[评测桩] col1,col2\n1,2"

    @tool
    def ragflow_search(question: str) -> str:
        """查询 RAGFlow 内部知识库。"""
        return f"[评测桩] 内部文档中与「{question}」相关的片段若干。"

    def sub(key, tools):
        c = sub_agents_content[key]
        if tool_overrides and key in tool_overrides:
            tools = tool_overrides[key]
        return {"name": c["name"], "description": c["description"],
                "system_prompt": c["system_prompt"], "tools": tools}

    return create_deep_agent(
        model=model,
        system_prompt=main_agent_content["system_prompt"],
        tools=[],
        subagents=[sub("db", [list_sql_tables, execute_sql_query]),
                   sub("tavily", [internet_search]),
                   sub("ragflow", [ragflow_search])],
    )


async def run_one(agent, q: dict, recursion_limit: int, timeout: float) -> RoutingResult:
    r = RoutingResult(q["id"], q["question"], q["expected"])
    t0 = time.monotonic()
    try:
        async with asyncio.timeout(timeout):
            async for chunk in agent.astream(
                {"messages": [{"role": "user", "content": q["question"]}]},
                config={"recursion_limit": recursion_limit},
                stream_mode="updates",
            ):
                r.called += extract_subagent_calls(chunk, r.dispatches)
    except Exception as e:  # 单题失败不影响整轮评测
        r.error = type(e).__name__
    r.seconds = round(time.monotonic() - t0, 1)
    return r


async def main_async(args) -> int:
    only = [x.strip() for x in args.only.split(",") if x.strip()] or None
    questions = load_questions(only)
    unknown = set(only or []) - {q["id"] for q in questions}
    if unknown or not questions:
        print("未知评测题号：" + "、".join(sorted(unknown)) if unknown else "没有选中评测题", file=sys.stderr)
        return 2
    agent = build_eval_agent()
    results = []
    for q in questions:
        r = await run_one(agent, q, args.recursion_limit, args.timeout)
        print(f"[{r.id}] expected={r.expected} called={r.called} exact={r.exact}", flush=True)
        results.append(r)
    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"{args.tag}.json"
    summary = summarize(results)
    valid = summary["errors"] == 0
    out.write_text(json.dumps({
        "tag": args.tag, "date": time.strftime("%Y-%m-%d %H:%M"), "valid": valid,
        "settings": {
            "model": os.getenv("LLM_QWEN_MAX"),
            "recursion_limit": args.recursion_limit,
            "timeout_seconds": args.timeout,
        },
        "summary": summary,
        "results": [asdict(r) | {"exact": r.exact, "extra": r.extra, "missing": r.missing} for r in results],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    if not valid:
        print(f"评测未完成：{summary['errors']}/{summary['questions']} 题执行报错。诊断已写入 {out}。", file=sys.stderr)
        return 2
    print("\n" + format_table(results) + f"\n\nsaved to {out}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--tag", required=True)
    p.add_argument("--only", default="")
    p.add_argument("--recursion-limit", type=int, default=40)
    p.add_argument("--timeout", type=float, default=180, help="每道题的总时限（秒）")
    args = p.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0 or args.recursion_limit < 1:
        p.error("--timeout 和 --recursion-limit 必须是有限正数")
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
