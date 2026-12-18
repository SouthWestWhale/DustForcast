"""Coverage and clocks for display imagery, receiver passes, wind and thermal context."""

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit

import cbor2
import netCDF4
import numpy as np
from PIL import Image

from . import REPORT, asset, check, csv_bytes, rows, utc
from .grids import grid_coordinates


def display(records, tables, summary):
    daily = {}
    for i, row in enumerate(tables["coverage"]):
        date = row["day"]
        check(date == (datetime(2026, 6, 15) + timedelta(days=i)).date().isoformat(), "Daily axis")
        daily[date] = {
            "utc_day": date,
            "aod_drawn": row["aod_drawn_fraction"],
            "viirs_nonblack": row["viirs_nonblack_fraction"],
            "aod_source": "",
            "aod_production_utc": "",
            "orbit_count": 0,
            "usable_aod_cells": "",
            "fraction_of_grid": "",
            "land_flag_cells": "",
            "fraction_of_flagged_land": "",
            "lst_source": "",
            "lst_production_utc": "",
            "lst_day_cells": "",
            "lst_night_cells": "",
            "era5_complete_hours": 0,
        }
    check(len(daily) == 183, "Daily date range")
    for group, col, ext, fraction in (
        ("aod", "aod_path", "png", "aod_drawn_fraction"),
        ("color", "viirs_path", "jpeg", "viirs_nonblack_fraction"),
    ):
        lookup = {r["date"]: r for r in records[group]}
        check(len(lookup) == len(records[group]), f"Duplicate {group} display date")
        for row in tables["coverage"]:
            date = row["day"]
            if date not in lookup:
                check(not row[col] and not row[fraction], f"Uncommitted display layer on {date}")
                continue
            rec = lookup.pop(date)
            query = parse_qs(urlsplit(rec["source"]).query)
            check(query["TIME"] == [date] and row[col] == rec["files"][ext]["path"], f"Layer date {date}")
            with Image.open(asset(rec, ext)) as im:
                check(im.size == (1800, 1800) and im.format.lower() == ext, f"Image format {date}")
                empty = (
                    im.convert("RGBA").getchannel("A").histogram()[0]
                    if group == "aod"
                    else sum(im.convert("L").histogram()[:5])
                )
                drawn = round(1 - empty / (1800**2), 5)
            check(drawn == rec["drawn"] == float(row[fraction]), f"Map fraction on {date}")
        check(not lookup, f"Dates outside {group} coverage")
    frames = []
    for r in records["b13"]:
        t = datetime.fromisoformat(r["time"])
        check(
            all(f"/fd/{t:%Y%m%d%H%M%S}/B13/" in url for url in r["source"])
            and len(set(r["source"])) == 4
            and t <= datetime.fromisoformat(r["retrieved"]),
            r["key"],
        )
        with Image.open(asset(r, "png")) as image:
            check(image.size == (512, 512), "Himawari mosaic size")
            image.verify()
        frames.append(t)
    check(frames == sorted(set(frames)), "Duplicate or unordered IR imagery")
    summary["display"] = {
        "viirs": len(records["color"]),
        "aerosol": len(records["aod"]),
        "ir_frames": len(frames),
        "ir_first": utc(frames[0]),
        "ir_last": utc(frames[-1]),
    }
    return daily


def receiver_passes(records, summary, files):
    passes = []
    for r in records["meteor"]:
        dataset = json.loads(asset(r, "dataset.json").read_bytes())
        telemetry = json.loads(asset(r, "telemetry.json").read_bytes())
        product = cbor2.loads(asset(r, "product.cbor").read_bytes())
        check(len(telemetry) == r["telemetry"] and dataset["satellite"] == r["name"], r["key"])
        stamp = datetime.fromtimestamp(dataset["timestamp"], UTC)
        check(stamp == datetime.fromisoformat(r["time"]), f"Dataset time {r['key']}")
        portal = datetime.fromisoformat(r["portalTime"]) if r["portalTime"] else None
        delta = round((stamp - portal).total_seconds(), 3) if portal else None
        conflict = delta is not None and abs(delta) > 3600
        check(conflict == r["conflict"], f"Conflict flag {r['key']}")
        shapes = []
        for k in r["files"]:
            if k.endswith(".png"):
                with Image.open(asset(r, k)) as im:
                    shapes.append(f"{k} {im.width}x{im.height}")
                    if k == r["primary"]:
                        gray = im.convert("L")
                        dark = sum(gray.histogram()[:6]) / (im.width * im.height)
                        dark_rows = int((np.asarray(gray).max(axis=1) < 6).sum())
                        check(list(im.size) == r["size"] and round(dark, 4) == r["dark"], r["key"])
                    else:
                        im.verify()
        for image in product["images"]:
            times = image["timestamps"]
            valid = [t for t in times if t > 0]
            check(
                valid == sorted(set(valid))
                and valid[0] <= dataset["timestamp"] <= valid[-1]
                and all(t > 0 or t == -1 for t in times),
                f"Channel times {r['key']}",
            )
            passes.append(
                {
                    "pass_id": r["key"],
                    "channel": image["name"],
                    "dataset_utc": utc(stamp),
                    "first_utc": utc(datetime.fromtimestamp(valid[0], UTC)),
                    "last_utc": utc(datetime.fromtimestamp(valid[-1], UTC)),
                    "valid_stamps": len(valid),
                    "missing_stamps": len(times) - len(valid),
                    "portal_label": r["portalTime"],
                    "portal_utc": utc(portal) if portal else None,
                    "dataset_minus_portal_s": delta,
                    "clock_status": "conflict" if conflict else "no_portal_label",
                    "use": "visual_review_only",
                    "primary": r["primary"],
                    "dark_fraction": r["dark"],
                    "fully_dark_rows": dark_rows,
                    "composites": " | ".join(shapes),
                    "telemetry_rows": len(telemetry),
                    "raw_cadu_sha256": r["files"]["raw.cadu"]["sha256"],
                    "product_sha256": r["files"]["product.cbor"]["sha256"],
                }
            )
    summary["receiver"] = {
        "passes": len(records["meteor"]),
        "channels": len(passes),
        "conflicts": sum(r["conflict"] for r in records["meteor"]),
        "missing_stamps": sum(p["missing_stamps"] for p in passes),
    }
    files["receiver.csv"] = csv_bytes(passes)


