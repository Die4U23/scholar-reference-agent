# scholar-reference-agent

上海交通大学自然语言处理课程四人项目。系统将从指定授课老师的发表记录中选择代表作，检索后来引用这些论文的文献，从正文核查明确正面评价、方法采用、资源复用和后续扩展，并记录重要引用者的身份依据。

## 项目资料

- [作业原文](docs/自然语言处理_作业三_学者引用调研智能体.pdf)
- [参考网站调研](docs/source-research.md)
- [项目规划、模块接口与四人分工](docs/project-plan.md)
- [模块交接接口 v1.0](docs/interface-v1.md)
- [吴小宝老师的代表作与全文联调样本](docs/teacher-1-selection.md)

## 快速开始

在仓库根目录使用 Python 3.11 或更新版本。初始化版本仅依赖 Python 标准库。

```powershell
python -m scholar_reference_agent --help
python -m scholar_reference_agent validate-config examples/survey.example.json
python -m scholar_reference_agent validate-config examples/survey.xiaobao-wu.json
```

`validate-config` 校验输入文件的结构、时间窗口和调用预算。`survey.example.json` 是通用模板，`survey.xiaobao-wu.json` 是首轮真实调研输入。当前仓库提供命令行入口和配置校验，检索、正文核查与报告生成在后续迭代实现。

| 路径 | 用途 |
| --- | --- |
| `scholar_reference_agent/` | 命令行入口与配置读取 |
| `examples/survey.example.json` | 调研输入和预算示例 |
| `docs/` | 作业原文、调研与开发计划 |

接入服务时可参照 `.env.example` 配置进程环境变量。真实密钥保存在本地。首次真实运行的提交材料应包含脱敏输入、原始报告、证据、过程记录和覆盖统计。
