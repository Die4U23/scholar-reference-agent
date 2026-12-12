# scholar-reference-agent

上海交通大学自然语言处理课程四人项目。系统将从指定授课老师的发表记录中选择代表作，检索后来引用这些论文的文献，从正文核查明确正面评价、方法采用、资源复用和后续扩展，并记录重要引用者的身份依据。

## 项目资料

- [作业原文](docs/自然语言处理_作业三_学者引用调研智能体.pdf)
- [参考网站调研](docs/source-research.md)
- [项目规划、模块接口与四人分工](docs/project-plan.md)
- [模块交接接口 v1.0](docs/interface-v1.md)
- [吴小宝老师的代表作与全文联调样本](docs/teacher-1-selection.md)
- [A 组首轮检索与 B 组交接](docs/group-b-handoff.md)

## 快速开始

在仓库根目录使用 Python 3.11 或更新版本。学术检索仅依赖 Python 标准库；全文定位额外使用 requests、pypdf、beautifulsoup4 和 tenacity。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m scholar_reference_agent --help
python -m scholar_reference_agent validate-config examples/survey.example.json
python -m scholar_reference_agent validate-config examples/survey.xiaobao-wu.json
```

`validate-config` 校验输入文件的结构、时间窗口和调用预算。`survey.example.json` 是通用模板，`survey.xiaobao-wu.json` 是首轮真实调研输入。

运行以下命令可对两篇已核验代表作做后续施引检索。OpenAlex 为主来源，若 `scope.sources` 含 `semantic_scholar`，则匿名补查各代表作的首批结果。补查失败时保留主检索结果并记录原因。每次复跑使用新的输出目录。

```powershell
python -m scholar_reference_agent retrieve examples/survey.xiaobao-wu.json --seed-evidence examples/xiaobao-wu-seed-evidence.json --output runs/a-dual-source-rerun
```

命令生成 `works.json`、`candidates.json`、`process.json` 和 `input.json`。正文定位与引用判断由后续模块读取这些产物。

B 组可直接使用 A 的交接文件下载全文、缓存公开版本并定位引用。`--max-per-work` 对应每篇代表作的全文核查预算，超出预算的论文对记为 `not_checked_budget`。

```powershell
python -m scholar_reference_agent locate --works examples/handoff/a-dual-source-20261210-v1/works.json --candidates examples/handoff/a-dual-source-20261210-v1/candidates.json --out runs/b-fulltext-rerun/contexts.json --max-per-work 8
```

输出包含实际阅读版本、正文短引、引用标记、参考文献条目和页码或小节位置。下载缓存保存在 `.cache/fulltext/`，不会提交到仓库。

使用 `--discover` 可自动核对同名作者并筛选代表作。它读取已核验清单中的发表页面和身份线索，再用公开发表列表复核图谱结果。清单中的已核验论文可补足图谱缺失的作者 ID 或公开日期。

```powershell
python -m scholar_reference_agent retrieve examples/survey.xiaobao-wu.json --seed-evidence examples/xiaobao-wu-seed-evidence.json --discover --output runs/a-discovery-rerun
python -m unittest discover -s tests -v
```

[A 组自动筛选验收](docs/project-plan.md#a-组自动筛选验收)记录真实运行、候选筛选规则和产物。

| 路径 | 用途 |
| --- | --- |
| `scholar_reference_agent/` | 命令行入口、配置读取、双源施引检索与全文定位 |
| `examples/survey.example.json` | 调研输入和预算示例 |
| `docs/` | 作业原文、调研与开发计划 |

接入服务时可参照 `.env.example` 配置进程环境变量。真实密钥保存在本地。首次真实运行的提交材料应包含脱敏输入、原始报告、证据、过程记录和覆盖统计。
