from __future__ import annotations

import html
import json
import platform
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .common import ROOT, config, now, read_json, sha256, write_json


def table(headers, rows):
    head = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in row) + "</tr>" for row in rows)
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def figure(name, caption):
    return f'<figure><img loading="lazy" src="figures/{name}.png" alt="{html.escape(caption)}"><figcaption>{html.escape(caption)}</figcaption></figure>'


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
    limits = "".join(f"<li>{e(s)}</li>" for s in stats["warnings"])
    sources = read_json(ROOT / "evidence" / "sources.json")
    source_names = {"course_outline": "任志磊老师公开课程大纲", "2022_topics": "2022 GitHub 热门项目分析与学生保存的选题列表",
                    "2020_tender": "2020 招标信息爬取作业", "2020_dism": "Dism++ 更新日志分析（课程年份未核实）",
                    "2024_holidays": "python-holidays 综合分析", "2024_pytest": "标注为 2024 年的 Pytest 分析",
                    "2025_flask": "Flask 综合分析（课程年份未核实）", "2025_rocketmq": "RocketMQ 综合分析（课程年份未核实）",
                    "2025_requests": "Requests 提交历史分析（报告日期与建库时间存在不一致）"}
    source_list = "".join(f'<li><a href="{e(r["url"], quote=True)}">{e(source_names.get(r["id"], r["id"]))}</a></li>' for r in sources if "error" not in r)
    validation_html = "<p>独立项目测试尚未记录。</p>" if validation is None else table(["验证项", "结果"], [[k, json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v] for k, v in validation.items() if k not in ["output", "coverage"]])
    sample = stats["sample"]
    body = f"""
<header><p class="eyebrow">开源软件基础 · 个人综合大作业</p><h1>more-itertools<br>开源项目演化与质量分析</h1>
<p class="lead">从真实 Git 历史和社区条目出发，结合源码结构、运行轨迹、边界测试与历史修复，回答一个迭代器工具库如何演化、怎样保持行为正确。</p>
<p class="meta">生成于 {display_time} · 源码固定于 <code>{cfg['source_commit'][:12]}</code> · Python {e(platform.python_version())}</p></header>
<nav><a href="#basis">选题依据</a><a href="#data">数据</a><a href="#history">演化</a><a href="#source">源码</a><a href="#testing">测试</a><a href="#cases">历史修复</a><a href="#limits">边界</a></nav>
<main><section class="metrics"><div><b>{stats['commit_count']:,}</b><span>固定 SHA 的历史提交</span></div><div><b>{stats['author_count']}</b><span>邮箱身份数</span></div><div><b>{stats['issues']['count']} / {stats['pull_requests']['count']}</b><span>Issue / PR 样本</span></div><div><b>{tests['passed']} / {tests['total']}</b><span>函数行为检查通过</span></div></section>
<section id="basis"><h2>1　选题依据与研究问题</h2><p>往届材料包含 GitHub 热门项目分析、开源项目提交历史、Issue 挖掘、源码阅读、功能测试以及数据可视化。2020 年的招标爬取、Dism++ 日志分析说明课程实践也可向实际数据应用扩展；2022 年学生保存的可选题目还包含执行路径可视化和自动化测试。它们支持综合分析的方向，不构成本学期老师的评分要求。</p>
<p>本项目更换研究对象为 MIT 许可证的 more-itertools，研究：①提交活动与贡献集中程度怎样变化？②最近创建的 Issue/PR 暴露哪些维护主题？③迭代器的延迟执行与缓存如何工作？④边界条件与历史修复能否用可重复实验解释？</p>
<p>本学期材料的对应关系：Git/subprocess → 历史采集；Jupyter → 探索笔记；unittest/coverage → 行为与覆盖检查；装饰器/icontract/CrossHair → 契约与反例；coddpiece → 关系代数查询；lolviz → 实际对象 DOT 图。数据分析、AST 和历史缺陷复现是综合扩展。</p></section>
<section id="data"><h2>2　数据来源与可复现边界</h2><p>Git 统计范围为固定提交及其全部祖先，时间以 committer 时间转为 UTC。源码版本字符串为 {e(experiments.get('target_version','11.2.1'))}，固定 SHA 包含该正式版本发布后的修改，不能用同版本号的 pip 安装包替代。社区数据在 {e(stats['repository_snapshot_at'])} 采集，按创建时间倒序最多获取 {cfg['github_pages'] * cfg['github_per_page']} 条，随后严格区分 Issue 与 PR。</p>
{table(['范围','实际边界'], [['Git 时间', stats['date_start']+' 至 '+stats['date_end']], ['社区样本创建时间',str(sample['oldest_created_at'])+' 至 '+str(sample['newest_created_at'])], ['样本是否截断',sample['truncated']], ['分页重叠去重数',sample['duplicate_count']], ['数据库','data/analysis.sqlite'],['数据导出','data/commits.csv、issues.csv、pull_requests.csv']])}
<p>原始响应包含 URL、采集时间和分页标记，保存在 data/raw/github；原始 Git 对象保存在 data/raw/git_history.json。复现推荐离线运行，避免实时条目变化。关系代数示例在同一 30 条演示数据上验证选择与投影结果与参数化 SQL 一致：<b>{relational['sql_equivalent']}</b>。</p></section>
<section id="history"><h2>3　开发演化与社区分析</h2><p>共有 {stats['commit_count']} 次提交；按邮箱归并后共有 {stats['author_count']} 个身份。提交次数排名第一的身份占 {stats['top_author_fraction']:.1%}；累计达到 80% 提交需要 {stats['authors_for_80_percent']} 个身份。这反映提交分布，不能直接解释为代码质量或实际工作量。</p>
{figure('monthly_commits','主线祖先历史的月度活动，缺失月份填 0。')}{figure('authors','身份按邮箱归并，显示前 10。')}{figure('commit_categories','关键词采用 fix → test → docs → feature 的匹配优先级，剩余归 other。')}
<p>样本中 Issue 已关闭 {stats['issues']['closed_count']} 条，关闭时长中位数为 {stats['issues']['closed_median_days']} 天；PR 已关闭 {stats['pull_requests']['closed_count']} 条。PR 只获得 closed_at，因此不计算或声称合并效率。开放条目仍在进行中，其等待时长与已关闭条目分开。</p>
{figure('community_states','最近创建样本的状态分布，不是全历史关闭率。')}{figure('issue_labels','标签可能重叠；无标签条目不会凭空分配类别。')}
<p>获取了 {stats['release_count']} 个正式发布记录，其已获取范围内相邻发布时间差中位数为 {stats['release_median_gap_days']} 天。未将当前 Stars 数倒推出历史增长曲线。</p></section>
<section id="source"><h2>4　源码结构与运行机理</h2><p>AST 扫描 more_itertools 下 Python 源文件，发现 {static['function_count']} 个函数/方法，其中顶层公开函数 {static['public_function_count']} 个。这里的决策点统计是透明的语法近似，不能等同专业控制流分析。</p>
{figure('module_lines','模块规模帮助安排阅读顺序。')}{figure('static_decisions','高决策点函数是阅读线索，不直接等同存在缺陷。')}{selected_table}
<p>仓库规范性检查：README={static['repository_practices']['readme_present']}；许可证={static['repository_practices']['license_present']}；pyproject={static['repository_practices']['pyproject_present']}；测试文件 {static['repository_practices']['test_files']} 个；CI 配置 {e(', '.join(static['repository_practices']['ci_workflows']))}。这些是可核实的维护线索，不构成质量认证，也不打出没有依据的“成熟度总分”。</p>
<p><b>chunked：</b>通过 partial 固定 take 的参数，再用带哨兵值的 iter 按需取下一组；严格模式检查末组长度。<b>windowed：</b>使用 deque 保存固定宽度的窗口，以 islice 控制步长，并在需要时补齐末窗。<b>peekable：</b>peek 将下一项放入缓存，保留给后续 next 取出；next 优先弹出缓存；负索引或某些切片可能需要消费更多输入。以上解释对应固定 SHA 的真实源码。</p>
<p>一次实际调用中记录 {experiments['trace']['total_events']} 个 call/line/return/exception 事件；事件截断状态为 {experiments['trace']['truncated']}。</p>
{figure('dynamic_calls','从 sys.settrace 的实际 call 事件提取，图中不代表全部可能路径。')}{figure('object_states','读取自真实对象 _cache 的三种状态。')}<p>lolviz 对象图源码：<a href="peekable_object.dot">peekable_object.dot</a>；有 Graphviz dot 时可自行渲染。状态图已经独立生成，无需系统安装额外程序。</p></section>
<section id="testing"><h2>5　功能测试、性质检查与契约</h2><p>执行 {tests['total']} 条行为检查，通过 {tests['passed']} 条。覆盖空输入、正常输入、非法尺寸、严格分组、窗口步长、单元素要求、重复 peek/prepend，以及固定种子的 200 组随机性质检查。独立参考算法对照窗口结果，重建与均衡性质对照分组结果。详情：<a href="functional_tests.json">完整输入、预期与实际结果</a>。</p>
<p>icontract 条件属于本项目的应用适配层；CrossHair 分别分析正确的分组数公式、教学注入错误的公式，以及调用真实库的有界适配层。错误公式的反例不属于 more-itertools 漏洞。工具超时或无法确认必须如实保留，不能写成“证明正确”。</p>{symbol}
<h3>独立工程验证</h3>{validation_html}<p><a href="coverage/index.html">工程覆盖率明细</a> · <a href="target_coverage/index.html">选定函数实验的上游覆盖明细</a>。工程覆盖率与上游覆盖率分开，不把只测试几个函数说成测试了整个库。</p>
{figure('benchmark','性能实验对相同输入求和，5 次耗时取中位数；内存只统计 Python 分配，不包括完整进程 RSS。')}<p>该实验比较同一 chunked 接口的流式消费与先全部物化，说明使用方式如何影响峰值分配，不能据此推广为库在所有任务中更快。</p></section>
<section id="cases"><h2>6　两个已有历史修复的复现</h2>{historical}
<p>PR #1322 中，<code>peekable(range(10000))[3::-1]</code> 在修复前后都返回 [3,2,1,0]，但输入消耗从 10000 项降为 4 项。PR #1269 中，<code>seekable([1,2,3], maxlen=0).peek()</code> 修复前导致后续遍历丢失 1，修复后保留完整序列。它们是已知历史案例，不是本项目新发现的漏洞。</p>{figure('historical_peekable','有限输入使过度消费可以被安全、确定地计数。')}
<p>为隔离行为差异，本实验用 git show 提取两个修复前后的类定义，在相同解释器与固定版模块依赖命名空间执行。修复提交、父提交及输出都保存在 <a href="historical_cases.json">historical_cases.json</a>；并保留 Git 补丁。此方法没有宣称复建完整旧版依赖环境。</p></section>
<section id="limits"><h2>7　结论、局限与改进</h2><p>该项目完成从原始数据、结构化存储、统计分析、源码阅读、动态追踪到可重复行为实验的流程。案例显示：返回值相同也可能存在不必要的输入消耗；缓存边界也可能造成迭代器状态错误。仅靠正常示例与提交数量不足以评价库质量，应结合边界测试、输入消费计数和具体修复证据。</p><ul>{limits}</ul>
<p>下一步可在相同口径下扩充社区全量分页、引入准确 merged_at 与审查时间、对更多迭代器类做状态机测试。当前未对整个库作形式化证明，也不将有限实验中的“未失败”表述为“没有缺陷”。</p></section>
<section><h2>8　来源与交付清单</h2><ul>{source_list}<li><a href="https://github.com/more-itertools/more-itertools/tree/{cfg['source_commit']}">研究对象固定源码</a></li><li><a href="https://github.com/more-itertools/more-itertools/pull/1322">PR #1322</a>、<a href="https://github.com/more-itertools/more-itertools/pull/1269">PR #1269</a></li></ul>
<p>源程序：osslab/；参数：config.json；复现依赖：requirements.lock.txt；原始资料：evidence/；原始数据与 SQLite：data/；实验日志与图表：reports/；探索入口：notebooks/；独立测试：tests/。本报告分析结论由实际运行结果填充。</p></section></main><footer>个人综合实践 · 分析对象采用 MIT 许可证，许可证保留于 upstream/more-itertools/LICENSE · 原始课堂文件保持原位置</footer>
"""
    css = """*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#f3f5f7;color:#192b3e;font:16px/1.85 'Microsoft YaHei',sans-serif}header{padding:64px max(24px,calc((100vw - 1080px)/2));background:#132f42;color:white}h1{font-size:clamp(34px,5vw,56px);line-height:1.23;margin:14px 0 24px}h2{font-size:26px;line-height:1.5;margin:0 0 22px}h3{font-size:20px}.eyebrow{letter-spacing:.13em;color:#89d6d9}.lead{max-width:850px;font-size:19px;color:#d6e5e9}.meta{font-size:13px;color:#abc4ce;overflow-wrap:anywhere}nav{position:sticky;top:0;background:#fff;border-bottom:1px solid #d9e2e8;display:flex;gap:24px;padding:13px 24px;justify-content:center;z-index:2;overflow:auto}a{color:#08778c;text-underline-offset:4px}nav a{text-decoration:none;white-space:nowrap}main{max-width:1128px;margin:auto;padding:32px 24px}section{background:white;padding:36px;margin-bottom:24px;border:1px solid #e0e7ec;border-radius:10px;scroll-margin-top:76px}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:20px;background:#e7f1f3}.metrics b{display:block;font-size:32px;color:#126578}.metrics span{font-size:13px}p,li{overflow-wrap:anywhere}code{font-family:Consolas,monospace;background:#e7f0f3;color:#174b5f;padding:2px 5px;border-radius:4px}header code{background:#244658;color:white}figure{margin:28px 0}img{max-width:100%;height:auto;display:block;border:1px solid #e4ebef}figcaption{font-size:13px;color:#647789;margin-top:8px}.table-wrap{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px;margin:22px 0}th,td{padding:12px;text-align:left;vertical-align:top;border-bottom:1px solid #dde6ec;white-space:pre-wrap;overflow-wrap:anywhere;min-width:110px}th{background:#eaf2f5}footer{text-align:center;padding:24px;font-size:12px;color:#617282}@media(max-width:650px){h1{font-size:30px}header{padding:36px 20px}section{padding:22px 18px}.metrics{grid-template-columns:repeat(2,1fr)}main{padding:16px 10px}nav{justify-content:flex-start;gap:20px}h2{font-size:23px}}"""
    (ROOT / "reports" / "final_report.html").write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>more-itertools 开源项目演化与质量分析</title><style>' + css + '</style>' + body + '</html>', encoding="utf-8")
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
