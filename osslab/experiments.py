from __future__ import annotations

import ast
import importlib
import inspect
import json
import os
import random
import re
import statistics
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path

from .common import ROOT, config, git, write_json


def load_target():
    repo = ROOT / config()["upstream_dir"]
    if git(repo, "rev-parse", "HEAD").strip() != config()["source_commit"]:
        raise ValueError("实验源代码未处于固定提交")
    sys.path.insert(0, str(repo)) if str(repo) not in sys.path else None
    target = importlib.import_module("more_itertools")
    if repo.resolve() not in Path(target.__file__).resolve().parents:
        raise RuntimeError("加载的是 site-packages，拒绝将不同源码混入实验")
    return target


def reference_windowed(values, width, step=1, fill=None):
    if width <= 0 or step < 1:
        raise ValueError()
    if not values:
        return []
    if len(values) < width:
        return [tuple(values + [fill] * (width - len(values)))]
    starts = range(0, min(len(values), len(values) - width + step), step)
    return [tuple(values[i:i+width] + [fill] * max(0, width-len(values[i:i+width]))) for i in starts]


def functional_tests(target) -> dict:
    cases = []

    def check(name, expected, call, inputs):
        try:
            actual = call()
            error = None
        except Exception as exc:
            actual, error = None, type(exc).__name__
        ok = error == expected[1] if isinstance(expected, tuple) and expected[0] == "raises" else error is None and actual == expected
        cases.append({"name": name, "input": inputs, "expected": expected,
                      "actual": actual, "error": error, "passed": ok})

    for length in range(9):
        values = list(range(length))
        for size in range(1, 5):
            expected = [values[i:i+size] for i in range(0, length, size)]
            check("chunked", expected, lambda v=values, n=size: list(target.chunked(v, n)), {"values": values, "size": size})
            check("chunked_strict", expected if length % size == 0 else ("raises", "ValueError"),
                  lambda v=values, n=size: list(target.chunked(v, n, strict=True)), {"values": values, "size": size, "strict": True})
        for width in [1, 2, 4]:
            for step in [1, 2, 5]:
                check("windowed", reference_windowed(values, width, step),
                      lambda v=values, n=width, s=step: list(target.windowed(v, n, step=s)),
                      {"values": values, "width": width, "step": step})
        for name in ["one", "only"]:
            expected = (None if name == "only" else ("raises", "ValueError")) if not values else (0 if length == 1 else ("raises", "ValueError"))
            check(name, expected, lambda v=values, n=name: getattr(target, n)(v), {"values": values})
    check("chunked_zero", [], lambda: list(target.chunked([1, 2], 0)), {"size": 0})
    check("chunked_negative", ("raises", "ValueError"), lambda: list(target.chunked([1, 2], -1)), {"size": -1})
    check("windowed_zero", ("raises", "ValueError"), lambda: list(target.windowed([1], 0)), {"width": 0})
    check("windowed_invalid_step", ("raises", "ValueError"), lambda: list(target.windowed([1], 1, step=0)), {"step": 0})
    check("divide_zero", ("raises", "ValueError"), lambda: list(target.divide(0, [1])), {"parts": 0})
    def peek_sequence():
        p = target.peekable([1, 2, 3])
        a = p.peek(), p.peek(), next(p)
        p.prepend(8, 9)
        return [list(a), list(p)]
    check("peekable_state", [[1, 1, 1], [8, 9, 2, 3]], peek_sequence, {"operations": "peek, peek, next, prepend, consume"})
    rng = random.Random(config()["random_seed"])
    for index in range(200):
        values = [rng.randint(-100, 100) for _ in range(rng.randint(0, 60))]
        size = rng.randint(1, 12)
        groups = list(target.chunked(iter(values), size))
        check("property_chunked_reconstruction", values, lambda g=groups: [x for group in g for x in group], {"case": index, "size": size, "length": len(values)})
        parts = [list(p) for p in target.divide(size, values)]
        check("property_divide_reconstruction", values, lambda p=parts: [x for group in p for x in group], {"case": index, "parts": size})
        check("property_divide_balance", True, lambda p=parts: len(p) == size and max(map(len, p)) - min(map(len, p)) <= 1, {"case": index})
    result = {"total": len(cases), "passed": sum(c["passed"] for c in cases),
              "failed": [c for c in cases if not c["passed"]], "cases": cases,
              "seed": config()["random_seed"],
              "scope": "固定源码上的选定函数；有限边界矩阵与 200 组可复现随机性质检查，不是全输入证明。"}
    write_json(ROOT / "reports" / "functional_tests.json", result)
    if result["failed"]:
        raise AssertionError(f"目标行为实验失败: {result['failed'][:3]}")
    return result


