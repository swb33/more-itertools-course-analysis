from __future__ import annotations

import html
import re
from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from .common import ROOT

FIGURES = ROOT / "reports" / "figures"


def setup():
    FIGURES.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
                         "axes.unicode_minus": False, "figure.dpi": 135, "savefig.dpi": 150,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.titleweight": "bold", "axes.labelcolor": "#324357", "text.color": "#172b42"})


def save(fig, name):
    for text in fig.findobj(matplotlib.text.Text):
        text.set_text(re.sub(r'(?<=[\u3400-\u9fff]) +(?=[A-Za-z0-9])|(?<=[A-Za-z0-9]) +(?=[\u3400-\u9fff])', '', text.get_text()))
    fig.tight_layout()
    fig.savefig(FIGURES / (name + ".png"), bbox_inches="tight", facecolor="white")
    fig.savefig(FIGURES / (name + ".svg"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


def bar(data, title, name, horizontal=False):
    fig, ax = plt.subplots(figsize=(9, 4.6))
    labels, values = list(data), list(data.values())
    if horizontal:
        ax.barh(labels[::-1], values[::-1], color="#147d92")
    else:
        ax.bar(labels, values, color="#147d92")
        ax.tick_params(axis="x", rotation=25)
    ax.set_title(title, loc="left", pad=18)
    ax.grid(axis="x" if horizontal else "y", alpha=.15)
    save(fig, name)


def generate(stats, static, experiments):
    setup()
    monthly = pd.Series(stats["monthly"], dtype=int)
    monthly.index = pd.to_datetime(monthly.index)
    monthly = monthly.reindex(pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS"), fill_value=0)
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(monthly.index, monthly.values, color="#147d92", linewidth=1.8)
    ax.fill_between(monthly.index, monthly.values, alpha=.1, color="#147d92")
    ax.set_title("固定提交历史：月度提交数量（UTC）", loc="left")
    ax.set_ylabel("提交数")
    ax.grid(alpha=.15)
    save(fig, "monthly_commits")
    bar({r["author"] + " · " + r["email"].split("@")[0][:12]: r["commits"] for r in stats["top_authors"][:10]},
        "作者提交数量（按邮箱身份汇总）", "authors", True)
    bar(stats["categories"], "提交标题关键词分类", "commit_categories")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for ax, key, title in zip(axes, ["issues", "pull_requests"], ["Issue 样本", "PR 样本"]):
        r = stats[key]
        ax.bar(["Open", "Closed"], [r["open_count"], r["closed_count"]], color=["#db9b42", "#147d92"])
        ax.set_title(f"{title} n={r['count']}（按创建时间取样）")
    save(fig, "community_states")
    bar(stats["issues"]["labels"], "Issue 样本标签频次（允许一条多标签）", "issue_labels", True)
    top = sorted(static["functions"], key=lambda r: r["decision_estimate"], reverse=True)[:12]
    bar({r["name"]: r["decision_estimate"] for r in top}, "函数语法决策点估计 Top 12（用于阅读定位）", "static_decisions", True)
    bar({r["file"].split("/")[-1]: r["physical_lines"] for r in static["files"]}, "模块物理行数（包括注释与文档）", "module_lines")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for mode, color in [("streaming", "#147d92"), ("materialized", "#db9b42")]:
        rows = [r for r in experiments["benchmark"] if r["mode"] == mode]
        axes[0].plot([r["length"] for r in rows], [r["median_seconds"] * 1000 for r in rows], "o-", label=mode, color=color)
        axes[1].plot([r["length"] for r in rows], [r["peak_python_bytes"] / 1024 for r in rows], "o-", label=mode, color=color)
    axes[0].set_title("相同求和任务：5 次运行中位耗时 / ms")
    axes[1].set_title("tracemalloc 测得 Python 分配峰值 / KiB")
    for ax in axes:
        ax.set_xscale("log")
        ax.set_xlabel("输入元素数")
        ax.legend()
    save(fig, "benchmark")
    fig, ax = plt.subplots(figsize=(8, 4))
    case = experiments["historical"][0]
    ax.bar(["修复前", "修复后"], [case["before"]["consumed"], case["after"]["consumed"]], color=["#db9b42", "#147d92"])
    ax.set_yscale("log")
    ax.set_title("PR #1322：同样切片结果，输入消耗量 10000 → 4", loc="left")
    ax.set_ylabel("next() 调用数（对数轴）")
    save(fig, "historical_peekable")
    # 从实际 trace 提取调用边，不把静态调用表达式当作动态证据。
    edges = Counter((r["caller"], r["callee"]) for r in experiments["trace"]["calls"])
    names = sorted(set(n for pair in edges for n in pair))
    fig, ax = plt.subplots(figsize=(10, max(4, len(names) * .35)))
    positions = {name: (index % 2, -index) for index, name in enumerate(names)}
    for (a, b), count in edges.items():
        x, y = positions[a]
        xx, yy = positions[b]
        ax.annotate("", xy=(xx, yy), xytext=(x, y), arrowprops={"arrowstyle": "->", "color": "#a2b1bc", "connectionstyle": "arc3,rad=.13"})
    for name, (x, y) in positions.items():
        ax.text(x, y, name, ha="center", va="center", bbox={"boxstyle": "round,pad=.4", "fc": "#e9f3f5", "ec": "#147d92"}, fontsize=9)
    ax.set_xlim(-.6, 1.6)
    ax.set_ylim(-len(names), 1)
    ax.axis("off")
    ax.set_title("本次实验观察到的函数调用关系（仅本次路径）", loc="left")
    save(fig, "dynamic_calls")
    states = experiments["trace"]["peekable_states"]
    fig, axes = plt.subplots(1, 3, figsize=(10, 3))
    for ax, key, label in zip(axes, ["before", "after_peek", "after_next"], ["创建后", "peek() 后", "next() 后"]):
        ax.text(.5, .55, "_cache = " + repr(states[key]), ha="center", va="center", fontsize=15,
                bbox={"boxstyle": "round,pad=.6", "fc": "#e9f3f5", "ec": "#147d92"})
        ax.set_title(label)
        ax.axis("off")
    fig.suptitle("实际对象状态：peek 缓存首项，next 消耗缓存")
    save(fig, "object_states")
    return sorted(p.name for p in FIGURES.glob("*.png"))
