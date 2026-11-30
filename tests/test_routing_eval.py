"""路由评测的判分逻辑与题目文件本身的检查（不调用模型）。"""
import asyncio
from types import SimpleNamespace

from evals.routing_eval import SUBAGENT_NAMES, RoutingResult, extract_subagent_calls, load_questions, run_one, summarize


def test_question_file_is_valid():
    qs = load_questions()
    assert len(qs) == 26
    assert len({q["id"] for q in qs}) == len(qs)
    for q in qs:
        assert q["expected"] and set(q["expected"]) <= set(SUBAGENT_NAMES)
    # 每个助手单独负责的题、以及混合题都要有
    singles = [q for q in qs if len(q["expected"]) == 1]
    assert {q["expected"][0] for q in singles} == set(SUBAGENT_NAMES)
    assert any(len(q["expected"]) == 3 for q in qs)
    # 混淆题采用相近对象，覆盖单一来源选择和显式跨来源核验。
    edge = {q["id"]: set(q["expected"]) for q in qs if q["id"].startswith("edge")}
    db, web, kb = "数据库查询助手", "网络搜索助手", "RAGFlow助手"
    assert edge == {
        "edge1": {db},
        "edge2": {web},
        "edge3": {kb},
        "edge4": {db, web},
        "edge5": {kb, db},
        "edge6": {web, db},
    }


def test_scoring_exact_over_and_under_dispatch():
    ok = RoutingResult("db1", "q", ["数据库查询助手"], called=["数据库查询助手", "数据库查询助手"])
    over = RoutingResult("db2", "q", ["数据库查询助手"], called=["数据库查询助手", "网络搜索助手"])
    under = RoutingResult("mix1", "q", ["网络搜索助手", "数据库查询助手"], called=["网络搜索助手"])
    err = RoutingResult("kb1", "q", ["RAGFlow助手"], error="TimeoutError")
    assert ok.exact and ok.covered
    assert not over.exact and over.covered and over.extra == ["网络搜索助手"]
    assert not under.exact and not under.covered and under.missing == ["数据库查询助手"]
    assert not err.exact
    s = summarize([ok, over, under, err])
    assert s["exact"] == 1 and s["over_dispatch_questions"] == 1 and s["under_dispatch_questions"] == 2
    assert s["extra_by_agent"] == {"网络搜索助手": 1}
    assert s["repeat_dispatch_questions"] == 1 and s["repeat_dispatch_calls"] == 1


def test_extract_subagent_calls_from_stream_chunk():
    msg = SimpleNamespace(tool_calls=[
        {"name": "task", "args": {"subagent_type": "数据库查询助手", "description": "查库存"}},
        {"name": "write_todos", "args": {}},
    ])
    dispatches = []
    assert extract_subagent_calls({"model": {"messages": [msg]}}, dispatches) == ["数据库查询助手"]
    assert dispatches == [{"subagent": "数据库查询助手", "description": "查库存"}]
    assert extract_subagent_calls({"tools": {"messages": [msg]}}) == []
    assert extract_subagent_calls({"model": None}) == []


def test_run_one_times_out_waiting_for_model():
    class SlowAgent:
        async def astream(self, *_args, **kwargs):
            assert kwargs["stream_mode"] == "updates"
            await asyncio.sleep(1)
            yield {}

    result = asyncio.run(run_one(SlowAgent(), load_questions()[0], recursion_limit=40, timeout=0.01))
    assert result.error == "TimeoutError"
    assert not result.exact
