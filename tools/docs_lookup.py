#!/usr/bin/env python3
"""Match each make/model on a BOM to the sample OEM Docs library index.

This stands in for the job's Docs bot asking the shared OEM Docs bot for the
official manuals. It writes a docs manifest and an updated BOM with
docs_status = found / missing / n/a. No network, no API key.

On the sample job, mock mode of scope_to_bom.py followed by this script
matches sample-job/expected-bom.csv and sample-job/expected-docs-manifest.csv.
"""
import argparse
import csv
import posixpath
from pathlib import Path


def norm(value):
    return " ".join((value or "").lower().split())


def write_csv(path, fieldnames, rows):
    dest = Path(path)
    if dest.parent and str(dest.parent) not in ("", "."):
        dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bom", help="BOM CSV (from scope_to_bom.py)")
    parser.add_argument("--index", required=True, help="OEM library index.csv")
    parser.add_argument("--library-label", default="sample-oem-library",
                        help="folder name to prefix library files in the manifest")
    parser.add_argument("--manifest", default="docs-manifest.csv")
    parser.add_argument("--bom-out", default="bom-with-docs.csv")
    args = parser.parse_args()

    index = {}
    with open(args.index, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            index.setdefault((norm(row["make"]), norm(row["model"])), []).append(row)

    with open(args.bom, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        bom_cols = reader.fieldnames
        bom = list(reader)

    models = {}
    for row in bom:
        key = (norm(row["make"]), norm(row["model"]))
        if row["make"] == "TBD" or row["model"] == "TBD":
            row["docs_status"] = "n/a"
            continue
        models.setdefault(key, {"make": row["make"], "model": row["model"], "tags": []})
        models[key]["tags"].append(row["tag"])
        row["docs_status"] = "found" if key in index else "missing"

    manifest = []
    for key, model in models.items():
        docs = index.get(key, [])
        if docs:
            for doc in docs:
                rel = doc["file"].lstrip("/").replace("\\", "/")
                manifest.append({
                    "make": model["make"],
                    "model": model["model"],
                    "tags": "; ".join(model["tags"]),
                    "status": "found",
                    "document_title": doc["title"],
                    "library_file": posixpath.join(args.library_label, rel),
                    "note": "",
                })
        else:
            manifest.append({
                "make": model["make"],
                "model": model["model"],
                "tags": "; ".join(model["tags"]),
                "status": "missing",
                "document_title": "",
                "library_file": "",
                "note": "No official document in the library; request it",
            })

    fields = ["make", "model", "tags", "status", "document_title", "library_file", "note"]
    write_csv(args.manifest, fields, manifest)
    write_csv(args.bom_out, bom_cols, bom)

    found = sum(1 for row in manifest if row["status"] == "found")
    missing = sum(1 for row in manifest if row["status"] == "missing")
    print(f"Docs lookup: {found} found, {missing} missing. Manifest: {args.manifest}. BOM: {args.bom_out}")
    for row in manifest:
        if row["status"] == "missing":
            print(f"  missing: {row['make']} {row['model']} ({row['tags']})")


if __name__ == "__main__":
    main()
