#!/usr/bin/env python3
import argparse
import csv
import json
import os
import sys
import re
import zipfile
from pathlib import Path


def load_csv(filepath):
    with open(filepath, newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        return list(reader), reader.fieldnames


def sort_rows(rows, target_col, rules, case_sensitive=False):
    buckets = {rule["name"]: [] for rule in rules}
    buckets["Other"] = []
    matched = [False] * len(rows)

    for idx, row in enumerate(rows):
        val = (row.get(target_col, "") or "").strip()
        check_val = val if case_sensitive else val.upper()

        for rule in rules:
            prefix = rule["prefix"]
            check_prefix = prefix if case_sensitive else prefix.upper()
            if check_val.startswith(check_prefix):
                buckets[rule["name"]].append(row)
                matched[idx] = True
                break

        if not matched[idx]:
            buckets["Other"].append(row)

    return buckets


def write_csv(filepath, rows, fieldnames):
    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description="Sort CSV rows into separate files by prefix rules.")
    parser.add_argument("input", help="Input CSV file path")
    parser.add_argument("--column", "-c", required=True, help="Target column to match prefixes on")
    parser.add_argument("--rules", "-r", required=True, help="JSON file with rules array")
    parser.add_argument("--outdir", "-o", default="./output", help="Output directory")
    parser.add_argument("--case-sensitive", action="store_true", help="Enable case-sensitive matching")
    parser.add_argument("--zip", "-z", action="store_true", help="Create a ZIP of all output CSVs")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"Error: Input file not found: {args.input}")
        sys.exit(1)

    with open(args.rules, encoding='utf-8') as f:
        rules = json.load(f)

    rows, fieldnames = load_csv(args.input)
    buckets = sort_rows(rows, args.column, rules, args.case_sensitive)

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    written_files = []
    for name, bucket_rows in buckets.items():
        filename = re.sub(r'[^\w\-]', '_', name.lower()) + "_data.csv"
        filepath = outdir / filename
        write_csv(filepath, bucket_rows, fieldnames)
        written_files.append(filepath)
        print(f"{filename:<30} -> {len(bucket_rows):>4} rows")

    if args.zip:
        zip_path = outdir / "sorted_data.zip"
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for fp in written_files:
                zf.write(fp, arcname=fp.name)
        print(f"ZIP created: {zip_path}")

    print(f"Done: {outdir.absolute()}")


if __name__ == "__main__":
    main()