def historical_class(repo: Path, revision: str, name: str, namespace: dict):
    source = git(repo, "show", revision + ":more_itertools/more.py")
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == name)
    scope = dict(namespace)
    exec(compile(ast.Module(body=[node], type_ignores=[]), f"historical:{revision}:{name}", "exec"), scope)
    return scope[name]


class qwerty:
    """记录底层输入消费次数的计数迭代器。"""
    def __init__(self, limit=10000):
        self.count = 0
        self.limit = limit

    def __iter__(self):
        return self

    def __next__(self):
        if self.count >= self.limit:
            raise StopIteration
        value = self.count
        self.count += 1
        return value


CountingIterator = qwerty


def historical_experiments(target) -> list[dict]:
    repo = ROOT / config()["upstream_dir"]
    namespace = vars(importlib.import_module("more_itertools.more"))
    definitions = [
        (1322, "peekable", "69dbc3392928afe1cc892a387bf0e721522f21c2", "负步长切片不必要地消耗全部输入"),
        (1269, "seekable", "b5e3886a37209bb880f17d82fbf4ba00ece0e41e", "零长度缓存时 peek 丢失元素")]
    results = []
    for number, name, merge, title in definitions:
        revisions = {"before": git(repo, "rev-parse", merge + "^1").strip(), "after": merge}
        record = {"pr": number, "url": f"https://github.com/more-itertools/more-itertools/pull/{number}",
                  "title": title, "revisions": revisions,
                  "method": "提取修复前后同名类 AST，在相同 Python 运行时及固定版模块依赖命名空间执行；不等同完整旧环境安装。"}
        for label, revision in revisions.items():
            cls = historical_class(repo, revision, name, namespace)
            if name == "peekable":
                counter = qwerty()
                p = cls(counter)
                record[label] = {"slice": p[3::-1], "consumed": counter.count, "cache_length": len(p._cache)}
            else:
                p = cls([1, 2, 3], maxlen=0)
                first = p.peek()
                record[label] = {"peek": first, "remaining": list(p)}
        record["reproduced"] = (record["before"]["consumed"] == 10000 and record["after"]["consumed"] == 4) if name == "peekable" else (record["before"]["remaining"] == [2, 3] and record["after"]["remaining"] == [1, 2, 3])
        if not record["reproduced"]:
            raise AssertionError(f"历史案例未复现: {number}")
        patch = git(repo, "diff", revisions["before"], merge, "--", "more_itertools/more.py", "tests/test_more.py")
        (ROOT / "evidence" / f"pr_{number}.patch").write_text(patch, encoding="utf-8")
        results.append(record)
    write_json(ROOT / "reports" / "historical_cases.json", results)
    return results


def dynamic_trace(target) -> dict:
    events, calls = [], []
    source_dir = (ROOT / config()["upstream_dir"] / "more_itertools").resolve()
    limit = config()["trace_limit"]
    total = 0
    def trace(frame, event, arg):
        nonlocal total
        path = Path(frame.f_code.co_filename)
        if source_dir in path.resolve().parents and event in ("call", "line", "return", "exception"):
            total += 1
            if len(events) < limit:
                events.append({"event": event, "function": frame.f_code.co_name, "line": frame.f_lineno,
                               "file": path.name})
            if event == "call":
                parent = frame.f_back
                calls.append({"caller": parent.f_code.co_name if parent else "<root>", "callee": frame.f_code.co_name})
        return trace
    previous = sys.gettrace()
    try:
        sys.settrace(trace)
        chunks = list(target.chunked([1, 2, 3, 4, 5], 2))
        windows = list(target.windowed([1, 2, 3, 4], 3))
        p = target.peekable([10, 20, 30])
        before = list(p._cache)
        peek = p.peek()
        after_peek = list(p._cache)
        first = next(p)
        after_next = list(p._cache)
    finally:
        sys.settrace(previous)
    result = {"events": events, "calls": calls, "total_events": total, "truncated": total > limit,
              "outputs": {"chunks": chunks, "windows": windows},
              "peekable_states": {"before": before, "after_peek": after_peek,
                                  "after_next": after_next, "peek": peek, "next": first}}
    # lolviz 生成真实对象图 DOT，不需要修改系统 PATH 或全局安装 Graphviz。
    from lolviz import objviz
    graph = objviz(p)
    (ROOT / "reports" / "peekable_object.dot").write_text(graph.source, encoding="utf-8")
    write_json(ROOT / "reports" / "dynamic_trace.json", result)
    return result


