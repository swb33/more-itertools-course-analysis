from __future__ import annotations

import ast
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .common import ROOT, config, write_json


def classify_subject(subject: str) -> str:
    """仅是关键词启发式，不能据此声称真实缺陷数量或代码质量。"""
    value = subject.lower()
    if re.search(r"\b(fix|fixes|fixed|bug|bugfix)\b", value):
        return "fix_keyword"
    if re.search(r"\b(test|tests|testing|coverage)\b", value):
        return "test_keyword"
    if re.search(r"\b(doc|docs|documentation|readme|typo)\b", value):
        return "docs_keyword"
    if re.search(r"\b(add|added|new|feat|feature|implement)\b", value):
        return "feature_keyword"
    return "other"


class Decisions(ast.NodeVisitor):
    """单函数语法决策点估计；嵌套函数单独统计，不是控制流图精确圈复杂度。"""
    def __init__(self):
        self.count = 1
        self.calls = Counter()

    def visit_FunctionDef(self, node):
        pass

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        pass

    def generic_visit(self, node):
        if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.IfExp, ast.ExceptHandler)):
            self.count += 1
        elif isinstance(node, ast.BoolOp):
            self.count += len(node.values) - 1
        elif isinstance(node, ast.comprehension):
            self.count += 1 + len(node.ifs)
        super().generic_visit(node)

    def visit_Call(self, node):
        self.calls[ast.unparse(node.func)] += 1
        self.generic_visit(node)


def analyze_source(source: str, filename: str) -> list[dict]:
    tree = ast.parse(source, filename=filename)
    result = []

    def walk(node, parents):
        next_parents = parents
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            visitor = Decisions()
            for child in node.body:
                visitor.visit(child)
            result.append({"file": filename, "name": ".".join(parents + [node.name]),
                           "short_name": node.name, "line": node.lineno, "end_line": node.end_lineno,
                           "physical_lines": node.end_lineno - node.lineno + 1,
                           "decision_estimate": visitor.count,
                           "calls": dict(visitor.calls), "has_docstring": bool(ast.get_docstring(node))})
            next_parents = parents + [node.name]
        elif isinstance(node, ast.ClassDef):
            next_parents = parents + [node.name]
        for child in ast.iter_child_nodes(node):
            walk(child, next_parents)
    walk(tree, [])
    return result


def static_analysis(repo: Path) -> dict:
    functions, files = [], []
    for path in sorted((repo / "more_itertools").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        relative = path.relative_to(repo).as_posix()
        functions.extend(analyze_source(text, relative))
        files.append({"file": relative, "physical_lines": len(text.splitlines())})
    public = [r for r in functions if "." not in r["name"] and not r["name"].startswith("_")]
    result = {"files": files, "function_count": len(functions), "public_function_count": len(public),
              "public_function_docstring_ratio": sum(r["has_docstring"] for r in public) / max(1, len(public)),
              "functions": functions,
              "method": "AST；物理行数包含注释与 docstring；决策点是语法估计；calls 是调用表达式，不保证运行时绑定。"}
    result["repository_practices"] = {
        "readme_present": any((repo / name).is_file() for name in ("README.md", "README.rst")),
        "license_present": (repo / "LICENSE").is_file(),
        "pyproject_present": (repo / "pyproject.toml").is_file(),
        "test_files": len(list((repo / "tests").glob("test_*.py"))),
        "ci_workflows": sorted(p.name for p in (repo / ".github/workflows").glob("*.y*ml")),
        "interpretation": "仅核实文档、许可证、测试文件和 CI 配置的存在；不等于审计其内容或认证项目质量。"}
    write_json(ROOT / "reports" / "static_analysis.json", result)
    return result


def community_stats(items: list[dict], collected_at: str) -> dict:
    closed = [r for r in items if r["closed_at"]]
    times = [(pd.Timestamp(r["closed_at"]) - pd.Timestamp(r["created_at"])).total_seconds() / 86400 for r in closed]
    labels = Counter(label for r in items for label in r["labels"])
    age = [(pd.Timestamp(collected_at) - pd.Timestamp(r["created_at"])).total_seconds() / 86400
           for r in items if not r["closed_at"]]
    return {"count": len(items), "closed_count": len(closed), "open_count": len(items) - len(closed),
            "closed_median_days": float(pd.Series(times).median()) if times else None,
            "closed_p90_days": float(pd.Series(times).quantile(.9)) if times else None,
            "open_median_age_days": float(pd.Series(age).median()) if age else None,
            "labels": dict(labels.most_common(12)),
            "closed_durations_days": times,
            "note": "仅已关闭条目计关闭时长，开放条目为右删失；PR 的 closed_at 不是 merged_at。"}


def statistics(dataset: dict) -> dict:
    commits = pd.DataFrame(dataset["git"]["commits"])
    # 统一 UTC；统计按 committer 时间，作者身份使用 mailmap 后的邮箱。
    dates = pd.to_datetime(commits["committed_at"], utc=True)
    commits["month"] = dates.dt.strftime("%Y-%m")
    commits["year"] = dates.dt.year
    commits["category"] = commits["subject"].map(classify_subject)
    counts = commits.groupby("author_email").size().sort_values(ascending=False)
    threshold = int((counts.cumsum() < .8 * len(commits)).sum()) + 1
    authors = []
    for email, count in counts.head(15).items():
        authors.append({"author": commits.loc[commits.author_email == email, "author"].iloc[0],
                        "email": email, "commits": int(count)})
    release_dates = sorted(pd.Timestamp(r["published_at"]) for r in dataset["community"]["releases"]
                           if r.get("published_at") and not r.get("draft") and not r.get("prerelease"))
    intervals = [(b-a).total_seconds()/86400 for a, b in zip(release_dates, release_dates[1:])]
    c = dataset["community"]
    result = {"commit_count": len(commits), "author_count": len(counts),
              "date_start": dates.min().isoformat(), "date_end": dates.max().isoformat(),
              "monthly": {str(k): int(v) for k, v in commits.groupby("month").size().items()},
              "yearly": {str(k): int(v) for k, v in commits.groupby("year").size().items()},
              "categories": {str(k): int(v) for k, v in commits.groupby("category").size().items()},
              "top_authors": authors, "authors_for_80_percent": threshold,
              "top_author_fraction": float(counts.iloc[0] / len(commits)),
              "merge_commits": int(sum(len(p) > 1 for p in commits.parents)),
              "file_churn": dict(Counter(dataset["git"]["file_churn"]).most_common(12)),
              "issues": community_stats(c["issues"], c["collected_at"]),
              "pull_requests": community_stats(c["pull_requests"], c["collected_at"]),
              "release_count": len(release_dates),
              "release_median_gap_days": float(pd.Series(intervals).median()) if intervals else None,
              "sample": c["sample"], "repository_snapshot_at": c["collected_at"],
              "warnings": ["提交次数不能等同工作量或代码质量。",
                           "fix_keyword 只表示提交标题匹配关键词，不能称为 Bug 修复率。",
                           "Git 为固定 SHA 的完整祖先历史；GitHub 为采集时的条目样本，两个时间边界不同。",
                           "社区样本按最近创建时间选取，不能据此推断全历史关闭率。",
                           "PR 未单独获取 merged_at，关闭时长不表述为合并时长。",
                           "文件 churn 为 git numstat 的新增加删除行，历史改名未追踪合并，二进制记录未计入。"]}
    write_json(ROOT / "reports" / "statistics.json", result)
    return result
