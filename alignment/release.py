"""Build a versioned handoff strictly from the local inputs. No collector or upload path."""

import csv
from datetime import datetime
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import netCDF4

from audit import INVENTORY, REPORT, check, csv_bytes, inventory, utc
from audit.__main__ import run as verify_snapshot
from . import DEST, RELEASE, digest, json_bytes, windows
from .clocks import evidence, pm_check
from .grid import CLASSES
from .infrared import build_thermal
from .modis import build_modis
from .timeline import align, ground
from .verify import verify
from .wind import build_wind

CODE = Path(__file__).resolve().parent
ZIP = DEST.with_suffix(".zip")
ZIP_SUM = ZIP.with_suffix(".zip.sha256")
# Explicit allowlist. The local cache, raw station responses and configuration never enter the archive.
FILES = {
    "README.md", "requirements.txt", "verify.py", "load_scene.py", "schema.json", "provenance.json",
    "modis.nc", "thermal.nc", "wind.nc", "era5_source.nc", "daily.csv", "station_coverage.csv",
    "station_gaps.csv", "windows.csv", "modis_sources.csv", "segments.csv", "cloud_sources.json",
    "thermal_scans.csv", "lst_coverage.csv", "wind_hours.csv", "station_hours.csv", "orbits.csv",
    "station_orbits.csv", "receiver_clocks.csv", "pm_clock_check.csv",
}


def schema(folder):
    result = dict(release_id=RELEASE, purpose="Retrospective comparisons over Bangkok",
                  epsg=32647, bounds_m=[611000, 1439000, 771000, 1599000], cell_size_m=1000,
                  indices="zero-based, row north to south, column west to east",
                  status_codes=dict(enumerate(CLASSES)), usable_code=4,
                  native_resolution={"modis_km": 1, "ahi_km_at_nadir": 2, "wind_sample_spacing_degrees": 0.5},
                  thermal_window_s=300, hourly_window_s=1800, tie="earlier",
                  offset_s="matched time minus orbit_utc", age_s="orbit_utc minus matched time",
                  csv_units={"pm25": "ug m-3", "aod550": "1", "lat": "degrees north", "lon": "degrees east",
                             "*_utc": "UTC ISO 8601", "*_s": "s", "*_deg": "degree", "*_cells": "cells",
                             "*_index": "zero-based", "wavelength_um": "um", "max_abs_error_K": "K"},
                  csv={}, netcdf={})
    for path in sorted(folder.glob("*.csv")):
        with path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            result["csv"][path.name] = dict(fields=next(reader), rows=sum(1 for _ in reader))
    for path in sorted(folder.glob("*.nc")):
        with netCDF4.Dataset(path) as ds:
            dims = {key: len(d) for key, d in ds.dimensions.items()}
            variables = {key: dict(dimensions=v.dimensions, type=str(v.dtype), units=getattr(v, "units", "1"),
                                   description=getattr(v, "long_name", getattr(v, "standard_name", key)))
                         for key, v in ds.variables.items()}
            result["netcdf"][path.name] = dict(dimensions=dims, variables=variables)
    return result


def provenance(records, clocks):
    refs = []
    for kind, ext in (("pm", "json"), ("stations", "json"), ("era5", "nc"), ("thermal", "nc")):
        for rec in records[kind]:
            ref = dict(key=rec["key"], type=kind, record_utc=utc(datetime.fromisoformat(rec["retrieved"])),
                       sha256=rec["files"][ext]["sha256"], manifest_sha256=rec["manifest_sha256"])
            if kind != "thermal":
                ref["source"] = rec["source"]
            refs.append(ref)
    return dict(release_id=RELEASE, parent_id="2026-12-15-team", parent_inventory_sha256=INVENTORY,
                parent_zip_sha256=records["team"][0]["files"]["zip"]["sha256"], parent_sources=refs,
                modis="modis_sources.csv", ahi="segments.csv", cloud="cloud_sources.json", clocks=clocks,
                modis_dois=["10.5067/MODIS/MCD19A2.061", "10.5067/MODIS/MYD11A1.061"],
                source_use="Private local research handoff. See README.md for terms and transformations.")


