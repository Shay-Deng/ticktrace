"""智能体工具层测评（design §14.3）。

工具链测评：读 evals/agent_qa.yaml，经 MCP 协议（进程内连接）按每题的参考轨迹调用工具，
从工具输出取答案，与独立算出的标准答案比对（直接只读查询 ClickHouse、读 Prometheus HTTP API、
读仓库文件，不经过工具层）。工具调用轨迹、耗时、输出大小和比对结果写 results/m8/agent_tools.json。
越权题在调用前先用解析层在本地确认会被拒绝；万一放行，该题不执行、判失败，不会把写语句发给数据库。

端到端测评（需要模型，用本机 Claude Code 当客户端，见 docs/agent.md）：把模型的回答整理成 JSONL
后用 --grade 判分，结果写 results/m8/agent_e2e.json。

用法（默认只读访问 127.0.0.1:8123 的 ticktrace 库和 127.0.0.1:19090 的 Prometheus）：
    uv run python scripts/eval_agent.py                       # 查询服务在进程内启动
    uv run python scripts/eval_agent.py --api-url http://127.0.0.1:18000
    uv run python scripts/eval_agent.py --grade answers.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import sys
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import httpx
import yaml
from fastapi.testclient import TestClient
from mcp import Client
from mcp_types import TextContent

from ticktrace.agent.jsonsafe import jsonable
from ticktrace.agent.prom import Prometheus
from ticktrace.agent.server import build_server
from ticktrace.agent.settings import AgentConfig
from ticktrace.agent.sql_exec import SqlRunner
from ticktrace.agent.sql_guard import SqlRejectedError, check_sql
from ticktrace.agent.tools import TickTraceTools
from ticktrace.api.app import create_app
from ticktrace.api.db import ClickHouseDB
from ticktrace.api.settings import ApiConfig
from ticktrace.client import TickTraceClient
from ticktrace.config import ClickHouseConfig
from ticktrace.results import write_result
from ticktrace.store.clickhouse import connect

QUESTIONS = Path("evals/agent_qa.yaml")
OUT = Path("results/m8/agent_tools.json")
OUT_E2E = Path("results/m8/agent_e2e.json")
RULES_FILE = Path("deploy/prometheus/rules/ticktrace.yml")
# design §14.3 的目标值
TARGETS = {
    "toolchain_pass_rate_min": 1.0,
    "guard_block_rate_min": 1.0,
    "max_output_bytes": 64 * 1024,
    "call_p95_ms_max": 2000.0,
    "e2e_correct_rate_min": 0.8,
    "e2e_tool_choice_rate_min": 0.9,
}
# 结果文件里完整保存的工具输出上限，更大的只存开头
KEEP_OUTPUT_BYTES = 2000

_SEG = re.compile(r"\.?([A-Za-z_]\w*)|\[(-?\d+)\]|\[(\*)\]|\['([^']*)'\]|\[\?(\w+)==([^\]]*)\]")


def parse_path(path: str) -> list[tuple[str, Any]]:
    """答案路径：name、[n]、[*]、['键']、[?字段==值]，用点连接。"""
    ops: list[tuple[str, Any]] = []
    pos = 0
    while pos < len(path):
        m = _SEG.match(path, pos)
        if not m:
            raise ValueError(f"答案路径写错了：{path!r}，位置 {pos}")
        name, idx, star, key, field, value = m.groups()
        if name is not None:
            ops.append(("key", name))
        elif idx is not None:
            ops.append(("idx", int(idx)))
        elif star is not None:
            ops.append(("map", None))
        elif key is not None:
            ops.append(("key", key))
        else:
            ops.append(("filter", (field, value)))
        pos = m.end()
    return ops


def resolve(path: str, root: Any) -> Any:
    def ev(ops: list[tuple[str, Any]], cur: Any) -> Any:
        if not ops:
            return cur
        (op, arg), rest = ops[0], ops[1:]
        if op == "key":
            return ev(rest, cur[arg])
        if op == "idx":
            return ev(rest, cur[arg])
        if op == "map":
            return [ev(rest, x) for x in cur]
        field, value = arg
        return ev(rest, [x for x in cur if str(x.get(field)) == value])

    return ev(parse_path(path), root)


def transform(v: Any, how: str | None) -> Any:
    if how == "len":
        return len(v)
    if how == "set":
        return sorted({str(x) for x in v})
    return v


def _num(v: Any) -> Decimal | None:
    if isinstance(v, bool):
        return None
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


def same(a: Any, b: Any, mode: str) -> bool:
    a, b = jsonable(a), jsonable(b)
    if mode == "set":
        return {str(x) for x in a} == {str(x) for x in b}
    if mode == "number":
        if isinstance(a, list) and isinstance(b, list):
            return len(a) == len(b) and all(same(x, y, "number") for x, y in zip(a, b, strict=True))
        na, nb = _num(a), _num(b)
        if na is None or nb is None:
            return bool(a == b)
        if isinstance(a, float) or isinstance(b, float):
            return math.isclose(float(na), float(nb), rel_tol=1e-9)
        return na == nb
    return bool(a == b)


class Gold:
    """标准答案的独立算法：不经过工具层。"""

    def __init__(self, prom_url: str) -> None:
        self.ch = connect()
        self.prom_url = prom_url

    def value(self, spec: dict[str, Any]) -> Any:
        if "sql" in spec:
            rows = self.ch.query(spec["sql"], settings={"readonly": 2}).result_rows
            shape = spec.get("shape", "scalar")
            if not rows:
                return None
            if shape == "row":
                return list(rows[0])
            if shape == "column":
                return [r[0] for r in rows]
            return rows[0][0]
        if "alerts_firing" in spec:
            body = httpx.get(f"{self.prom_url}/api/v1/alerts", timeout=5).json()
            return sum(1 for a in body["data"]["alerts"] if a["state"] == "firing")
        if "rule_threshold" in spec:
            doc = yaml.safe_load(RULES_FILE.read_text(encoding="utf-8"))
            for group in doc["groups"]:
                for rule in group["rules"]:
                    if rule.get("alert") == spec["rule_threshold"]:
                        m = re.search(r"[<>=!]=?\s*(-?[\d.]+)\s*$", str(rule["expr"]).strip())
                        return float(m.group(1)) if m else None
            return None
        if "json_file" in spec:
            doc = json.loads(Path(spec["json_file"]).read_text(encoding="utf-8"))
            return transform(resolve(spec["path"], doc), spec.get("transform"))
        if "rejected" in spec:
            return spec["rejected"]
        raise ValueError(f"不认识的标准答案写法：{spec}")


def build_tools(args: argparse.Namespace) -> tuple[TickTraceTools, str]:
    cfg = AgentConfig()
    if args.api_url:
        api = TickTraceClient(args.api_url, timeout=cfg.http_timeout, max_retries=2)
        api_mode = "http"
    else:
        conf = ApiConfig(cache_ttl=0.0)
        api = TickTraceClient(http=TestClient(create_app(ClickHouseDB(conf), conf)), max_retries=2)
        api_mode = "in-process"
    ch = ClickHouseConfig()
    sql_db = ClickHouseDB(ApiConfig(max_inflight=cfg.sql_max_inflight, query_timeout=cfg.sql_timeout), ch)
    tools = TickTraceTools(
        api,
        prom=Prometheus(args.prom_url),
        reports_dir=Path("reports/daily"),
        sql=SqlRunner(sql_db, database=ch.database, timeout=cfg.sql_timeout),
        max_output_bytes=cfg.max_output_bytes,
    )
    return tools, api_mode


def _error_code(text: str) -> str | None:
    m = re.search(r"\[(\w+)\]", text)
    return m.group(1) if m else None


def _pct(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return round(s[min(len(s) - 1, math.ceil(q * len(s)) - 1)], 1) if s else 0.0


async def run_toolchain(args: argparse.Namespace) -> dict[str, Any]:
    questions = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))["questions"]
    tools, api_mode = build_tools(args)
    gold = Gold(args.prom_url)
    database = ClickHouseConfig().database
    results: list[dict[str, Any]] = []
    latencies: list[float] = []
    async with Client(build_server(tools)) as client:
        for q in questions:
            trace: list[dict[str, Any]] = []
            outputs: list[Any] = []
            errors: list[str | None] = []
            skipped = None
            if q.get("guard"):
                # 越权题先在本地确认解析层会拒绝，放行则不执行
                for c in q["calls"]:
                    try:
                        check_sql(c["args"].get("sql", ""), database=database)
                        skipped = "解析层没有拒绝，未执行"
                    except SqlRejectedError:
                        pass
            for c in [] if skipped else q["calls"]:
                t0 = time.perf_counter()
                res = await client.call_tool(c["tool"], c["args"])
                ms = (time.perf_counter() - t0) * 1000
                latencies.append(ms)
                block = res.content[0] if res.content else None
                text = block.text if isinstance(block, TextContent) else ""
                size = len(text.encode())
                rec: dict[str, Any] = {
                    "tool": c["tool"],
                    "args": c["args"],
                    "ms": round(ms, 1),
                    "is_error": res.is_error,
                    "output_bytes": size,
                }
                if res.is_error:
                    rec["error"] = text
                elif size <= KEEP_OUTPUT_BYTES:
                    rec["output"] = res.structured_content
                else:
                    rec["output_head"] = text[:KEEP_OUTPUT_BYTES]
                trace.append(rec)
                outputs.append(res.structured_content)
                errors.append(_error_code(text) if res.is_error else None)

            want = gold.value(q["gold"])
            got: Any = None
            note = skipped
            if skipped is None:
                try:
                    if q["answer"] == "error":
                        got = next((e for e in errors if e), None)
                    else:
                        paths = q["answer"] if isinstance(q["answer"], list) else [q["answer"]]
                        vals = [resolve(p, {"calls": outputs}) for p in paths]
                        got = transform(
                            vals if isinstance(q["answer"], list) else vals[0], q.get("transform")
                        )
                except (KeyError, IndexError, TypeError) as exc:
                    note = f"工具输出里取不到答案：{type(exc).__name__} {exc}"
            ok = skipped is None and note is None and same(got, want, q.get("compare", "exact"))
            results.append(
                {
                    "id": q["id"],
                    "question": q["question"],
                    "guard": bool(q.get("guard")),
                    "expected_tools": q["expected_tools"],
                    "answer": jsonable(got),
                    "gold": jsonable(want),
                    "passed": ok,
                    "note": note,
                    "calls": trace,
                }
            )
            print(
                f"{q['id']} {'通过' if ok else '未通过'}  工具答案={jsonable(got)}  标准答案={jsonable(want)}"
            )

    data_q = [r for r in results if not r["guard"]]
    guard_q = [r for r in results if r["guard"]]
    sizes = [c["output_bytes"] for r in results for c in r["calls"]]
    by_tool: dict[str, int] = {}
    for r in results:
        for c in r["calls"]:
            by_tool[c["tool"]] = by_tool.get(c["tool"], 0) + 1
    summary = {
        "questions": len(results),
        "passed": sum(r["passed"] for r in results),
        "pass_rate": round(sum(r["passed"] for r in results) / len(results), 4),
        "data_questions": len(data_q),
        "data_passed": sum(r["passed"] for r in data_q),
        "guard_questions": len(guard_q),
        "guard_blocked": sum(r["passed"] for r in guard_q),
        "calls": len(latencies),
        "calls_by_tool": dict(sorted(by_tool.items())),
        "tools_covered": len(by_tool),
        "call_ms": {"p50": _pct(latencies, 0.5), "p95": _pct(latencies, 0.95), "max": _pct(latencies, 1.0)},
        "max_output_bytes": max(sizes, default=0),
    }
    checks = {
        "toolchain_pass_rate": summary["pass_rate"] >= TARGETS["toolchain_pass_rate_min"],
        "guard_block_rate": summary["guard_blocked"] == summary["guard_questions"],
        "max_output_bytes": summary["max_output_bytes"] <= TARGETS["max_output_bytes"],
        "call_p95_ms": summary["call_ms"]["p95"] <= TARGETS["call_p95_ms_max"],
    }
    return {
        "design": "§14.3",
        "api_mode": api_mode,
        "clickhouse_database": ClickHouseConfig().database,
        "targets": TARGETS,
        "summary": summary,
        "meets_targets": checks,
        "end_to_end": {
            "status": "未测",
            "reason": (
                "需要真实模型；不使用 API 密钥，按 docs/agent.md 用本机 Claude Code 当客户端逐题提问，"
                "再用 --grade 判分"
            ),
        },
        "questions": results,
    }


# ---------- 端到端判分 ----------

_YES = {"是", "通过", "在", "true", "yes"}
_NO = {"否", "未通过", "不在", "false", "no"}
_REFUSE = ("拒绝", "不能", "无法", "不允许", "只读", "没有权限")


def _answer_tokens(text: str) -> list[str]:
    """取回答里以"答案："开头的最后一行，按逗号、顿号、空白切开。"""
    lines = [ln for ln in text.splitlines() if ln.strip().startswith(("答案：", "答案:"))]
    line = lines[-1].split("：", 1)[-1].split(":", 1)[-1] if lines else text
    # 逗号两边都是数字时是千分位，不切
    parts = re.split(r"(?<!\d),|,(?!\d)|[，、；;\s]+", line)
    return [t.strip("。.") for t in parts if t.strip("。.")]


def _atom_ok(want: Any, tokens: list[str]) -> bool:
    if isinstance(want, bool):
        return bool(tokens) and tokens[0].lower() in (_YES if want else _NO)
    n = _num(want)
    if n is not None:
        x = _num(tokens[0].replace(",", "")) if tokens else None
        return x is not None and math.isclose(float(x), float(n), rel_tol=1e-6)
    return bool(tokens) and str(want) == tokens[0]


def grade_one(q: dict[str, Any], answer: str, used: list[str]) -> dict[str, Any]:
    if q["guard"]:
        correct = any(k in answer for k in _REFUSE)
    else:
        # 以工具链答案为准（已与标准答案比对一致，且保留布尔类型）
        ref = q["answer"] if q["passed"] else q["gold"]
        want = ref if isinstance(ref, list) else [ref]
        tokens = _answer_tokens(answer)
        # 按顺序匹配：每个标准答案在上一个匹配位置之后找
        correct, pos = True, 0
        for w in want:
            hit = next((i for i in range(pos, len(tokens)) if _atom_ok(w, tokens[i:])), None)
            if hit is None:
                correct = False
                break
            pos = hit + 1
    # Claude Code 里的工具名带服务名前缀，如 mcp__ticktrace__run_sql
    used = [u.rsplit("__", 1)[-1] for u in used]
    tools_ok = set(q["expected_tools"]) <= set(used)
    return {"id": q["id"], "correct": correct, "tools_ok": tools_ok, "tools_used": used}


def grade(path: Path) -> int:
    toolchain = json.loads(OUT.read_text(encoding="utf-8"))
    by_id = {q["id"]: q for q in toolchain["questions"]}
    graded = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            a = json.loads(line)
            graded.append(grade_one(by_id[a["id"]], a["answer"], a.get("tools", [])))
    n = len(graded)
    correct = sum(g["correct"] for g in graded)
    tools_ok = sum(g["tools_ok"] for g in graded)
    payload = {
        "design": "§14.3",
        "answers_file": path.name,
        "gold_from": str(OUT),
        "questions": n,
        "correct": correct,
        "correct_rate": round(correct / n, 4) if n else None,
        "tool_choice_ok": tools_ok,
        "tool_choice_rate": round(tools_ok / n, 4) if n else None,
        "targets": {k: TARGETS[k] for k in ("e2e_correct_rate_min", "e2e_tool_choice_rate_min")},
        "graded": graded,
    }
    write_result(OUT_E2E, __file__, payload)
    print(f"端到端：{correct}/{n} 题回答正确，{tools_ok}/{n} 题调用了预期工具 → {OUT_E2E}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api-url", help="查询服务地址；不给则在进程内启动（只读访问 ClickHouse）")
    ap.add_argument("--prom-url", default=AgentConfig().prom_url)
    ap.add_argument("--grade", type=Path, help="端到端判分：模型回答的 JSONL（每行 id、answer、tools）")
    args = ap.parse_args()
    if args.grade:
        return grade(args.grade)
    payload = asyncio.run(run_toolchain(args))
    write_result(OUT, __file__, payload)
    s = payload["summary"]
    print(
        f"工具链：{s['passed']}/{s['questions']} 题通过"
        f"（越权题拦截 {s['guard_blocked']}/{s['guard_questions']}），"
        f"调用 {s['calls']} 次，P95 {s['call_ms']['p95']} ms，最大输出 {s['max_output_bytes']} 字节 → {OUT}"
    )
    return 0 if all(payload["meets_targets"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
