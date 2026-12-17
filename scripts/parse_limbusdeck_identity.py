"""CLI: python -m scripts.parse_limbusdeck_identity INPUT_HTML OUTPUT_JSON"""
import argparse
import json
from pathlib import Path

from src.data_import.limbusdeck_parser import parse_identity_file


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("html", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Refusing overwrite: {args.output}")
    data = parse_identity_file(args.html)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"PASS: {data['identity_name']} | S1-S3 | passives: {len(data['passives'])}")
    print(f"Created: {args.output}")
    print("NOTE: Level 65/Uptie IV NOT independently confirmed by saved HTML")
    for s in data["skills"]:
        print(f"S{s['slot']} {s['name']} | base={s['base_power']} coin={s['coin_power']:+d} x{s['coin_count']} copies={s['copies']} nominal_check={s['nominal_max_check']} calculator_alv={s['clash_calculator_alv']}")


if __name__ == "__main__":
    main()
