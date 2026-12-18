"""Read-only checks of the 15 December 2026 research release and its inputs."""

import csv
import json
import sys
from collections import defaultdict
from datetime import UTC, datetime, timedelta, timezone
from hashlib import sha256
from io import StringIO
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".packages"))
REPORT = ROOT / "reports" / "2026-12-15"
CUTOFF = datetime.fromisoformat("2026-12-15T11:32:26Z")
ICT = timezone(timedelta(hours=7))
# Hash of the sorted manifest names and digests through the original ZIP commit.
INVENTORY = "dfffacc69b25f6619026748dad4271cef9895e0244bbe94fcafa4a6e27b0fb6d"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def utc(t):
    return t.astimezone(UTC).isoformat().replace("+00:00", "Z")


def asset(record, key):
    return ROOT / record["files"][key]["path"]


def rows(data):
    return list(csv.DictReader(StringIO(data.decode("utf-8-sig"))))


def csv_bytes(table):
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(table[0]))
    writer.writeheader()
    writer.writerows(table)
    return output.getvalue().encode()


def output(files, write):
    for name, data in files.items():
        path = REPORT / name
        if write:
            REPORT.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".part")
            tmp.write_bytes(data)
            tmp.replace(path)
        else:
            check(path.is_file() and path.read_bytes() == data, f"Missing or changed audit output: {name}")
    print("Wrote" if write else "Reproduced", len(files), "files in", REPORT)


def inventory():
    records = defaultdict(list)
    hashes = []
    for path in sorted((ROOT / "observations").glob("????-??/*.record.json")):
        data = path.read_bytes()
        record = json.loads(data)
        if datetime.fromisoformat(record["retrieved"]) > CUTOFF:
            continue
        hashes.append(f"{path.name} {sha256(data).hexdigest()}\n")
        record["key"] = path.name.removesuffix(".record.json")
        record["manifest_sha256"] = sha256(data).hexdigest()
        records[record["kind"]].append(record)
    check(
        sha256("".join(hashes).encode()).hexdigest() == INVENTORY,
        "Original manifest set changed or incomplete. Check observation records through the release cutoff.",
    )
    for group in records.values():
        for rec in group:
            for kind, entry in rec["files"].items():
                path = asset(rec, kind)
                check(path.is_file(), f"Missing {path.name}")
                check(
                    path.stat().st_size == entry["bytes"]
                    and sha256(path.read_bytes()).hexdigest() == entry["sha256"],
                    f"Damaged {path.name}",
                )
    return records


def release(records):
    (team,) = records["team"]
    expected = {"schema.json", "coverage.csv", "stations.csv", "coincidences.csv"}
    with ZipFile(asset(team, "zip")) as z:
        check(z.testzip() is None, "ZIP member CRC mismatch")
        for group in ("grid", "era5", "thermal"):
            for rec in records[group]:
                files = [asset(rec, key) for key in rec["files"]]
                files.append(files[0].with_suffix(".record.json"))
                for path in files:
                    member = "data/" + path.name
                    expected.add(member)
                    check(z.read(member) == path.read_bytes(), f"Release differs from {member}")
        check(sorted(z.namelist()) == sorted(expected), "ZIP contents or duplicate name")
        check(
            z.read("stations.csv") == asset(records["station_export"][0], "csv").read_bytes(),
            "Station table differs from committed export",
        )
        return {name: rows(z.read(name + ".csv")) for name in ("coverage", "stations", "coincidences")}
