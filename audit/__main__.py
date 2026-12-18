"""Audit the frozen research snapshot offline. The default compares with saved reports."""

import argparse
import json

from . import CUTOFF, INVENTORY, csv_bytes, inventory, output, release, utc
from .context import display, receiver_passes, thermal, winds
from .grids import audit_grids
from .stations import audit_stations


def run(write=False):
    print("Checking manifest set, assets and team ZIP...", flush=True)
    records = inventory()
    tables = release(records)
    recs = [r for group in records.values() for r in group]
    summary = {
        "release_id": "2026-12-15-team",
        "cutoff_utc": utc(CUTOFF),
        "inventory_sha256": INVENTORY,
        "zip_sha256": records["team"][0]["files"]["zip"]["sha256"],
        "manifests": len(recs),
        "assets": sum(len(r["files"]) for r in recs),
    }
    files = {
        "receipts.csv": csv_bytes(
            [
                {
                    "kind": r["kind"],
                    "key": r["key"],
                    "record_utc": r["retrieved"],
                    "assets": len(r["files"]),
                    "manifest_sha256": r["manifest_sha256"],
                }
                for r in sorted(recs, key=lambda r: (r["retrieved"], r["key"]))
            ]
        )
    }
    print("Checking stations, weather, displays, passes and thermal case...", flush=True)
    sites, station, receipts = audit_stations(records, tables, summary, files)
    daily = display(records, tables, summary)
    winds(records, daily, summary)
    receiver_passes(records, summary, files)
    thermal(records, summary)
    print("Comparing monthly grids with original NASA files...", flush=True)
    audit_grids(records, tables, daily, sites, station, receipts, summary, files)
    files["daily.csv"] = csv_bytes(list(daily.values()))
    files["summary.json"] = (json.dumps(summary, indent=2, sort_keys=True) + "\n").encode()
    output(files, write)
    print("Integrity checks passed. See AUDIT.md for coverage gaps and timing limitations.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Regenerate the offline audit tables")
    run(parser.parse_args().write)