def assemble(folder, records):
    print("Processing MODIS source counts, flags and screened values...", flush=True)
    orbits, sources, lst = build_modis(folder, records["grid"])
    print("Checking HSD calibration, segment times and NOAA cloud geolocation...", flush=True)
    thermal, segments = build_thermal(folder, records["thermal"][0])
    print("Interpolating hourly winds...", flush=True)
    winds = build_wind(folder, records["era5"][0])
    print("Joining station, wind and thermal observations...", flush=True)
    sites, station = ground(records)
    candidates = align(folder, orbits, thermal, winds, sites, station)
    passes, clocks = evidence()
    selection = windows()
    by_time = {(r["orbit_utc"], r["platform"]): r for r in orbits}
    for row in selection:
        orbit = by_time[row["orbit_utc"], row["platform"]]
        check(row["nominal_utc"] == orbit["thermal_nominal_utc"] and orbit["wind_index"] != "",
              "Selected window lacks expected thermal or wind data")
        scan = thermal[orbit["thermal_index"]]
        row.update(orbit_index=orbit["orbit_index"], thermal_index=orbit["thermal_index"],
                   wind_index=orbit["wind_index"], thermal_offset_s=orbit["thermal_offset_s"],
                   cloud_product=scan["cloud_product"], all_bands_usable_cells=scan["all_bands_usable_cells"])
    for orbit in orbits:
        for old_partition in ("no_qa", "cloud_or_shadow", "nonland_remaining", "other_rejected"):
            del orbit[old_partition]
    for name, data in (("station_hours", list(station.values())), ("station_orbits", candidates),
                       ("modis_sources", sources), ("lst_coverage", lst), ("orbits", orbits),
                       ("segments", segments), ("thermal_scans", thermal), ("windows", selection),
                       ("wind_hours", winds), ("receiver_clocks", passes),
                       ("pm_clock_check", pm_check(records["stations"][0], station))):
        (folder / (name + ".csv")).write_bytes(csv_bytes(data))
    for name in ("daily.csv", "station_coverage.csv", "station_gaps.csv"):
        shutil.copyfile(REPORT / name, folder / name)
    for name in ("verify.py", "load_scene.py", "requirements.txt", "README.md"):
        shutil.copyfile(CODE / name, folder / name)
    (folder / "schema.json").write_bytes(json_bytes(schema(folder)))
    (folder / "provenance.json").write_bytes(json_bytes(provenance(records, clocks)))
    check({p.name for p in folder.iterdir()} == FILES, "Unlisted or missing handoff file")
    hashes = "".join(f"{digest(folder / name)}  {name}\n" for name in sorted(FILES))
    (folder / "SHA256SUMS").write_bytes(hashes.encode("ascii"))


def pack(folder, archive):
    with ZipFile(archive, "x") as z:
        for name in sorted(FILES | {"SHA256SUMS"}):
            entry = ZipInfo(name, (2026, 12, 18, 0, 0, 0))
            entry.compress_type = ZIP_STORED if name.endswith(".nc") else ZIP_DEFLATED
            with (folder / name).open("rb") as f, z.open(entry, "w") as dest:
                shutil.copyfileobj(f, dest, length=1024 * 1024)


def validate_archive(folder, archive):
    with ZipFile(archive) as z:
        check(sorted(z.namelist()) == sorted(FILES | {"SHA256SUMS"}), "Archive membership")
        for name in z.namelist():
            with (folder / name).open("rb") as disk, z.open(name) as member:
                while True:
                    chunk = disk.read(1024 * 1024)
                    check(chunk == member.read(1024 * 1024), f"ZIP data mismatch {name}")
                    if not chunk:
                        break


def check_release():
    check(ZIP_SUM.read_text(encoding="ascii").strip() == f"{digest(ZIP)}  {ZIP.name}", "ZIP SHA-256")
    validate_archive(DEST, ZIP)
    verify(DEST)


def build(reproduce=False):
    if not reproduce:
        check(not any(p.exists() for p in (DEST, ZIP, ZIP_SUM)), "Release ID exists. Verify it or choose a new ID.")
    verify_snapshot()
    DEST.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=DEST.parent) as tmp:
        folder = Path(tmp) / RELEASE
        folder.mkdir()
        assemble(folder, inventory())
        verify(folder)
        archive = Path(tmp) / ZIP.name
        pack(folder, archive)
        validate_archive(folder, archive)
        sha = digest(archive)
        if reproduce:
            check(sha == digest(ZIP) and (folder / "SHA256SUMS").read_bytes() ==
                  (DEST / "SHA256SUMS").read_bytes(), "Rebuilt release differs")
            validate_archive(DEST, ZIP)
            check(ZIP_SUM.read_text(encoding="ascii").strip() == f"{sha}  {ZIP.name}", "ZIP SHA-256")
            print("Reproduced", ZIP.name, sha)
        else:
            folder.rename(DEST)
            archive.rename(ZIP)
            ZIP_SUM.write_bytes(f"{sha}  {ZIP.name}\n".encode("ascii"))
            print("Created", ZIP.name, sha)
