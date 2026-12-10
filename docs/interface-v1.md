# 模块交接接口 v1.0

定稿日期为 2026-12-05。首轮以吴小宝老师的 FASTopic 联调，第二篇为 AntiLeakBench。组员可按下面的文件、字段和状态独立开发。真实论文标识与全文入口见[代表作筛选记录](teacher-1-selection.md)，首轮输入见[吴小宝老师调研配置](../examples/survey.xiaobao-wu.json)。

## 各组员读写哪些文件

| 组员 | 读取 | 交付 |
| --- | --- | --- |
| A · 学术检索 | `input.json` | `works.json` 和 `candidates.json`，带消歧及版本归并依据 |
| B · 全文定位 | `works.json` 和 `candidates.json` | `contexts.json`，逐对记录匹配结果，保留公开版本和正文定位 |
| C · 证据决策 | `works.json`、`candidates.json` 和 `contexts.json` | `evidence.json`，以及结构化决策事件交给 D 汇总 |
| D · 集成与报告 | 输入、A/B/C 的输出及所有模块的结构化事件 | `process.json`、`coverage.json` 和 `report.html`，归档原始运行目录 |

每次运行落到 `runs/<run_id>/`。入口配置可沿用当前示例，归档时输入快照加上 `schema_version` 和 `run_id`。各 JSON 输出文件使用 UTF-8，顶层为 `{"schema_version":"1.0","run_id":"…","items":[]}`。标注为可空的字段在缺值时填 `null`；数组字段无条目时填 `[]`。日期采用 `YYYY-MM-DD`，仅知年份时通过年份字段保留，事件时间使用带时区的 ISO 8601。示例使用 Z 表示 UTC。

## 标识和共用对象

- `work_id` 为运行内的论文标识。依次优先用正式版本 DOI（`doi:<小写 DOI>`）、去掉 `vN` 后缀的 arXiv ID（`arxiv:<id>`）、OpenAlex（`openalex:W…`）、Semantic Scholar（`s2:<paperId>`）。首次归并后在本次运行中固定，把后续发现的 ID 加进 `ids`。`target_work_id` 表示被调研代表作，`citing_work_id` 表示后续施引论文。两个字段组成论文对的联合键。一对可以包含多段正文，按一次独立支持计数。
- `SourceRef` 对象包含 `provider`（来源名称）、`url`（可回查链接）和 `retrieved_at`（查询时间）。
- `Author` 对象包含 `name`、`affiliations`（原文署名机构字符串数组）、`ids`（由 `orcid`、`openalex`、`s2` 等实际已知 ID 组成的对象）。
- `Version` 对象包含 `version_id`（论文对内唯一）、`kind`（`published`、`preprint`、`accepted_manuscript` 或 `unknown`）、`url`（公开正文入口）和 `format`（`html`、`pdf` 或 `unknown`）。
- `Paper` 对象包含 `work_id`、`title`、`ids`（已核对的 `doi`、`arxiv`、`openalex`、`s2` 等 ID 对象）、`authors`（`Author[]`）、`publication_year`（整数或空）、`first_public_date`（最早已知公开日期或空）、`versions`（`Version[]`）和 `sources`（`SourceRef[]`）。版本号进入 `version_id`，论文 ID 归并后保持稳定。

首次检索产物见 [B 组交接记录与真实样本](group-b-handoff.md)。当同一论文归并出多个同类 ID 时，主 ID 留在原字段，其余记录在同名的 `*_aliases` 字符串数组中。

## A · 代表作与后续施引检索

输入沿用 `scholar`、`scope` 和可选 `focus`。本版新增可选 `seed_works`，由按联调优先级排列的论文标识构成，可为空。A 根据老师身份与发表记录核验这些起点，并记录筛选理由。配置中的时间区间含首尾；施引时间与最早公开日期比较。日期不确定的候选可保留，需将时间关系标为 `uncertain` 并给出原因。

`seed_works` 为空或命令指定 `--discover` 时，检索先核对同名作者与教师发表记录，再筛选代表作。过程记录新增 `resolve_author` 和 `representatives_selected` 事件，记录作者候选数、已审查发表记录数及入选数。自动模式与指定种子模式使用相同的候选文件接口。

| 文件 | 字段 | 用途 |
| --- | --- | --- |
| `works.json` | `paper`、`contributions: string[]`、`selection_reason: string`、`identity_sources: SourceRef[]`、`identity_reason: string` | 每项一篇代表作，按调研顺序排列。 |
| `candidates.json` | `target_work_id`、`citing_paper: Paper`、`citation_sources: SourceRef[]`、`chronology: string`、`priority: int`、`selection_reason: string` | 每项一个去重后的论文对，`citing_paper.work_id` 即其他文件的 `citing_work_id`。时间关系为 `after_target`、`uncertain` 或 `before_target`，同一代表作的排序从 1 开始。已证实早于目标公开的记录计入过程排除数。 |

A 同时发出按代表作汇总的检索完成事件。事件 `metrics` 包含 `retrieved_count`（合并前的图谱记录数）、`unique_count`（跨来源去重后的论文对数）和 `excluded_count`（去重后因时间、筛选规则等排除的对数）。未纳入候选上限的论文对保留在 `unique_count`，因此 D 可以据此说明筛选覆盖。

双源检索另发出 `semantic_scholar_supplement` 事件，记录首批响应、查询地址和可用的下一页偏移量。检索完成事件可附分来源记录数、仅 Semantic Scholar 找到的去重数和入选数。两库命中的同一论文只占一个候选位置，`citation_sources` 保留两边的查询出处。

## B · 正文状态和引用定位

