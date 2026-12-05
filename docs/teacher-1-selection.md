# 吴小宝老师 · 代表作筛选

## 身份与本地快照

老师 1 是上海交通大学计算机学院吴小宝（Xiaobao Wu）老师。学院教师名录与个人主页互相印证，两处均列出 FASTopic 和 AntiLeakBench。早期论文署名的南洋理工大学等机构与其公开履历一致，消歧时保留论文发表时的机构信息。 [交大教师名录](https://www.cs.sjtu.edu.cn/jiaoshiml/wuxiaobao.html) · [个人主页](https://bobxwu.github.io/) · [完整发表列表](https://bobxwu.github.io/publications/)

2026-12-05 下载到本地的 `.cache/teacher-1-homepage/` 包含主页、履历、论文列表、新闻、学术服务和招生六个页面，以及链接到的同站静态资源。共保存 46 个文件，另两项旧图标字体资源返回 404。外站链接保留指向原站。目录中的 `manifest.json` 记录抓取时间、网址、文件路径和 SHA-256。网页归入本地缓存，仓库中共享本筛选记录和公开链接。

## 首轮代表作

按四项条件筛选：吴老师的一作论文、代表方向和贡献明确、有正式发表记录及公开全文、已有可回查的后续引用线索。首轮取一篇主题建模方法和一篇大模型评测方法，便于核查不同类型的引用。

| 顺序 | 代表作 | 入选依据与归并标识 |
| --- | --- | --- |
| 1 · 首篇联调 | **FASTopic**（NeurIPS 2024） | 以预训练文本表示为基础，通过语义关系重构和嵌入传输计划学习主题。已有公开施引论文把它作为基线、讨论效果和局限，适合验证上下文定位与分类。正式 DOI `10.52202/079017-2683`，arXiv `2405.17978`，OpenAlex `W4415796369`，最早公开于 2024-05-28。 [NeurIPS 正式论文](https://proceedings.neurips.cc/paper_files/paper/2024/hash/998f8d8ff2697da2eae5f87143668754-Abstract-Conference.html) · [预印本版本记录](https://arxiv.org/abs/2405.17978) |
| 2 · 第二篇调研 | **AntiLeakBench**（ACL 2025） | 自动构造和更新基于新知识的评测样本，用于缓解 LLM 基准的数据污染。获 ACL Senior Area Chair Highlights Award。部分施引论文用带连字符的 `AntiLeak-Bench` 并指向 2024 预印本，适合检验别名和版本归并。正式 DOI `10.18653/v1/2025.acl-long.901`，arXiv `2412.13670`，OpenAlex `W4412944919`，最早公开于 2024-12-18。 [ACL 正式论文](https://aclanthology.org/2025.acl-long.901/) · [预印本版本记录](https://arxiv.org/abs/2412.13670) · [交大教师名录](https://www.cs.sjtu.edu.cn/jiaoshiml/wuxiaobao.html) |
| 备用 | **AKEW**（EMNLP 2024） | 知识编辑评测一作论文。后续研究报告构造扩展数据集 AKEW-Loc (CF)，可用于测试扩展判定。首轮先覆盖主题建模和数据污染评测，若后者的实质性证据覆盖不足，再启用 AKEW。 [EMNLP 正式论文](https://aclanthology.org/2024.emnlp-main.843/) · [后续研究](https://aclanthology.org/2025.ijcnlp-long.74/) |

同一日期向 OpenAlex 查询得到 FASTopic 和 AntiLeakBench 的 `cited_by_count` 分别为 114 和 72。查询带开放获取筛选的施引记录分别返回 83 条和 65 条。以上是图谱快照，尚未经过本项目的日期核查、版本归并或全文筛选。FASTopic 的首位作者在该图谱响应中缺作者 ID，此处结合正式论文署名和教师名录核验身份。 [FASTopic 图谱查询](https://api.openalex.org/works/W4415796369) · [AntiLeakBench 图谱查询](https://api.openalex.org/works/W4412944919)

## 可直接交接的全文定位样本

| 目标 | 施引论文及正文位置 | 联调要核查的问题 |
| --- | --- | --- |
| FASTopic | *S3 - Semantic Signal Separation*，正式 PDF 第 5 页 §4.3 和第 7 页 §6.1。 [论文页](https://aclanthology.org/2025.acl-long.32/) · [正式 PDF](https://aclanthology.org/2025.acl-long.32.pdf) | §4.3 将它列为实验基线，§6.1 评价主题信息量和噪声，并指出偶尔合并语义不同主题。检验系统能否从基线段扩读至评价段，保留定性结论的条件。 |
| FASTopic | *Exploiting topic analysis models to explore psychological dimensions in social media data*，网页正文的 Related work 与 Topic analysis 两节。 [期刊正文](https://www.nature.com/articles/s41598-026-36339-y) | 相关工作介绍了 FASTopic，实验使用 LDA、BERTopic 和 TopClus。可检验系统是否把技术介绍误判成方法采用。 |
| AntiLeakBench | *Benchmarking Large Language Models Under Data Contamination: A Survey from Static to Dynamic Evaluation*，正式 PDF 第 7 页 §4.4.1。 [论文页](https://aclanthology.org/2025.emnlp-main.511/) · [正式 PDF](https://aclanthology.org/2025.emnlp-main.511.pdf#page=7) | 综述在时间截断类基准中讨论其生成问题的机制。核查系统能否识别带连字符的名称，并区分机制介绍与实际使用。 |
| AntiLeakBench | *MRAG: A Modular Retrieval Framework for Time-Sensitive Question Answering*，正式 PDF 第 9 页 Limitations。 [论文页](https://aclanthology.org/2025.findings-emnlp.167/) · [正式 PDF](https://aclanthology.org/2025.findings-emnlp.167.pdf#page=9) | 论文提出未来可以引入其中的问题，参考文献指向 2024 预印本。用于检查预印本归并及是否会把未来设想误判为已复用。 |

上述正文由人工抽查，用于确定可行性和给各模块提供起点。正式运行仍须独立检索、回查原文并留存过程记录。