def benchmark(target) -> list[dict]:
    rows = []
    for length in (1000, 10000, 100000):
        for mode in ("streaming", "materialized"):
            def operation():
                groups = target.chunked(range(length), 128)
                if mode == "materialized":
                    groups = list(groups)
                return sum(sum(group) for group in groups)
            times = []
            for _ in range(5):
                start = time.perf_counter()
                answer = operation()
                times.append(time.perf_counter() - start)
            tracemalloc.start()
            try:
                operation()
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            if answer != length * (length - 1) // 2:
                raise AssertionError("性能实验结果不等价")
            rows.append({"length": length, "mode": mode, "median_seconds": statistics.median(times),
                         "peak_python_bytes": peak, "repeats": 5, "answer": answer})
    write_json(ROOT / "reports" / "benchmark.json", rows)
    return rows


def symbolic_experiments() -> list[dict]:
    results = []
    # 正确公式、故意错误的公式、实际库适配层分别执行，报告不混淆归属。
    for name in ("chunk_count", "wrong_chunk_count", "checked_chunked"):
        args = [sys.executable, "-m", "crosshair", "check", f"osslab.contracts.{name}",
                "--analysis_kind=icontract", "--per_condition_timeout=5", "--report_all"]
        try:
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT / config()["upstream_dir"]) + os.pathsep + str(ROOT)
            env["PYTHONUTF8"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            response = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True,
                                      encoding="utf-8", errors="replace", timeout=55)
            output = response.stdout + response.stderr
            results.append({"target": name, "command": args[2:], "returncode": response.returncode,
                            "output": output, "status": symbolic_status(response.returncode, output)})
        except subprocess.TimeoutExpired as error:
            results.append({"target": name, "status": "timeout", "output": "达到 55 秒进程上限，不能声称验证成功"})
    write_json(ROOT / "reports" / "symbolic_results.json", results)
    return results


def symbolic_status(returncode: int, output: str) -> str:
    if "Traceback (most recent call last)" in output or returncode not in (0, 1):
        return "tool_error"
    if returncode == 1:
        return "counterexample" if re.search(r": error:.*when calling", output) else "tool_error"
    if "Not confirmed" in output or "Cannot confirm" in output:
        return "inconclusive"
    if "Confirmed over all paths" in output:
        return "confirmed_in_model"
    return "completed"


def run_experiments() -> dict:
    target = load_target()
    result = {"target_version": target.__version__, "source_commit": config()["source_commit"],
              "functional": functional_tests(target), "historical": historical_experiments(target),
              "trace": dynamic_trace(target), "benchmark": benchmark(target),
              "symbolic": symbolic_experiments()}
    if any(r["status"] in ("tool_error", "timeout") for r in result["symbolic"]):
        raise RuntimeError("契约分析工具未正常完成，保留日志，不能将工具崩溃当成反例")
    wrong = next(r for r in result["symbolic"] if r["target"] == "wrong_chunk_count")
    if wrong["status"] != "counterexample":
        raise AssertionError("教学注入错误未产生预期反例，请检查符号实验")
    write_json(ROOT / "reports" / "experiments_summary.json", {
        "source_commit": result["source_commit"], "target_version": result["target_version"],
        "functional_total": result["functional"]["total"], "functional_passed": result["functional"]["passed"],
        "historical_reproduced": sum(r["reproduced"] for r in result["historical"]),
        "trace_events": result["trace"]["total_events"], "symbolic": result["symbolic"]})
    return result
