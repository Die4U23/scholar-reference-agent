"""Command-line entry point."""

import argparse
import json
import sys
from pathlib import Path

from . import fulltext
from .config import load_config
from .retrieval import collect


def main() -> int:
    parser = argparse.ArgumentParser(description="学者引用调研智能体")
    subcommands = parser.add_subparsers(dest="command", required=True)

    validate = subcommands.add_parser("validate-config", help="校验调研配置")
    validate.add_argument("config", type=Path, help="JSON 配置文件路径")
    retrieve = subcommands.add_parser("retrieve", help="匿名检索已核验代表作的后续施引文献")
    retrieve.add_argument("config", type=Path, help="JSON 配置文件路径")
    retrieve.add_argument("--seed-evidence", required=True, type=Path, help="代表作身份与公开日期核验清单")
    retrieve.add_argument("--discover", action="store_true", help="自动消歧与筛选代表作，输入快照不固定 seed_works")
    retrieve.add_argument("--output", required=True, type=Path, help="新的运行目录")

    locate = subcommands.add_parser("locate", help="下载施引论文全文并定位引用（组员 B）")
    locate.add_argument("--works", type=Path, required=True, help="works.json 路径")
    locate.add_argument("--candidates", type=Path, required=True, help="candidates.json 路径")
    locate.add_argument("--out", type=Path, required=True, help="输出 contexts.json 路径")
    locate.add_argument("--max-per-work", type=int, default=None, help="每篇代表作最多核查的论文对数")
    locate.add_argument("--max-fragments", type=int, default=8, help="每条论文对最多保留的短引数")

    args = parser.parse_args()

    if args.command == "validate-config":
        try:
            load_config(args.config)
        except (OSError, ValueError) as error:
            print(f"配置校验失败：{error}", file=sys.stderr)
            return 1
        print(f"配置校验通过：{args.config}")
        return 0

    if args.command == "retrieve":
        try:
            config = load_config(args.config)
            verified = json.loads(args.seed_evidence.read_text(encoding="utf-8-sig"))
            if args.discover:
                config["seed_works"] = []
            result = collect(config, verified, args.output)
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"学术检索失败：{error}", file=sys.stderr)
            return 1
        print(f"已保存 {result['works']} 篇代表作、{result['candidates']} 篇候选，使用 {result['requests']} 次请求：{args.output}")
        return 0

    if args.command == "locate":
        try:
            works = json.loads(args.works.read_text(encoding="utf-8-sig"))
            candidates = json.loads(args.candidates.read_text(encoding="utf-8-sig"))
            result = fulltext.locate_citations(
                works,
                candidates,
                max_per_work=args.max_per_work,
                max_fragments=args.max_fragments,
            )
        except (OSError, ValueError) as error:
            print(f"全文定位失败：{error}", file=sys.stderr)
            return 1

        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        counts: dict[str, int] = {}
        for item in result["items"]:
            counts[item["status"]] = counts.get(item["status"], 0) + 1
        summary = "，".join(f"{status} {count}" for status, count in sorted(counts.items()))
        print(f"已写出 {args.out}（{len(result['items'])} 对：{summary}）")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