`contexts.json` 按论文对输出。每项包含 `target_work_id`、`citing_work_id`、`status`、`versions: Version[]`、`fragments: Fragment[]` 和 `detail: string`。候选逐对有状态，调用预算之外的记录使用 `not_checked_budget`。

| `status` | 含义 |
| --- | --- |
| `located` | 已取得可读正文，至少有一段正文经过文中标记与目标参考文献匹配。 |
| `full_text_unavailable` | 当前可查的公开版本均未取得正文。 |
| `parse_failed` | 已取得文件，解析失败或得到的正文不可用。 |
| `citation_not_located` | 正文可读，当前流程未定位到可确认的引用位置。 |
| `not_checked_budget` | 因预算尚未尝试全文核查。 |

每段 `Fragment` 包含 `fragment_id`（本次运行唯一）、`version_id`、`quote`（原文短引）、`citation_marker`（原文引用标记或已核对的正文名称）、`matched_reference`（对应参考文献条目）、`locator` 和 `context`（用于分类的邻近原文）。`locator` 包含可空的 `page`、`section`、`paragraph`，至少提供一项。PDF 的 `page` 为该版本从 1 开始的物理页序，HTML 的 `paragraph` 为该章节内从 1 开始的段落号。成功定位时短引必填，`version_id` 须存在于本条 `versions`。已下载供解析的版本均记录。补查新版本或扩读后，保留被证据引用的 `fragment_id` 和版本关联。

## C · 引用结论与补查

`evidence.json` 每个候选论文对恰好一项。字段包括 `evidence_id`（本次运行稳定，如 `E001`）、`target_work_id`、`citing_work_id`、`context_status`（对应最终正文状态）、`fragment_ids: string[]`、`decision`、`labels: string[]`、`assessment: string` 和 `author_checks: AuthorCheck[]`。

- `decision` 取 `included`、`filtered` 或 `unknown`。位置未找到、全文缺失、解析失败与预算未核查进入 `unknown`。只有 `located` 才能给出 `included` 或 `filtered`，并至少引用一段正文。纳入的结论须具备明确正评、方法采用、资源复用或已完成的扩展之一。
- `labels` 可多选 `explicit_praise`、`method_adoption`、`resource_reuse`、`extension`、`baseline_comparison`、`background_mention`、`criticism`。单纯对比基线属于 `baseline_comparison`；若同篇还有可支持正评或采用的原文，可同时附标签与证据。用途未知且无可靠定性时填 `[]`。
- `AuthorCheck` 含 `author_name`、`author_ids`（与候选署名匹配的已知 ID 对象）、`status`（`verified`、`unverified` 或 `ambiguous`）、`distinction`（头衔、荣誉或身份说明，可空）、`sources: SourceRef[]` 和 `reason`。已确认的头衔须有公开来源。学者署名说明参与了论文，引用判断归于论文或研究团队。

## D · 过程、预算与报告

`process.json` 的每项包含 `event_id`、`timestamp`、`stage`（`search`、`full_text`、`assessment` 或 `report`）、可空的 `target_work_id` 和 `citing_work_id`、`action`、`trigger`、`outcome`、`detail`、`artifact_refs: string[]`、`metrics`（可空）和 `budget_remaining`。`artifact_refs` 使用 `文件名#记录 ID` 形式。典型动作包括 `retrieval_finished`、`resolve_author`、`fetch_alternate_version`、`expand_context`、`revise_filter` 和 `stop`。结果为 `ok`、`failed`、`skipped` 或 `stopped`。预算对象包含 `requests` 与 `model_calls`，值均为剩余次数。总计数由 D 维护，外部重试计入预算，缓存命中在事件中注明。

`coverage.json` 的每项按 `target_work_id` 汇总以下非负整数。总体结果需要时由报告展示，并注明单位为论文对。

| 字段 | 计算口径 |
| --- | --- |
| `retrieved_count`、`unique_count`、`excluded_count` | 来自 A 的检索完成事件。 |
| `candidate_count` | `candidates.json` 中实际进入核查队列的论文对数。 |
| `full_text_attempted_count` | 正文状态不为 `not_checked_budget` 的论文对数。 |
| `full_text_obtained_count` | 正文状态为 `located`、`citation_not_located` 或 `parse_failed` 的论文对数。 |
| `citation_located_count` | 正文状态为 `located` 的论文对数。 |
| `included_count`、`filtered_count`、`unknown_count` | 分别按最终 `decision` 计数，三项之和等于 `candidate_count`。 |

集成检查至少覆盖主外键是否匹配、ID 是否重复、短引能否回查、统计分母是否一致，以及每条报告实质性判断是否指向存在的 `evidence_id`。人工修正单独留档并指向原始证据。

## 最小联调示例

以下是模拟记录，用来测试确有图谱引文、全文下载失败、换版后仍未知这一分支。

```json
{
  "schema_version": "1.0",
  "run_id": "interface-demo",
  "items": [
    {
      "target_work_id": "doi:10.52202/079017-2683",
      "citing_work_id": "openalex:W000000000",
      "status": "full_text_unavailable",
      "versions": [],
      "fragments": [],
      "detail": "模拟记录。两种公开版本均未取得。"
    }
  ]
}
```

同一模拟论文对在 `evidence.json` 的对应记录如下。

```json
{
  "schema_version": "1.0",
  "run_id": "interface-demo",
  "items": [
    {
      "evidence_id": "E001",
      "target_work_id": "doi:10.52202/079017-2683",
      "citing_work_id": "openalex:W000000000",
      "context_status": "full_text_unavailable",
      "fragment_ids": [],
      "decision": "unknown",
      "labels": [],
      "assessment": "模拟记录。未取得全文，用途待核实。",
      "author_checks": []
    }
  ]
}
```
