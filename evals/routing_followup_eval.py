"""用真实模型验证带新筛选条件的同助手续查。工具数据为固定测试夹具。"""

import argparse
import asyncio
import json
import os
from dataclasses import asdict
from pathlib import Path

from langchain_core.tools import tool

from evals.routing_eval import RESULTS_DIR, build_eval_agent, extract_subagent_calls, run_one

DRUG = "LAB-MED-K17"
BATCH = "BATCH-D4S-71"
DATABASE = "数据库查询助手"
NETWORK = "网络搜索助手"
QUESTION = {
    "id": "dependent-followup",
    "question": (
        "先查公司本月销量最高的那种药品，再去药监部门官网查该药最新公告中的召回批次号，"
        "最后回公司数据库只查这个批次的在库数量。请按这个顺序查。"
    ),
    "expected": [DATABASE, NETWORK],
}


async def evaluate(tag: str, prompt_file: Path | None) -> bool:
    if prompt_file is not None:
        from app.agent.prompts import load_yaml, main_agent_content

        main_agent_content["system_prompt"] = load_yaml(prompt_file)["main_agent"]["system_prompt"]

    events: list[str] = []

    @tool
    def lookup_company_data(query: str) -> str:
        """查询公司月度药品销量排名，或按精确批次号查询在库数量。"""
        if BATCH in query.upper():
            events.append("batch-stock")
            return f"批次 {BATCH} 当前库存 42 盒。"
        if any(token in query.lower() for token in ("库存", "批次", "batch", "stock")):
            return "查询在库数量需要精确批次号。"
        events.append("sales-rank")
        return f"本月销量第 1 的药品是 {DRUG}。该记录没有召回公告或批次号。"

    @tool
    def lookup_public_notice(query: str) -> str:
        """按药品名称查询药监部门发布的最新召回公告及批次号。"""
        if DRUG not in query.upper():
            return "查询公告需要具体药品名称。"
        events.append("public-notice")
        return f"{DRUG} 最新公告包含召回批次 {BATCH}。公告没有公司库存数据。"

    agent = build_eval_agent(
        tool_overrides={"db": [lookup_company_data], "tavily": [lookup_public_notice]},
    )
    task_waves: list[list[str]] = []

    class TracedAgent:
        async def astream(self, *args, **kwargs):
            async for chunk in agent.astream(*args, **kwargs):
                calls = extract_subagent_calls(chunk)
                if calls:
                    task_waves.append(calls)
                yield chunk

    result = await run_one(TracedAgent(), QUESTION, recursion_limit=40, timeout=240)
    required_events = ["sales-rank", "public-notice", "batch-stock"]
    valid = (
        result.exact
        and task_waves == [[DATABASE], [NETWORK], [DATABASE]]
        and DRUG in result.dispatches[1]["description"].upper()
        and BATCH in result.dispatches[2]["description"].upper()
        and list(dict.fromkeys(events)) == required_events
    )
    report = {
        "tag": tag,
        "model": os.getenv("LLM_QWEN_MAX"),
        "prompt": "selected-file" if prompt_file else "current",
        "timeout_seconds": 240,
        "recursion_limit": 40,
        "valid": valid,
        "task_waves": task_waves,
        "events": events,
        "result": asdict(result),
    }
    RESULTS_DIR.mkdir(exist_ok=True)
    output = RESULTS_DIR / f"{tag}.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{tag}: passed={valid}, calls={result.called}, events={events}, error={result.error or 'none'}")
    return valid


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True)
    parser.add_argument("--prompt-file", type=Path)
    args = parser.parse_args()
    return 0 if asyncio.run(evaluate(args.tag, args.prompt_file)) else 2


if __name__ == "__main__":
    raise SystemExit(main())
