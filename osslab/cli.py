from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from .common import ROOT, config, read_json, run, write_json


def ensure_source():
    cfg = config()
    repo = ROOT / cfg["upstream_dir"]
    if (repo / ".git").exists():
        return
    bundle = ROOT / "upstream" / "more-itertools.bundle"
    if bundle.exists():
        repo.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", str(bundle), str(repo)])
        run(["git", "-C", str(repo), "checkout", "--detach", cfg["source_commit"]])


def validate() -> dict:
    """运行两套测试，并从coverage结果中读取行覆盖率和分支覆盖率。"""
    reports = ROOT / "reports"
    commands = [
        ("project_tests", [sys.executable, "-m", "coverage", "run", "--append", "--branch", "--source=osslab",
                           "--data-file=" + str(reports / ".coverage-project"), "-m", "unittest", "discover", "-s", "tests", "-v"]),
        ("target_tests", [sys.executable, "-m", "coverage", "run", "--branch",
                          "--source=" + str(ROOT / config()["upstream_dir"] / "more_itertools"),
                          "--data-file=" + str(reports / ".coverage-target"), "run.py", "target-tests"])]
    results = {}
    for name, args in commands:
        response = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        output = response.stdout + response.stderr
        (reports / (name + ".log")).write_text(output, encoding="utf-8")
        results[name + "_exit_code"] = response.returncode
        if name == "project_tests":
            match = re.search(r"Ran (\d+) tests", output)
            results["project_test_count"] = int(match.group(1)) if match else None
        if response.returncode:
            print(output)
            raise RuntimeError(f"{name} 验证失败，请查看 reports/{name}.log")
    for suffix, dirname in [("project", "coverage"), ("target", "target_coverage")]:
        base = [sys.executable, "-m", "coverage"]
        data_arg = "--data-file=" + str(reports / (".coverage-" + suffix))
        run(base + ["html", data_arg, "-d", str(reports / dirname)], ROOT)
        run(base + ["json", data_arg, "-o", str(reports / dirname / "coverage.json")], ROOT)
        totals = read_json(reports / dirname / "coverage.json")["totals"]
        results[suffix + "_line_coverage_percent"] = round(totals["covered_lines"] / max(totals["num_statements"], 1) * 100, 2)
        results[suffix + "_branch_coverage_percent"] = round(totals["covered_branches"] / max(totals["num_branches"], 1) * 100, 2)
    write_json(reports / "validation.json", results)
    return results


def rerender():
    from .report import build
    stats = read_json(ROOT / "reports" / "statistics.json")
    static = read_json(ROOT / "reports" / "static_analysis.json")
    experiments = {"functional": read_json(ROOT / "reports" / "functional_tests.json"),
                   "historical": read_json(ROOT / "reports" / "historical_cases.json"),
                   "trace": read_json(ROOT / "reports" / "dynamic_trace.json"),
                   "benchmark": read_json(ROOT / "reports" / "benchmark.json"),
                   "symbolic": read_json(ROOT / "reports" / "symbolic_results.json")}
    validation = read_json(ROOT / "reports" / "validation.json") if (ROOT / "reports" / "validation.json").exists() else None
    return build(stats, static, experiments, read_json(ROOT / "reports" / "relational_demo.json"), validation)


def pipeline(offline=False, refresh=False):
    import coverage
    ensure_source()
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    cov = coverage.Coverage(data_file=str(reports / ".coverage-project"), branch=True, source=["osslab"])
    cov.start()
    try:
        from .collect import collect
        from .store import store, relational_demo
        from .analyze import statistics, static_analysis
        from .experiments import run_experiments
        from .plots import generate
        from .report import build
        print("[1/7] 读取固定 Git 历史与社区缓存" if offline else "[1/7] 采集真实 Git 与 GitHub 数据", flush=True)
        dataset = collect(refresh, offline)
        print("[2/7] 写入 SQLite、CSV，验证 coddpiece 查询", flush=True)
        db = store(dataset)
        relational = relational_demo(db)
        print("[3/7] 统计演化与 AST 源码结构", flush=True)
        stats = statistics(dataset)
        static = static_analysis(ROOT / config()["upstream_dir"])
        print("[4/7] 运行行为矩阵、历史复现、追踪、性能与契约实验", flush=True)
        experiments = run_experiments()
        print("[5/7] 生成分析图表与完整报告", flush=True)
        generate(stats, static, experiments)
        build(stats, static, experiments, relational)
    finally:
        cov.stop()
        cov.save()
    print("[6/7] 执行独立单元测试与两套覆盖率检查", flush=True)
    validation = validate()
    print("[7/7] 写入验证结果、溯源摘要与最终报告", flush=True)
    path = rerender()
    print(json.dumps(validation, ensure_ascii=False, indent=2), flush=True)
    print("报告: " + str(path), flush=True)


def main():
    parser = argparse.ArgumentParser(description="more-itertools 开源项目综合分析")
    parser.add_argument("command", choices=["run", "collect", "test", "target-tests", "report"])
    parser.add_argument("--offline", action="store_true", help="只使用已保存的原始缓存")
    parser.add_argument("--refresh", action="store_true", help="重新请求 GitHub，原始缓存同路径更新")
    args = parser.parse_args()
    if args.offline and args.refresh:
        parser.error("--offline 与 --refresh 不能同时使用")
    if args.command == "run":
        pipeline(args.offline, args.refresh)
    elif args.command == "collect":
        from .collect import collect
        ensure_source()
        collect(args.refresh, args.offline)
    elif args.command == "test":
        print(json.dumps(validate(), ensure_ascii=False, indent=2))
    elif args.command == "target-tests":
        from .experiments import load_target, functional_tests
        result = functional_tests(load_target())
        print(f"{result['passed']}/{result['total']} target behavior checks passed")
    else:
        print(rerender())
