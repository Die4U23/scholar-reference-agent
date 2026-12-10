"""Command-line entry point."""

import argparse
import json
import sys
from pathlib import Path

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
    args = parser.parse_args()

    try:
        config = load_config(args.config)
        if args.command == "validate-config":
            print(f"配置校验通过：{args.config}")
            return 0
        verified = json.loads(args.seed_evidence.read_text(encoding="utf-8-sig"))
        if args.discover:
            config["seed_works"] = []
        result = collect(config, verified, args.output)
    except (OSError, ValueError, KeyError, TypeError) as error:
        action = "配置校验" if args.command == "validate-config" else "学术检索"
        print(f"{action}失败：{error}", file=sys.stderr)
        return 1

    print(f"已保存 {result['works']} 篇代表作、{result['candidates']} 篇候选，使用 {result['requests']} 次请求：{args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
