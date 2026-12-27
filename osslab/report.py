from __future__ import annotations

import html
import json
import platform
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .common import ROOT, config, now, read_json, sha256, write_json


def table(headers, rows):
    head = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in row) + "</tr>" for row in rows)
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def figure(name, caption):
    match = re.match(r'图\s*(\d+)[.-](\d+)\s+(.+)', caption)
    label = f'图{match[1]}.{match[2]}  {match[3]}' if match else caption
    title = html.escape(label).replace('  ', '&#160;&#160;', 1)
    return f'<figure><img loading="lazy" src="figures/{name}.png" alt="{html.escape(label)}"><figcaption>{title}</figcaption></figure>'


def build(stats, static, experiments, relational, validation=None):
    cfg = config()
    e = html.escape
    display_time = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M（北京时间）")
    rows = experiments["historical"]
    historical = table(["案例", "修复前", "修复后", "证据"], [
        ["peekable 切片读取量", rows[0]["before"]["consumed"], rows[0]["after"]["consumed"], "PR #1322 / evidence/pr_1322.patch"],
        ["seekable.peek 后剩余元素", rows[1]["before"]["remaining"], rows[1]["after"]["remaining"], "PR #1269 / evidence/pr_1269.patch"]])
    selected = [r for r in static["functions"] if r["name"] in cfg["case_functions"] or r["name"].startswith("peekable.") or r["name"].startswith("seekable.")]
    selected_table = table(["函数/方法", "起始行", "物理行数", "决策点估计"], [[r["name"], r["line"], r["physical_lines"], r["decision_estimate"]] for r in selected])
    tests = experiments["functional"]
    symbol = table(["目标", "工具状态", "实际输出"], [[r["target"], r["status"], r["output"].strip() or "工具没有输出；不得解释为证明所有输入正确"] for r in experiments["symbolic"]])
    validation_html = "<p>独立项目测试尚未记录。</p>" if validation is None else table(["验证项", "结果"], [[k, json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v] for k, v in validation.items() if k not in ["output", "coverage"]])
    sample = stats["sample"]
    body = f"""
<header><p class="eyebrow">开源软件基础课程项目</p><h1>more-itertools<br>开源项目演化与质量分析</h1>
<p class="lead">以 more-itertools 为研究对象，结合仓库历史、社区条目、源码结构和运行实验，分析迭代器工具库的开发演化与行为特点。</p>
<p class="meta">报告更新于 {display_time} · 源码版本记录于 config.json · Python {e(platform.python_version())}</p></header>
<nav><a href="#basis">研究问题</a><a href="#data">数据</a><a href="#history">演化</a><a href="#source">源码</a><a href="#testing">测试</a><a href="#cases">历史修复</a><a href="#limits">结论</a></nav>
<main><section class="metrics"><div><b>{stats['commit_count']:,}</b><span>历史提交</span></div><div><b>{stats['author_count']}</b><span>邮箱作者身份</span></div><div><b>{stats['issues']['count']} / {stats['pull_requests']['count']}</b><span>Issue / PR 样本</span></div><div><b>{tests['passed']} / {tests['total']}</b><span>行为检查通过</span></div></section>
<section id="basis"><h2>1　研究问题与实现</h2><p>more-itertools 提供分组、窗口、预读和回溯等操作。研究围绕开发活动、社区处理时间、延迟执行、缓存状态及边界条件展开，系统实现数据采集、存储、统计、程序分析和实验验证。</p>
<p>项目采用 Git/subprocess 读取历史，SQLite 与 coddpiece 完成存储和查询，AST 与 sys.settrace 分析程序，unittest/coverage 验证行为，icontract/CrossHair 检查契约，matplotlib 与 lolviz 展示结果。</p></section>
<section id="data"><h2>2　数据来源与实验设置</h2><p>Git 数据包含研究版本及其祖先提交，时间统一为 UTC。源码通过仓库内保存的 Git bundle 恢复，版本信息记录于 config.json。社区数据采集于 {e(stats['repository_snapshot_at'][:10])}，按创建时间倒序获取 {cfg['github_pages'] * cfg['github_per_page']} 条，再分离 Issue 和 PR。</p>
{table(['内容','范围'], [['Git 历史',stats['date_start'][:10]+' 至 '+stats['date_end'][:10]], ['社区样本创建时间',str(sample['oldest_created_at'])[:10]+' 至 '+str(sample['newest_created_at'])[:10]], ['分页数量',cfg['github_pages']], ['数据库','data/analysis.sqlite'], ['数据导出','data/commits.csv、issues.csv、pull_requests.csv']])}
<p>原始响应和请求信息保存在 data/raw/github，Git 数据保存在 data/raw/git_history.json。关系代数实验从提交表取 30 条记录，对照 coddpiece 的选择、投影与参数化 SQL，结果一致：<b>{relational['sql_equivalent']}</b>。</p></section>
<section id="history"><h2>3　开发演化与社区分析</h2><p>Git 历史共有 {stats['commit_count']} 次提交和 {stats['author_count']} 个邮箱作者身份。提交最多的身份占 {stats['top_author_fraction']:.2%}，累计达到 80% 提交需要前 {stats['authors_for_80_percent']} 个身份，呈现较集中的分布。</p>
{figure('monthly_commits','图 3-1 月度提交活动')}{figure('authors','图 3-2 提交较多的邮箱作者身份')}{figure('commit_categories','图 3-3 提交标题关键词分类')}
<p>Issue 样本中已关闭 {stats['issues']['closed_count']} 条，关闭时长中位数为 {stats['issues']['closed_median_days']:.2f} 天；PR 样本中已关闭 {stats['pull_requests']['closed_count']} 条。已关闭条目的时长与开放条目的年龄分别统计。</p>
{figure('community_states','图 3-4 社区样本状态')}{figure('issue_labels','图 3-5 Issue 标签分布')}
<p>正式发布记录共 {stats['release_count']} 条，相邻发布时间差的中位数为 {stats['release_median_gap_days']:.2f} 天。</p></section>
<section id="source"><h2>4　源码结构与运行过程</h2><p>AST 分析识别出 {static['function_count']} 个函数或方法定义，其中顶层且名称不以下划线开头的函数有 {static['public_function_count']} 个。语法决策点用于确定源码阅读和边界检查的重点。</p>
{figure('module_lines','图 4-1 模块物理行数')}{figure('static_decisions','图 4-2 函数语法决策点估计')}{selected_table}
<p><b>chunked</b> 按需取得下一组，并在严格模式下检查末组长度；<b>windowed</b> 通过 deque 保持窗口，借助 islice 控制步长；<b>peekable</b> 将预读元素保存到缓存，随后优先由 next 取出。</p>
<p>指定样例共产生 {experiments['trace']['total_events']} 个执行事件，记录调用、行执行、返回和异常过程。</p>
{figure('dynamic_calls','图 4-3 样例实际调用关系')}{figure('object_states','图 4-4 peekable 预读与消费时的缓存状态')}
<p>lolviz 生成的对象引用图保存在 <a href="peekable_object.dot">peekable_object.dot</a>。</p></section>
<section id="testing"><h2>5　测试、契约与性能</h2><p>共执行 {tests['total']} 项行为检查，通过 {tests['passed']} 项。检查覆盖空输入、严格分组、窗口步长、单元素要求、预读状态和 200 组随机性质检查。每条记录包含输入、预期值、实际值和判定结果，见 <a href="functional_tests.json">行为检查记录</a>。</p>
<p>应用适配层通过 icontract 描述输入条件与输出性质，CrossHair 检查分组数公式及真实库调用。错误公式作为对照样本，用于观察不能整除时的向下取整错误。</p>{symbol}
<h3>工程测试与覆盖率</h3>{validation_html}<p><a href="coverage/index.html">工程覆盖率明细</a>与<a href="target_coverage/index.html">目标库实验覆盖率明细</a>分别保存。</p>
{figure('benchmark','图 5-1 相同求和任务的耗时与 Python 分配峰值')}
<p>性能实验比较逐组消费和先物化全部分组两种方式，各组合重复计时 5 次取中位数，并单独测量 Python 分配峰值。大输入下，流式消费保持较低峰值，耗时差异随输入规模变化。</p></section>
<section id="cases"><h2>6　历史缺陷复现</h2>{historical}
<p>PR #1322 的切片实验在修复前后均返回 [3,2,1,0]，输入消费量从 10,000 项降为 4 项。PR #1269 的零长度缓存实验在修复前丢失首个预读元素，修复后保留完整序列。</p>{figure('historical_peekable','图 6-1 历史切片修复前后的输入消费量')}
<p>通过 git show 取得修复前后的类定义，在相同解释器和依赖命名空间下执行。qwerty 计数迭代器记录底层输入消费次数。版本和输出见 <a href="historical_cases.json">历史实验记录</a>，修复补丁保存在 evidence 中。</p></section>
<section id="limits"><h2>7　结论与后续研究</h2><p>本项目将仓库演化与局部行为实验连接起来。提交统计显示开发活动的集中分布；历史案例说明，输入消费量和剩余序列与返回值同样值得检查；契约实验将分组性质转化为可执行的检查条件。</p>
<p>研究采用单项目和最近创建条目的社区样本，关闭时长基于已关闭条目。语法决策点是 AST 层面的估计，动态实验覆盖指定输入，性能峰值统计 Python 分配。后续可扩充社区分页、补充 PR 合并时间，并对切片和缓存边界开展更多状态测试。</p></section>
<section><h2>8　资料来源</h2><ul><li><a href="https://github.com/zhileiren/open-lecture-notes">课程讲义</a></li><li><a href="https://github.com/more-itertools/more-itertools/tree/{cfg['source_commit']}">本实验采用的 more-itertools 源码</a></li><li><a href="https://github.com/more-itertools/more-itertools/pull/1322">PR #1322</a></li><li><a href="https://github.com/more-itertools/more-itertools/pull/1269">PR #1269</a></li></ul>
<p>源程序位于 osslab，原始数据位于 data，实验结果与图表位于 reports，课程报告位于 submission。</p></section></main><footer>开源软件基础课程项目 · more-itertools 开源项目演化与质量分析</footer>
"""
    css = """*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#f3f5f7;color:#192b3e;font:16px/1.85 'Microsoft YaHei',sans-serif}header{padding:64px max(24px,calc((100vw - 1080px)/2));background:#132f42;color:white}h1{font-size:clamp(34px,5vw,56px);line-height:1.23;margin:14px 0 24px}h2{font-size:26px;line-height:1.5;margin:0 0 22px}h3{font-size:20px}.eyebrow{letter-spacing:.13em;color:#89d6d9}.lead{max-width:850px;font-size:19px;color:#d6e5e9}.meta{font-size:13px;color:#abc4ce;overflow-wrap:anywhere}nav{position:sticky;top:0;background:#fff;border-bottom:1px solid #d9e2e8;display:flex;gap:24px;padding:13px 24px;justify-content:center;z-index:2;overflow:auto}a{color:#08778c;text-underline-offset:4px}nav a{text-decoration:none;white-space:nowrap}main{max-width:1128px;margin:auto;padding:32px 24px}section{background:white;padding:36px;margin-bottom:24px;border:1px solid #e0e7ec;border-radius:10px;scroll-margin-top:76px}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:20px;background:#e7f1f3}.metrics b{display:block;font-size:32px;color:#126578}.metrics span{font-size:13px}p,li{overflow-wrap:anywhere}code{font-family:Consolas,monospace;background:#e7f0f3;color:#174b5f;padding:2px 5px;border-radius:4px}header code{background:#244658;color:white}figure{margin:28px 0}img{max-width:100%;height:auto;display:block;border:1px solid #e4ebef}figcaption{font-size:13px;color:#647789;margin-top:8px}.table-wrap{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px;margin:22px 0}th,td{padding:12px;text-align:left;vertical-align:top;border-bottom:1px solid #dde6ec;white-space:pre-wrap;overflow-wrap:anywhere;min-width:110px}th{background:#eaf2f5}footer{text-align:center;padding:24px;font-size:12px;color:#617282}@media(max-width:650px){h1{font-size:30px}header{padding:36px 20px}section{padding:22px 18px}.metrics{grid-template-columns:repeat(2,1fr)}main{padding:16px 10px}nav{justify-content:flex-start;gap:20px}h2{font-size:23px}}"""
    body = re.sub(r'(?<=[\u3400-\u9fff]) +(?=[A-Za-z0-9])|(?<=[A-Za-z0-9]) +(?=[\u3400-\u9fff])', '', body)
    (ROOT / "reports" / "final_report.html").write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>more-itertools开源项目演化与质量分析</title><style>' + css + '</style>' + body + '</html>', encoding="utf-8")
    summary = {"generated_at": now(), "source_commit": cfg["source_commit"], "statistics": stats,
               "functional_total": tests["total"], "functional_passed": tests["passed"],
               "historical_cases": rows, "relational_demo": relational, "validation": validation}
    write_json(ROOT / "reports" / "summary.json", summary)
    manifest = []
    for base in [ROOT / "data" / "raw", ROOT / "evidence", ROOT / "vendor"]:
        for path in sorted(base.rglob("*")):
            if path.is_file():
                manifest.append({"path": path.relative_to(ROOT).as_posix(), "sha256": sha256(path), "bytes": path.stat().st_size})
    bundle = ROOT / "upstream" / "more-itertools.bundle"
    if bundle.exists():
        manifest.append({"path": bundle.relative_to(ROOT).as_posix(), "sha256": sha256(bundle), "bytes": bundle.stat().st_size})
    write_json(ROOT / "reports" / "provenance_manifest.json", {"generated_at": now(), "files": manifest})
    return ROOT / "reports" / "final_report.html"
