"""Command line: run the same checks on GeoJSON without ArcGIS.

    python -m geoqa run --data examples/yogyakarta_grid --rules examples/yogyakarta_grid/rules.json --out out
    python -m geoqa template --data examples/yogyakarta_grid --out my_rules.json
"""
from __future__ import annotations

import argparse
import json
import sys

from .backends.geojson_backend import read_folder
from .engine import run_qa
from .report import write_all
from .rules import RulesError, load_rules
from .template import build_template


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="geoqa", description="Rule-driven GIS data QA")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run QA checks on a folder of .geojson files")
    r.add_argument("--data", required=True, help="folder with <layer>.geojson files")
    r.add_argument("--rules", required=True, help="rules JSON file")
    r.add_argument("--out", required=True, help="output folder for the reports")
    r.add_argument("--fail-on-error", action="store_true", help="exit code 1 if any error is found (for CI)")
    t = sub.add_parser("template", help="write a starter rules file")
    t.add_argument("--data", required=True)
    t.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    if args.cmd == "template":
        rules = build_template(read_folder(args.data))
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(rules, fh, indent=2)
        print(f"Wrote {args.out} for {len(rules['layers'])} layer(s)")
        return 0

    try:
        rules = load_rules(args.rules)
    except RulesError as exc:
        print(f"Rules file problem: {exc}", file=sys.stderr)
        return 2
    layers = read_folder(args.data, only=rules["layers"].keys())
    result = run_qa(layers, rules, source=args.data, progress=print)
    paths = write_all(result, args.out, wkid=rules.get("expected_wkid"))
    print(f"\n{result.errors} error(s), {result.warnings} warning(s) in {sum(result.feature_counts.values())} features")
    for kind, path in paths.items():
        print(f"  {kind:8s} {path}")
    return 1 if (args.fail_on_error and result.errors) else 0


if __name__ == "__main__":
    sys.exit(main())
