# more-itertools 开源项目演化与质量分析

《开源软件基础》课程项目。以 Python 迭代工具库 [more-itertools](https://github.com/more-itertools/more-itertools) 为对象，分析开发活动、社区条目和源码行为，实现从数据采集、存储、程序分析到测试与报告生成的完整流程。

## 研究内容

| 方向 | 方法 | 产出 |
| --- | --- | --- |
| 仓库演化 | 解析 Git 历史，统计提交活动、作者分布和文件变更 | 演化统计、月度活动图、作者分布图 |
| 社区分析 | 分页采集 Issue 与 PR，分析状态、标签和关闭时长 | 社区数据表与统计结果 |
| 程序分析 | AST 提取函数结构与语法决策点，动态追踪调用及缓存状态 | 结构分析、调用轨迹、对象状态图 |
| 质量实验 | 边界测试、随机性质检查、icontract 契约与 CrossHair 检查 | 测试记录、契约检查结果、覆盖率报告 |
| 历史修复与性能 | 对照修复前后行为，比较流式消费和整体物化 | 两项历史缺陷复现、耗时与内存实验 |

## 主要结果

- Git 历史包含 **2,532 次提交、175 个邮箱作者身份**，贡献最多的作者身份占提交总数的 **59.40%**。
- 社区样本包含 **115 个 Issue 和 285 个 PR**；已关闭 Issue 的关闭时长中位数为 **2.90 天**。
- AST 分析识别出 **280 个函数定义**，动态实验记录了分组、滑动窗口及预读缓存的运行过程。
- **777 项行为检查全部通过**，工程测试包含 **28 项 unittest 用例**。
- 复现上游历史修复 [PR #1322](https://github.com/more-itertools/more-itertools/pull/1322) 与 [PR #1269](https://github.com/more-itertools/more-itertools/pull/1269)，分别展示切片过度消费输入和零长度缓存下预读丢失元素的问题。
- 在 100,000 个元素的分组求和实验中，流式方案的 Python 分配峰值约为 **11.36 KiB**，整体物化方案约为 **3,948.70 KiB**。

完整分析与实验设置见课程报告。

## 报告与实验资料

- [课程报告（PDF）](submission/more-itertools开源项目演化与质量分析-课程报告.pdf)
- [课程报告（Word）](submission/more-itertools开源项目演化与质量分析-课程报告.docx)
- [HTML 分析报告](reports/final_report.html)（下载后用浏览器打开）
- [研究过程 Notebook](notebooks/研究过程.ipynb)
- [统计与实验摘要](reports/summary.json)
- [工程覆盖率数据](reports/coverage/coverage.json)与[目标库覆盖率数据](reports/target_coverage/coverage.json)
- [数据字典](docs/数据字典.md)

## 运行方法

环境：**Python 3.11、Git、Windows PowerShell**。

```powershell
git clone https://github.com/swb33/more-itertools-course-analysis.git
cd more-itertools-course-analysis

# 安装项目依赖
.\bootstrap.ps1

# 使用仓库内保存的数据完成分析、实验、测试和报告生成
.\run.ps1
```

首次安装依赖需要网络。后续运行默认读取本地缓存，目标源码通过仓库内的 Git bundle 恢复。

也可按环节运行：

```powershell
# 完整离线分析
.\.venv\Scripts\python.exe run.py run --offline

# 工程测试与覆盖率
.\.venv\Scripts\python.exe run.py test

# 根据现有结果重新生成 HTML 报告
.\.venv\Scripts\python.exe run.py report

# 在线更新社区数据
.\run.ps1 -Online -Refresh
```

在线采集可通过进程环境变量 `GITHUB_TOKEN` 使用 GitHub 令牌。更新数据后，统计结果会随新快照变化。

## 项目结构

```text
osslab/
  collect.py          Git 历史与 GitHub 数据采集
  store.py            SQLite、CSV 与 coddpiece 查询
  analyze.py          演化统计与 AST 分析
  experiments.py      行为测试、动态追踪、历史复现与性能实验
  contracts.py        函数契约
  plots.py            图表生成
  report.py           HTML 报告生成
  cli.py              分析流程入口
data/                 原始缓存、SQLite 和 CSV
reports/              分析结果、图表、日志与覆盖率报告
submission/           课程报告
notebooks/            研究过程 Notebook
tests/                工程测试
upstream/             目标源码 Git bundle 与许可证
evidence/             参考资料索引与历史修复补丁
docs/                 选题说明、数据字典与复现资料
vendor/               lolviz wheel 与许可证
config.json           源码版本、采样参数与随机种子
requirements.txt      依赖版本
```

## 数据与实验设置

研究源码固定为提交 `08dca284ba5446a026afdc34067b658f9da989eb`，Git 历史覆盖 2012 年 4 月至 2026 年 10 月。社区数据采集于 **2026 年 11 月 1 日**，按创建时间倒序取 4 页、每页 100 条，再分离 Issue 和 PR。关闭时长按各类条目中已关闭的样本计算。

行为检查使用边界矩阵和固定种子 `20261101` 的随机性质检查。性能实验各组合计时 5 次，取中位数，并单独记录 `tracemalloc` 测得的 Python 分配峰值。原始数据与关键结果的文件哈希保存在 [溯源清单](reports/provenance_manifest.json) 中。

## 许可证与工具使用

本项目代码采用 [MIT 许可证](LICENSE)，more-itertools 和 lolviz 的许可证随对应资料保留。项目使用 AI 辅助代码编写与报告整理。
