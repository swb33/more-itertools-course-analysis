"""从真实数据生成可执行 Notebook，并顺序执行每个代码单元保存输出。"""
import ast
import contextlib
import io
import os
from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parent


def main():
    cells = [
        nbf.v4.new_markdown_cell("# more-itertools 开源项目研究过程\n\n从数据来源、统计口径到实际迭代器行为，按完整研究过程检查结果。此笔记使用项目缓存，不在打开时自动访问网络。"),
        nbf.v4.new_code_cell('''from pathlib import Path
import sys, json, sqlite3
import pandas as pd
root = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "osslab").is_dir())
sys.path.insert(0, str(root))
from osslab.common import read_json
from osslab.experiments import load_target
target = load_target()
cfg = read_json(root / "config.json")
print("固定源码:", cfg["source_commit"])
print("版本字符串:", target.__version__)'''),
        nbf.v4.new_markdown_cell("## 1 原始数据与统计边界\n\nGit 使用固定提交的祖先历史；社区条目按最近创建时间取样。两个范围不能混为全量历史。"),
        nbf.v4.new_code_cell('''stats = read_json(root / "reports/statistics.json")
print("提交数:", stats["commit_count"], "作者邮箱身份数:", stats["author_count"])
print("Git 时间:", stats["date_start"], "至", stats["date_end"])
print("社区样本:", stats["sample"])
pd.DataFrame(stats["top_authors"]).head(8)'''),
        nbf.v4.new_markdown_cell("## 2 从 SQLite 查询到表格\n\n作者提交次数不等同贡献质量。所有 SQL 值参数化；真实数据库是 data/analysis.sqlite。"),
        nbf.v4.new_code_cell('''with sqlite3.connect(root / "data/analysis.sqlite") as conn:
    authors = pd.read_sql_query("SELECT author, count(*) AS commits FROM commits GROUP BY author_email ORDER BY commits DESC LIMIT 8", conn)
authors'''),
        nbf.v4.new_markdown_cell("## 3 静态阅读定位\n\n函数决策点为透明的语法近似；嵌套函数单独计数。先定位，再打开固定源码解释执行过程。"),
        nbf.v4.new_code_cell('''source = read_json(root / "reports/static_analysis.json")
pd.DataFrame([{k:r[k] for k in ["name","line","physical_lines","decision_estimate"]} for r in source["functions"] if r["name"] in ["chunked","windowed","one","only","divide"]])'''),
        nbf.v4.new_markdown_cell("## 4 小输入观察真实行为\n\n先预测分组、窗口与缓存，再运行观察。peek 会预读到缓存，但不能使后续遍历丢失该元素。"),
        nbf.v4.new_code_cell('''print("分组:", list(target.chunked([1,2,3,4,5], 2)))
print("窗口:", list(target.windowed([1,2,3,4,5], 3)))
p = target.peekable([10,20,30])
print("创建后:", list(p._cache))
print("peek:", p.peek(), "缓存:", list(p._cache))
print("next:", next(p), "缓存:", list(p._cache))
print("剩余:", list(p))'''),
        nbf.v4.new_markdown_cell("## 5 历史修复前后对照\n\n这里展示已知历史问题，不是新发现的漏洞。完整代码与修复补丁在 experiments.py 和 evidence/。"),
        nbf.v4.new_code_cell('''cases = read_json(root / "reports/historical_cases.json")
for case in cases:
    print(case["url"])
    print("修复前:", case["before"])
    print("修复后:", case["after"])
    print("复现:", case["reproduced"])'''),
        nbf.v4.new_markdown_cell("## 6 契约与错误反例\n\nwrong_chunk_count 是人为注入的错误公式，不属于上游库。它在不能整除时漏掉最后一组。CrossHair 完整输出另存于 reports/symbolic_results.json。"),
        nbf.v4.new_code_cell('''from osslab.contracts import chunk_count, wrong_chunk_count, checked_chunked
print("正确分组数:", chunk_count(3,2))
print("真实库适配:", checked_chunked([1,2,3],2))
try:
    wrong_chunk_count(3,2)
except Exception as error:
    print(type(error).__name__, str(error))'''),
        nbf.v4.new_markdown_cell("## 7 验证与局限\n\n工程测试、选定函数实验和整个库的覆盖率口径要分清。没有失败不能证明全部输入正确。"),
        nbf.v4.new_code_cell('''validation = read_json(root / "reports/validation.json")
print(json.dumps(validation, ensure_ascii=False, indent=2))
print("完整报告:", root / "reports/final_report.html")''')]
    notebook = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}})
    namespace = {}
    os.chdir(ROOT)
    count = 0
    for cell in notebook.cells:
        if cell.cell_type != "code":
            continue
        count += 1
        tree = ast.parse(cell.source)
        last = tree.body.pop() if tree.body and isinstance(tree.body[-1], ast.Expr) else None
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            exec(compile(tree, "<notebook>", "exec"), namespace)
            value = eval(compile(ast.Expression(last.value), "<notebook>", "eval"), namespace) if last else None
        cell.execution_count = count
        cell.outputs = []
        if stdout.getvalue():
            cell.outputs.append(nbf.v4.new_output("stream", name="stdout", text=stdout.getvalue()))
        if value is not None:
            cell.outputs.append(nbf.v4.new_output("execute_result", data={"text/plain": repr(value)}, execution_count=count))
    nbf.validate(notebook)
    path = ROOT / "notebooks" / "研究过程.ipynb"
    nbf.write(notebook, path)
    print(f"Notebook 已逐单元执行并验证：{count} 个代码单元；{path}")


if __name__ == "__main__":
    main()