def winds(records, daily, summary):
    (rec,) = records["era5"]
    with netCDF4.Dataset(asset(rec, "nc")) as ds:
        check(ds["time"].units == "hours since 2026-06-15 00:00:00 UTC", "ERA5 time reference")
        np.testing.assert_array_equal(ds["time"][:], np.arange(24 * len(daily)))
        np.testing.assert_array_equal(ds["lat"][:], np.arange(12.75, 15, 0.5))
        np.testing.assert_array_equal(ds["lon"][:], np.arange(99.75, 102, 0.5))
        masks = []
        for k in ("u10", "v10", "u100", "v100"):
            check(ds[k].units == "m s-1" and ds[k].shape == (len(daily) * 24, 5, 5), f"ERA5 {k}")
            arr = ds[k][:].filled(np.nan)
            check(not np.isinf(arr).any(), f"Infinite ERA5 {k}")
            masks.append(np.isfinite(arr))
        check(all(np.array_equal(m, masks[0]) for m in masks), "Different ERA5 component masks")
        complete = masks[0].all(axis=(1, 2))
        check(np.array_equal(complete, masks[0].any(axis=(1, 2))), "Partial ERA5 grid hour")
        first = datetime(2026, 6, 15, tzinfo=UTC)
        last = first + timedelta(hours=int(np.flatnonzero(complete)[-1]))
        check(last == datetime.fromisoformat(rec["lastComplete"]), "Last ERA5 hour")
        for day, block in zip(daily.values(), complete.reshape(-1, 24), strict=True):
            day["era5_complete_hours"] = int(block.sum())
        summary["era5"] = {
            "complete_hours": int(complete.sum()),
            "missing_hours": int((~complete).sum()),
            "last_complete": utc(last),
        }


def thermal(records, summary):
    (rec,) = records["thermal"]
    evidence = (REPORT / "ahi_segments.csv").read_bytes()
    check(
        sha256(evidence).hexdigest() == "ffdc66ef6b79ddab315f54c2a2c4f10612b417fca963a2e66ba2ef511563f0ab",
        "AHI evidence differs from the verified source check. Recheck with py -B -m audit.ahi",
    )
    checks = rows(evidence)
    with netCDF4.Dataset(asset(rec, "nc")) as ds:
        grid_coordinates(ds)
        check(ds["time"].units == "seconds since 1970-01-01 00:00:00 UTC", "AHI time reference")
        first = datetime(2026, 10, 24, 0, 20, tzinfo=UTC)
        slots = [first + timedelta(minutes=30 * i) for i in range(5)]
        np.testing.assert_array_equal(ds["time"][:], [t.timestamp() for t in slots])
        for i, (row, src) in enumerate(zip(checks, rec["source"], strict=True)):
            t, band = slots[i // 3], (11, 13, 15)[i % 3]
            var = ds[f"bt{band}"]
            check(var.units == "K" and var.shape == (5, 160, 160), f"AHI band {band}")
            a = var[i // 3].filled(np.nan)
            check(np.isfinite(a).all() and a.min() > 0 and a.size == int(row["cells"]), "AHI coverage")
            begin, end, made = [
                datetime.fromisoformat(row[k])
                for k in ("segment_start_utc", "segment_end_utc", "created_utc")
            ]
            check(
                row["nominal_utc"] == utc(t)
                and int(row["band"]) == band
                and t <= begin < end <= made <= datetime.fromisoformat(rec["retrieved"])
                and row["source_sha256"] == src["sha256"]
                and 0 <= float(row["max_abs_error_K"]) <= 0.0001,
                f"AHI evidence {t} {band}",
            )
    check(len(checks) == 15, "Incomplete AHI case")
    summary["thermal"] = {
        "segments": len(checks),
        "cells": sum(int(r["cells"]) for r in checks),
        "max_abs_error_K": max(float(r["max_abs_error_K"]) for r in checks),
    }
