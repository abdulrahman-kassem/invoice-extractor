"""Command line entry point: python -m app.cli samples/invoice_01_en.txt --pretty"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .service import extract


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="Extract a structured invoice record from a text file or a folder of them.",
    )
    parser.add_argument("path", help="A .txt file, or a folder of .txt files.")
    parser.add_argument("--pretty", action="store_true", help="Indent the JSON output.")
    parser.add_argument("--summary", action="store_true", help="Print one line per file instead of JSON.")
    parser.add_argument("--use-llm", action="store_true", help="Fill gaps with the configured model.")
    args = parser.parse_args(argv)

    target = Path(args.path)
    if not target.exists():
        print(f"No such file or folder: {target}", file=sys.stderr)
        return 2

    files = sorted(target.glob("*.txt")) if target.is_dir() else [target]
    if not files:
        print(f"No .txt files in {target}", file=sys.stderr)
        return 2

    results = [(path.name, extract(path.read_text(encoding="utf-8"), use_llm=args.use_llm)) for path in files]

    if args.summary:
        print(f"{'file':<26}{'total':>10}  {'review':<7} vendor")
        for name, invoice in results:
            total = str(invoice.total) if invoice.total is not None else "-"
            review = "yes" if invoice.needs_review else "no"
            print(f"{name:<26}{total:>10}  {review:<7} {invoice.vendor or '-'}")
        return 0

    for index, (name, invoice) in enumerate(results):
        if len(results) > 1:
            print(f"== {name}" if index == 0 else f"\n== {name}")
        print(invoice.model_dump_json(indent=2 if args.pretty else None))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
