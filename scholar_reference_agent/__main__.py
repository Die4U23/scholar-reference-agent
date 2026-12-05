"""Command-line entry point."""

import argparse
import sys
from pathlib import Path

from .config import load_config


def main() -> int:
    parser = argparse.ArgumentParser(description="学者引用调研智能体")
    subcommands = parser.add_subparsers(dest="command", required=True)
    validate = subcommands.add_parser("validate-config", help="校验调研配置")
    validate.add_argument("config", type=Path, help="JSON 配置文件路径")
    args = parser.parse_args()

    try:
        load_config(args.config)
    except (OSError, ValueError) as error:
        print(f"配置校验失败：{error}", file=sys.stderr)
        return 1

    print(f"配置校验通过：{args.config}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
