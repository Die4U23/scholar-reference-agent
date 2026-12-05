# 参考网站调研

核对日期为 2026 年 12 月 5 日。覆盖作业列出的八项资料，访问条件来自官方仓库和文档。团队运行环境中的实测配额以各服务响应和所使用的账户为准。

| 参考资料 | 核对结果 | 本项目用法 |
| --- | --- | --- |
| [PaperQA2](https://github.com/Future-House/paper-qa) | 支持从本地论文文件构建全文索引，检索与回答附引文，PDF 读取器可提供页码。运行完整流程需要配置模型。 | 借鉴正文片段与来源随检索结果传递的设计。初版按引用标记与参考文献条目定位上下文。 |
| [OpenScholar](https://github.com/AkariAsai/OpenScholar) | 官方实现提供离线及在线检索、重排、自反馈生成和事后引文归因，还提供 ScholarQABench 评测入口。 | 借鉴事后核对每个结论的引文归因。报告中的证据编号由程序校验。 |
| [STORM](https://github.com/stanford-oval/storm) | 分阶段开展资料调查、提纲规划和引文文章生成，调查阶段能根据已有来源继续追问。 | 将追问限定为本作业的证据缺口，例如同名、全文缺失、引用语境含糊和身份未核验。记录触发原因与结果。 |
| [SciCite](https://github.com/allenai/scicite) | 含背景、方法、结果对比三类引用意图与原文语境。数据采用 JSONL，包含施引和被引论文标识。 | 参考标签与样例设计评测。团队现场样本额外标记明确正评、方法采用、资源复用、扩展、负面讨论，以及因材料不足而未核实的情况。 |
| [Semantic Scholar Academic Graph](https://api.semanticscholar.org/api-docs/graph) | 提供作者、论文与后续被引查询。可从论文 ID 或 DOI 查论文并沿 `/paper/{paper_id}/citations` 找施引论文，按需请求作者与开放 PDF 等字段。 | 补充 OpenAlex 的候选和开放全文链接，合并时保留各自的出处。 |
| [OpenAlex API](https://help.openalex.org/api/) | 可按姓名找作者、按作者 ID 列发表记录、按 `referenced_works:<work_id>`（也接受 `cites`）查后续施引文献。作品记录可提供开放获取位置。 | 作为学术图谱主源。作者身份仍要结合主页、ORCID、机构和发表记录交叉确认。 |
| [GROBID](https://grobid.readthedocs.io/en/latest/) | `processFulltextDocument` 可将论文 PDF 转成 TEI，提取正文、参考文献和文内指向。可请求引用标记或段落的页面坐标，取决于解析结果。 | 对公开 HTML 中无法定位的论文使用本地 GROBID。将文中引用标记链接到目标参考文献，再提取原段落和位置。 |
| [arXiv API](https://info.arxiv.org/help/api/user-manual.html) | `export.arxiv.org/api/query` 返回 Atom 元数据、版本和链接，可按 ID 或标题查公开预印本。 | 正式版本不可获得时查找预印本，用 DOI 或题名、作者和发表线索核对版本关系，记录实际读到的版本。 |

## 接口权限与调用限制

- **OpenAlex** 支持基本的无密钥调用，免费密钥将每日预算提高到无密钥的 10 倍。官方文档给出的普通流量上限为无密钥 10 请求/秒、免费密钥 30 请求/秒，特定查询另有限制。区分频率触发的 `429` 与每日预算耗尽，分别退避或结束该来源的查询。 [认证与限流](https://help.openalex.org/api/authentication/) · [筛选字段](https://help.openalex.org/api/filtering/)
- **Semantic Scholar** 部分端点要求密钥，官方公布的入门密钥速率为 1 请求/秒。首次联调时检查实际可访问的端点和响应，按页缓存并处理限流。 [API 权限与限流](https://webflow.semanticscholar.org/product/api)
- **arXiv** 的传统 API 要求单连接，两次请求至少间隔 3 秒。缓存查询结果并保存预印本版本号。 [API 使用条款](https://info.arxiv.org/help/api/tou.html#rate-limits)
- **GROBID** 初版计划自托管。Docker 文档建议完整正文解析分配 4 GB 内存。先在一篇带编号引用的公开 PDF 上核对指向和页码，再纳入整批运行。 [Docker 运行说明](https://grobid.readthedocs.io/en/latest/Grobid-docker/) · [页码与坐标](https://grobid.readthedocs.io/en/latest/Coordinates-in-PDF/)

图谱记录帮助定位候选。能否形成引用影响结论取决于所读版本中可回查的正文短引。Fellow、院士和获奖情况优先用授予机构名录或官方公告核验，机构主页可补充身份匹配。

## 初始化时的连通性抽查

| 服务 | 单次无密钥请求 | 观察结果 |
| --- | --- | --- |
| OpenAlex | `/works?filter=cites:W2741809807&per_page=1&select=id` | HTTP 200，返回包含 `results` 的 JSON。 |
| Semantic Scholar | `/graph/v1/paper/ARXIV:1706.03762/citations?limit=1&fields=title` | HTTP 200，返回含 `data` 和分页字段的 JSON。 |
| arXiv | `/api/query?id_list=1706.03762&max_results=1` | HTTP 200，返回包含论文条目的 Atom。 |

本次抽查覆盖公开示例的 API 连通性和响应结构。授课老师检索、连续请求下的配额和 GROBID 正文解析安排在首周联调。
