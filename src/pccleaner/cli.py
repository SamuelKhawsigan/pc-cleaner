from __future__ import annotations

import argparse
import json
from pathlib import Path

from .core.categories import get_categories
from .core.cleaner import clean
from .core.scanner_system import scan_category
from .core.scanner_userfiles import scan_user_files


def _bytes(value: str) -> int:
    units = {
        "B": 1,
        "KB": 1000,
        "MB": 1000**2,
        "GB": 1000**3,
        "KIB": 1024,
        "MIB": 1024**2,
        "GIB": 1024**3,
    }
    upper = value.upper()
    for unit in sorted(units, key=len, reverse=True):
        if upper.endswith(unit):
            return int(float(upper[: -len(unit)]) * units[unit])
    return int(value)


def main() -> int:
    parser = argparse.ArgumentParser(prog="pccleaner")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan")
    scan.add_argument("--system", action="store_true")
    scan.add_argument("--files", type=Path)
    scan.add_argument("--min-size", type=_bytes, default=0)
    scan.add_argument("--older-than", type=int)
    scan.add_argument("--json", action="store_true")
    clean_cmd = sub.add_parser("clean")
    clean_cmd.add_argument("--categories", required=True)
    clean_mode = clean_cmd.add_mutually_exclusive_group()
    clean_mode.add_argument(
        "--dry-run", action="store_true", help="Preview only. This is the default."
    )
    clean_mode.add_argument("--yes", action="store_true", help="Perform permanent deletion.")
    clean_cmd.add_argument("--json", action="store_true")
    args = parser.parse_args()
    categories = get_categories()
    results = []
    if args.command == "scan":
        if args.files:
            results = [scan_user_files(args.files, args.min_size, args.older_than)]
        elif args.system:
            results = [scan_category(category) for category in categories.values()]
        else:
            parser.error("scan requires --system or --files")
    else:
        for category_id in args.categories.split(","):
            category = categories.get(category_id)
            if not category:
                parser.error(f"unknown category: {category_id}")
            result = scan_category(category)
            cleaned = clean(result.items, category, dry_run=not args.yes)
            results.append(cleaned)
    payload = (
        [
            {
                "category_id": r.category_id,
                "items": len(r.items),
                "total_size": r.total_size,
                "skipped": len(r.skipped),
            }
            for r in results
        ]
        if args.command == "scan"
        else [
            {
                "freed_bytes": r.freed_bytes,
                "deleted_count": r.deleted_count,
                "failed": len(r.failed),
                "dry_run": r.dry_run,
            }
            for r in results
        ]
    )
    print(json.dumps(payload, indent=2) if getattr(args, "json", False) else json.dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
