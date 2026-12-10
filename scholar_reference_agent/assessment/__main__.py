"""Standalone C entry point. D can instead import assess_run and consume its three envelopes."""

import argparse
import json
import os
from pathlib import Path

from . import Budget, assess_run
from .contexts import JsonContexts, read_document
from .models import OfflineModel, OpenAICompatibleModel


def main():
    parser = argparse.ArgumentParser(description="核查 B 的引用片段，导出 C 的证据和决策事件。")
    parser.add_argument("contexts", type=Path)
    parser.add_argument("--expansions", type=Path, help="人工核对的可扩读章节池")
    parser.add_argument("--passages", type=Path, help="独立按 PDF 页和章节抄录的原文 TSV")
    parser.add_argument("--works", type=Path)
    parser.add_argument("--candidates", type=Path)
    parser.add_argument("--output", type=Path, required=True, help="新的独立输出目录")
    parser.add_argument("--model-calls", type=int, required=True)
    parser.add_argument("--requests", type=int, default=0, help="D 交接的剩余数据请求预算")
    parser.add_argument("--max-expansions", type=int, default=1)
    parser.add_argument("--model", help="启用在线模型；省略时使用离线样本适配器")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("请选择新的输出目录，以便保留原始运行记录。")
    source = JsonContexts.load(args.contexts, args.expansions, passages=args.passages)
    if args.model:
        model = OpenAICompatibleModel(os.environ["OPENAI_BASE_URL"], args.model,
                                      os.environ["OPENAI_API_KEY"])
    else:
        model = OfflineModel()
    run = assess_run(source, model, Budget(args.requests, args.model_calls),
                     max_expansions=args.max_expansions,
                     works=read_document(args.works) if args.works else None,
                     candidates=read_document(args.candidates) if args.candidates else None)
    args.output.mkdir(parents=True)
    for name, doc in (("evidence.json", run.evidence), ("assessment-events.json", run.events),
                      ("contexts.json", run.contexts)):
        (args.output / name).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(f"已导出 {len(run.evidence['items'])} 个论文对的判定：{args.output}")
    failures = sum(e["outcome"] == "failed" for e in run.events["items"])
    if failures:
        print(f"事件账本记录了 {failures} 次失败，原因见 assessment-events.json。")


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        raise SystemExit(f"模块 C 核查失败：{exc}") from exc
