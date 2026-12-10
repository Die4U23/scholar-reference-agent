# B 组交接 · 真实候选

## 当前交接 · 双源检索

使用运行编号 `a-dual-source-20261210-v1`。2026-12-10 以匿名 OpenAlex 为主，按代表作从 Semantic Scholar 各补查首批 30 条。合并、筛时和排序后，FASTopic 与 AntiLeakBench 各交接 20 篇，合计 40 篇。两次补查均成功，整次运行使用 11 次请求。

| 文件 | 用途 |
| --- | --- |
| [candidates.json](../examples/handoff/a-dual-source-20261210-v1/candidates.json) | 当前候选队列。按代表作分组，使用新版 `priority`。 |
| [works.json](../examples/handoff/a-dual-source-20261210-v1/works.json) | 两篇代表作的标识、公开版本及筛选依据。 |
| [input.json](../examples/handoff/a-dual-source-20261210-v1/input.json) | 本次输入快照，含每篇最多尝试 8 篇全文的配置。 |
| [process.json](../examples/handoff/a-dual-source-20261210-v1/process.json) | 补查状态、按来源计数、去重数、排除数与剩余预算。 |

| 代表作 | OpenAlex 记录 | Semantic Scholar 首批 | 跨库归并后 | 时间等规则排除 | 仅 Semantic Scholar 入选 |
| --- | ---: | ---: | ---: | ---: | ---: |
| FASTopic | 113 | 30 | 112 | 2 | 1 |
| AntiLeakBench | 71 | 30 | 73 | 1 | 1 |

- **FASTopic 第 1 条是 MonoTM**。其 §5.2 将 FASTopic 用于基线对比。 [公开正文](https://arxiv.org/html/2609.09575v1#S5.SS2.SSS0.Px2)
- **AntiLeakBench 第 1 条是 OracleProto**。其引言引用了 AntiLeakBench，引用用途可从正文进一步核对。 [公开正文](https://arxiv.org/html/2605.03762v2#S1)

候选优先看开放全文、题名相关度和时间确定性，同档优先留出有主题关联的补查增量。Semantic Scholar 没给 PDF 链接时，检索可按 arXiv ID 补上可尝试的预印本入口。B 组继续按每篇前 8 条的预算核查。若已处理首轮队列，可按论文对和实际版本 URL 对照已有证据。新一轮的输出应使用新版 `run_id`，旧运行记录可回查原快照。

## 历史快照 · 首次 OpenAlex 运行

运行编号为 `a-openalex-20261210-v1`。2026-12-10 使用现有吴小宝老师调研配置，匿名调用 OpenAlex 7 次，按接口 v1.0 输出两篇代表作及各 20 条后续施引候选。FASTopic 优先联调，AntiLeakBench 用于检验预印本归并。代表作身份和首次公开日期来自已人工核验并记录来源的清单。

### 交接文件

| 文件 | B 组用法 |
| --- | --- |
| [works.json](../examples/handoff/a-openalex-20261210-v1/works.json) | 代表作记录。取 `paper.work_id`、`paper.ids`、题名和作者来匹配施引论文中的参考文献。 |
| [candidates.json](../examples/handoff/a-openalex-20261210-v1/candidates.json) | 真实候选队列。按 `target_work_id` 分组，用 `priority` 决定尝试顺序。全文入口在 `citing_paper.versions`。 |
| [input.json](../examples/handoff/a-openalex-20261210-v1/input.json) | 本次配置快照。每篇代表作最多尝试 8 篇全文。 |
| [process.json](../examples/handoff/a-openalex-20261210-v1/process.json) | A 组检索事件、候选计数和剩余预算，供 D 组汇总。 |

### 正文定位顺序

1. 先处理 FASTopic，按候选优先级尝试前 8 篇。优先读取 `versions` 中的正式 PDF，遇到不可获取的入口可尝试同一论文的其他开放版本。
2. 在 `contexts.json` 中沿用本次 `run_id`，按 `(target_work_id, citing_paper.work_id)` 逐对输出。记录实际读取的版本、原文短引、标记和位置。超出全文预算的候选记为 `not_checked_budget`。 [接口 v1.0 的正文状态](interface-v1.md#b--正文状态和引用定位)
3. 对 AntiLeakBench 同时匹配正式 DOI `10.18653/v1/2025.acl-long.901` 和 arXiv `2412.13670`。第 13 条 RuleArena 的时间关系保留为 `uncertain`，需要对照实际阅读版本与参考文献。

以下候选来自本次队列，便于验证解析器。

| 目标 | 队列位置 | 样本 |
| --- | --- | --- |
| FASTopic | 1 | *LLM-Guided Semantic-Aware Clustering for Topic Modeling*。可用其正式 PDF 验证首条候选的下载与解析入口。 [ACL 正式 PDF](https://aclanthology.org/2025.acl-long.902.pdf) |
| FASTopic | 5 | *Neural Topic Modeling via Contextual and Graph Information Fusion*。可用 FASTopic 的正文提及和实验比较验证定位。 [EMNLP 正式 PDF](https://aclanthology.org/2025.emnlp-main.670.pdf) |
| AntiLeakBench | 1 | *Benchmarking Large Language Models Under Data Contamination: A Survey from Static to Dynamic Evaluation*。正式 PDF 第 7 页 §4.4.1 使用带连字符的 `AntiLeak-Bench`。 [EMNLP 正式 PDF](https://aclanthology.org/2025.emnlp-main.511.pdf#page=7) |

三份样本的正式入口已抽查并返回 PDF 文件头。其余入口来自 OpenAlex，实际全文可用性由 B 组运行确认。

### 覆盖与筛选

| 代表作 | 收到图谱记录 | 归并后 | 排除 | 交接给 B 组 | 含 PDF 入口 |
| --- | ---: | ---: | ---: | ---: | ---: |
| FASTopic | 113 | 111 | 2 | 20 | 20 |
| AntiLeakBench | 71 | 70 | 1 | 20 | 20 |

先归并 DOI、arXiv ID 和 OpenAlex ID，必要时用规范化题名和完整作者序列归并无冲突记录。候选排序优先开放 PDF、题名相关度和时间明确度，同档保留 OpenAlex 的被引排序。只有题名匹配线索的候选也可能是背景引用，是否采纳需要定位正文。时间按原配置结束于 2026-12-05，图谱响应抓取于 2026-12-10。首轮只运行 OpenAlex 的图谱检索，配置里的 Semantic Scholar 与 arXiv 仍可用于后续补查。

用 [原输入配置](../examples/survey.xiaobao-wu.json) 与 [已核验代表作清单](../examples/xiaobao-wu-seed-evidence.json) 复跑。运行结果会随 API 更新，以上四个 JSON 是本次运行的固定快照。
