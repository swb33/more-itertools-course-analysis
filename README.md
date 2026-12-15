# more-itertools 开源项目演化与质量分析

本项目是《开源软件基础》的个人综合实践。研究对象为 [more-itertools](https://github.com/more-itertools/more-itertools)，覆盖真实仓库数据采集、结构化存储、开发演化统计、源码结构分析、动态追踪、边界测试、函数契约、历史修复复现、性能实验及报告生成。

源码固定在 `08dca284ba5446a026afdc34067b658f9da989eb`。该提交的版本字符串仍为 `11.2.1`，但包含正式发布后的修改，因此不能用 `pip install more-itertools==11.2.1` 替代本项目的 Git 快照。运行程序会检查实际加载路径与 SHA。

本项目对应 2026 年课程要求推荐的开源仓库演化分析与 AST/动态程序分析方向。报告按需求分析、设计、实现、测试组织；两个历史案例是上游已修复问题的复现，没有声称发现并提交新 bug。早期选题推导保留在 [docs/选题依据与任务书.md](docs/选题依据与任务书.md)，正式要求优先于早期推定。

## GitHub 交付说明

仓库地址：https://github.com/swb33/more-itertools-course-analysis

本仓库于 2026 年 12 月 15 日开始导入已有本地成果，Git 提交时间表示仓库整理和后续修改时间，不代表此前每个模块的开发日期。项目按个人综合实践组织，AI 协助代码和报告整理。后续按真实修改提交，不补造过去的历史。

- [课程报告（Word）](submission/more-itertools开源项目演化与质量分析-课程报告.docx)
- [课程报告（PDF）](submission/more-itertools开源项目演化与质量分析-课程报告.pdf)

报告封面的姓名、学号、班级和仓库地址仍需在正式提交前补齐。

## 先看成果

- [完整分析报告](reports/final_report.html)：数据口径、结果、源码分析、历史案例、测试结果与局限。
- [机器可读摘要](reports/summary.json)：报告背后的实际运行数据。
- [探索笔记](notebooks/研究过程.ipynb)：按采集、统计、源码、实验顺序阅读。
- [复现与答辩说明](docs/复现与答辩.md)：从哪里开始读代码、怎样解释成果。

## 运行

环境要求：Python 3.11、Git。所有第三方依赖只安装到项目目录的 `.venv`，不修改 pip 全局配置。

```powershell
# 已有环境：使用保留的原始数据，完整重跑分析、实验、测试和报告
.\run.ps1

# 新电脑：先安装依赖，再离线复现
.\bootstrap.ps1
.\run.ps1

# 网络重新采集社区数据
.\run.ps1 -Online -Refresh
```

也可以直接使用 Python，不依赖激活虚拟环境：

```powershell
.\.venv\Scripts\python.exe run.py run --offline
.\.venv\Scripts\python.exe run.py collect --refresh
.\.venv\Scripts\python.exe run.py test
.\.venv\Scripts\python.exe run.py report
```

`run.py` 能从其他工作目录启动。`--offline` 与 `--refresh` 不能同时使用。网络采集遇到 GitHub 限流会明确失败并保留已取得的分页缓存，不会捏造缺失数据。若需要令牌，只通过当前进程的 `GITHUB_TOKEN` 环境变量读取，不保存到代码或报告。

第一次安装依赖需要网络；保留原始缓存和 Git bundle 后，分析流程本身可以离线运行。提交包不包含虚拟环境；新电脑应先完成环境安装。

## 项目结构

```text
config.json                 固定源码 SHA、样本页数、随机种子
osslab/
  collect.py                Git 命令、GitHub 分页、缓存与去重
  store.py                  SQLite、CSV、coddpiece 与 SQL 对照
  analyze.py                pandas 统计、AST 结构与决策点估计
  experiments.py            行为矩阵、动态追踪、历史案例、性能、CrossHair
  contracts.py              本项目适配层的 icontract 契约及教学错误公式
  plots.py                  图表与实际状态图
  report.py                 数据驱动的完整中文报告与溯源清单
  cli.py                    端到端流程与验证
data/                       原始缓存、SQLite 和 CSV
evidence/                   课程/往届材料原文、来源索引、历史修复补丁
upstream/                   第三方库副本与用于离线还原的 Git bundle
reports/                    图表、实验数据、测试日志、两套覆盖率、完整报告
tests/                      独立工程测试，测试临时产物保留在 _runs/
notebooks/                  研究过程 Notebook
docs/                       任务依据、数据字典、复现和答辩说明
```

## 核心研究内容

1. 固定提交及祖先的完整 Git 历史，结合作者、月份、标题关键词和文件 churn 分析。
2. 采集最近创建的 Issue/PR 样本并正确分离；统计状态、标签、关闭时长和开放条目年龄。
3. 阅读 `chunked`、`windowed`、`peekable`、`seekable` 等核心实现，以 AST 和真实运行轨迹定位行为。
4. 使用独立预期值、参考实现和固定随机种子的性质检查验证边界行为。
5. 为应用适配层加契约，运行 CrossHair；区分上游行为、适配层性质与教学注入错误。
6. 对照 PR #1322、#1269 的修复前后源码，复现过度消耗输入与缓存丢失元素问题。
7. 对比流式消费与先物化全部数据的耗时和 Python 内存分配峰值。
8. 导出可追溯数据、图表、报告、测试日志和依赖锁定文件。

## 解释结果时的边界

- Git 历史固定于 `config.json` 的完整 SHA；GitHub 社区条目为采集时的真实样本，两个边界分别报告。
- 提交数不等同贡献质量；标题包含 `fix` 不等同真实缺陷修复数量。
- PR 关闭时间不等同合并时间；当前 Stars 数不能推导历史增长。
- AST 决策点是透明的语法近似，不冒充精确控制流复杂度。
- 历史案例属于上游已修复问题，不称为本项目新发现的漏洞。
- 整体工程覆盖率与目标库实验覆盖率分开统计，不夸大对目标库的覆盖范围。
- 没有执行批量删除命令，现有课堂文件保留原位置。

## 第三方代码

more-itertools 使用 MIT 许可证，完整许可证随第三方源码保留。项目自写代码也采用 MIT 许可证。往届学生材料仅用于来源核对和研究方向归纳，不作为本项目代码或数据。

lolviz 的原始许可证与预构建小型 wheel 保存在 `vendor/`，用于避免新电脑在安装时构建源码包。图表使用 matplotlib 生成；lolviz 另外输出真实对象图的 DOT，若要把 DOT 再渲染成其他格式，可使用 Graphviz 的 `dot` 程序。

报告浏览器 QA 独立于核心流程：需要 `requirements-qa.txt` 的 Playwright 和其 Chromium 浏览器；运行 `verify_report.py` 会检查图片、锚点和手机宽度。提交包没有包含浏览器程序或虚拟环境。
