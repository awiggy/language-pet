"""Local demo entry for Desk Pet v2.

Usage:
    python demo_cli.py --mode quick --text "Interestingly, spices even give personality..."
    python demo_cli.py --mode explain
    python demo_cli.py --mode article_overview < article.txt
"""

from __future__ import annotations

import argparse
import sys

from desk_pet_v2 import DeepSeekClient, load_api_key


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="桌宠式英语助手本地 demo")
    parser.add_argument(
        "--mode",
        choices=(
            "quick",
            "quick_zh_en",
            "quick_ja_zh",
            "quick_ja_en",
            "quick_ko_zh",
            "quick_ko_en",
            "quick_fr_zh",
            "quick_fr_en",
            "explain",
            "paragraph",
            "full",
            "article_overview",
            "article_translation",
            "article_difficulty",
        ),
        default="quick",
        help="选择 quick / quick_zh_en / quick_ja_zh / quick_ja_en / quick_ko_zh / quick_ko_en / quick_fr_zh / quick_fr_en / explain / paragraph / full / article_*",
    )
    parser.add_argument(
        "--text",
        help="直接传入要翻译的中文或英文；如果不传，就从标准输入读取",
    )
    return parser.parse_args()


def load_text(args: argparse.Namespace) -> str:
    if args.text and args.text.strip():
        return args.text.strip()

    incoming = sys.stdin.read().strip()
    if incoming:
        return incoming

    raise SystemExit("请通过 --text 或标准输入提供中文或英文内容。")


def main() -> None:
    args = parse_args()
    text = load_text(args)
    client = DeepSeekClient(load_api_key())
    result = client.translate(text=text, mode=args.mode)
    print(f"[{args.mode}]")
    print(result.text)


if __name__ == "__main__":
    main()
