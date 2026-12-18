"""Reproject the source HDFs independently and audit the exported grid and station joins."""

import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import netCDF4
import numpy as np
from pyhdf.SD import SD
from pyproj import Transformer

from . import ROOT, asset, check, csv_bytes, rows, utc


def grid_coordinates(ds):
    x = 611500 + 1000 * np.arange(160)
    y = 1598500 - 1000 * np.arange(160)
    for k, values in (("x", x), ("y", y)):
        np.testing.assert_array_equal(ds[k][:], values)
        check(ds[k].units == "m", f"Grid units {k}")
    xx, yy = np.meshgrid(x, y)
    lon, lat = Transformer.from_crs(32647, 4326, always_xy=True).transform(xx, yy)
    for k, expected in (("lon", lon), ("lat", lat)):
        np.testing.assert_allclose(ds[k][:], expected, rtol=0, atol=1e-8)
    return xx, yy


def source_indices(metadata, grid):
    def numbers(name):
        match = re.search(name + r"=\(([^)]+)\)", metadata)
        return [float(n) for n in match[1].split(",")]

    check(
        "GCTP_SNSOID" in metadata and "XDim=1200" in metadata and "YDim=1200" in metadata,
        "Unsupported source geometry",
    )
    left, top = numbers("UpperLeftPointMtrs")
    right, bottom = numbers("LowerRightMtrs")
    proj = f"+proj=sinu +R={numbers('ProjParams')[0]} +units=m +type=crs"
    x, y = Transformer.from_crs(32647, proj, always_xy=True).transform(*grid)
    i = np.floor(1200 * (y - top) / (bottom - top)).astype(int)
    j = np.floor(1200 * (x - left) / (right - left)).astype(int)
    check(min(i.min(), j.min()) >= 0 and max(i.max(), j.max()) < 1200, "Grid outside tile")
    return i, j


def read_source(hdf, name, index):
    obj = hdf.select(name)
    try:
        i, j = index
        start = int(i.min()), int(j.min())
        bounds = (slice(start[0], int(i.max()) + 1), slice(start[1], int(j.max()) + 1))
        sub = obj[(slice(None),) * (obj.info()[1] - 2) + bounds]
        return sub[..., i - start[0], j - start[1]], obj.attributes()
    finally:
        obj.endaccess()


def scaled(raw, attr, valid):
    low, high = attr["valid_range"]
    selected = valid & (raw != attr["_FillValue"]) & (raw >= low) & (raw <= high)
    values = (raw.astype(float) - attr.get("add_offset", 0)) * attr["scale_factor"]
    return np.where(selected, values, np.nan)


def aerosol(raw, qa, attr):
    # Only the low 12 bits enter this release's strict mask. Preserve bit 12 and above.
    return scaled(raw, attr, (qa & 0x0FFF) == 1)


def compare(ds, name, n, expected, units):
    check(ds[name].units == units, f"Invalid {name} units")
    # Read stored NaNs and QA words directly, including fill flags.
    actual = ds[name][n]
    if expected.dtype.kind == "f":
        np.testing.assert_allclose(
            actual, expected, rtol=2e-7, atol=1e-7, equal_nan=True, err_msg=f"{name} slice {n}"
        )
    else:
        np.testing.assert_array_equal(actual, expected, err_msg=f"{name} slice {n}")


def surface(hdf, coords, ds, n, day):
    for phase in ("Day", "Night"):
        suffix = phase.lower()
        flags, _ = read_source(hdf, "QC_" + phase, coords)
        raw, meta = read_source(hdf, f"LST_{phase}_1km", coords)
        view, view_meta = read_source(hdf, phase + "_view_time", coords)
        good = (flags & 0xCF) == 0
        kelvin = scaled(raw, meta, good)
        solar = scaled(view, view_meta, good & (raw > 0))
        compare(ds, "qc_" + suffix, n, flags, "1")
        compare(ds, "lst_" + suffix, n, kelvin, "K")
        compare(ds, "view_" + suffix, n, solar, "h")
        day["lst_" + suffix + "_cells"] = int(np.isfinite(kelvin).sum())


def nearest_hour(t):
    earlier = t.replace(minute=0, second=0, microsecond=0)
    return earlier + timedelta(hours=int(t - earlier > timedelta(minutes=30)))


def patch_stats(aod, row, col):
    patch = aod[row - 1 : row + 2, col - 1 : col + 2]
    check(patch.shape == (3, 3), "Station neighborhood outside grid")
    count = int(np.isfinite(patch).sum())
    return count, round(float(np.nanmedian(patch)), 4) if count >= 3 else None


def pair_orbit(t, platform, values, candidates, sites, station, receipts, matches, production, committed):
    hour = nearest_hour(t)
    matched = []
    for site, coord in sites.items():
        key = utc(t), platform, site
        sample = candidates.pop(key)
        i, j = coord["row"], coord["column"]
        valid, median = patch_stats(values, i, j)
        saved = float(sample["median_aod_550"]) if sample["median_aod_550"] else None
        check(
            (int(sample["row"]), int(sample["column"]), int(sample["n_clear_3x3"]), saved)
            == (i, j, valid, median),
            f"Station patch mismatch: {key}",
        )
        obs = station.get((hour, site))
        if median is None or not obs or not obs["pm25"]:
            continue
        pair = matches.pop(key)
        for field, value in sample.items():
            check(pair[field] == value, f"{field} in pair {key}")
        offset = int((hour - t).total_seconds() / 60)
        check(
            datetime.fromisoformat(pair["nearest_hour_utc"]) == hour
            and int(pair["offset_minutes"]) == offset,
            f"Time pairing {key}",
        )
        check(all(pair[k] == obs[k] for k in ("pm25", "u10", "v10")), f"Station pairing {key}")
        matched.append(
            {
                "orbit_utc": utc(t),
                "platform": platform,
                "station_id": site,
                "row": i,
                "column": j,
                "station_utc": utc(hour),
                "offset_minutes": offset,
                "valid_cells": valid,
                "aod550": median,
                "pm25": obs["pm25"],
                "pm_record_utc": utc(receipts[hour, site]),
                "hdf_production_utc": utc(production),
                "grid_record_utc": utc(committed),
            }
        )
    return matched


def unique(samples):
    index = {(r["orbit_utc"], r["platform"], r["station_id"]): r for r in samples}
    check(len(index) == len(samples), "Duplicate satellite station key")
    return index


def pixel_classes(q, values):
    # Disjoint categories, in this order. Flag zero means no usable QA information.
    missing = q == 0
    cloud = np.isin(q & 7, [2, 3, 5])
    nonland = ~cloud & ((q & 24) != 0)
    good = np.isfinite(values)
    other = ~(missing | cloud | nonland | good)
    return {
        "no_qa": int(missing.sum()),
        "cloud_or_shadow": int(cloud.sum()),
        "nonland_remaining": int(nonland.sum()),
        "other_rejected": int(other.sum()),
        "usable_cells": int(good.sum()),
    }


def audit_grids(records, tables, daily, sites, station, receipts, summary, files):
    matches = unique(tables["coincidences"])
    pairs, orbits, example = [], [], []
    geometry = {}
    for rec in records["grid"]:
        committed = datetime.fromisoformat(rec["retrieved"])
        candidates = unique(rows(asset(rec, "csv").read_bytes()))
        with netCDF4.Dataset(asset(rec, "nc")) as ds:
            ds.set_auto_mask(False)
            grid = grid_coordinates(ds)
            for k in ("orbit", "day"):
                check(ds[k].units == "seconds since 1970-01-01 00:00:00 UTC", f"{k} units")
            orbit_index = day_index = 0
            for src in rec["source"]:
                name = src["id"]
                path = ROOT / "local" / (name + ".hdf")
                check(sha256(path.read_bytes()).hexdigest() == src["sha256"], f"Source checksum {name}")
                date = datetime.strptime(name[9:16], "%Y%j").replace(tzinfo=UTC)
                day = daily[date.date().isoformat()]
                hdf = SD(str(path))
                try:
                    attrs = hdf.attributes()
                    stamp = re.search(
                        r'OBJECT\s*=\s*PRODUCTIONDATETIME\s.*?VALUE\s*=\s*"(.+?)"',
                        attrs["CoreMetadata.0"],
                        re.DOTALL,
                    )[1]
                    made = datetime.fromisoformat(stamp)
                    check(
                        made.strftime("%Y%j%H%M%S") == name.split(".")[-1] and date <= made <= committed,
                        f"Production time mismatch {name}",
                    )
                    meta = attrs["StructMetadata.0"]
                    if meta not in geometry:
                        geometry[meta] = source_indices(meta, grid)
                    coords = geometry[meta]
                    if name.startswith("MYD11A1"):
                        check(ds["day"][day_index] == date.timestamp() and not day["lst_source"], name)
                        day.update(lst_source=name, lst_production_utc=utc(made))
                        surface(hdf, coords, ds, day_index, day)
                        day_index += 1
                        continue
                    check(name.startswith("MCD19A2") and not day["aod_source"], name)
                    day.update(aod_source=name, aod_production_utc=utc(made))
                    raw, attr = read_source(hdf, "Optical_Depth_055", coords)
                    flags, _ = read_source(hdf, "AOD_QA", coords)
                    seen, land = np.zeros((2, 160, 160), dtype=bool)
                    for stamp, a, q in zip(attrs["Orbit_time_stamp"].split(), raw, flags, strict=True):
                        t = datetime.strptime(stamp[:-1], "%Y%j%H%M").replace(tzinfo=UTC)
                        platform = stamp[-1]
                        n = orbit_index
                        check(
                            ds["orbit"][n] == t.timestamp()
                            and ds["platform"][n].decode() == platform
                            and t.date() == date.date()
                            and t <= made,
                            f"Orbit stamp {stamp}",
                        )
                        values = aerosol(a, q, attr)
                        compare(ds, "aod_qa", n, q, "1")
                        compare(ds, "aod550", n, values, "1")
                        seen |= np.isfinite(values)
                        land |= (q != 0) & ((q & 24) == 0)
                        subsets = pair_orbit(
                            t,
                            platform,
                            values,
                            candidates,
                            sites,
                            station,
                            receipts,
                            matches,
                            made,
                            committed,
                        )
                        pairs.extend(subsets)
                        orbits.append(
                            dict(
                                orbit_utc=utc(t),
                                platform=platform,
                                source=name,
                                grid_key=rec["key"],
                                slice_index=n,
                                production_utc=utc(made),
                                production_lag_s=int((made - t).total_seconds()),
                                grid_record_utc=utc(committed),
                                **pixel_classes(q, values),
                                station_matches=len(subsets),
                            )
                        )
                        if stamp == "20262970120T":
                            for i in range(80, 83):
                                for j in range(80, 83):
                                    example.append(
                                        {
                                            "orbit_utc": utc(t),
                                            "grid_row": i,
                                            "grid_col": j,
                                            "hdf_row": coords[0][i, j],
                                            "hdf_col": coords[1][i, j],
                                            "qa": q[i, j],
                                            "raw_055": a[i, j],
                                            "scale": attr["scale_factor"],
                                            "aod550": round(float(values[i, j]), 5),
                                        }
                                    )
                        orbit_index += 1
                    day.update(
                        orbit_count=len(raw),
                        usable_aod_cells=int(seen.sum()),
                        land_flag_cells=int(land.sum()),
                        fraction_of_grid=round(float(seen.mean()), 6),
                        fraction_of_flagged_land=round(float(seen.sum() / land.sum()), 6)
                        if land.any()
                        else "",
                    )
                finally:
                    hdf.end()
            check(
                not candidates
                and orbit_index == rec["orbits"] == len(ds["orbit"])
                and day_index == rec["thermalDays"] == len(ds["day"]),
                f"Grid completeness {rec['key']}",
            )
    check(not matches and len(example) == 9, "Unexplained pairs or missing example")
    check(len({(r["orbit_utc"], r["platform"]) for r in orbits}) == len(orbits), "Duplicate orbit")
    files["orbits.csv"] = csv_bytes(orbits)
    files["pairs.csv"] = csv_bytes(pairs)
    files["october_pixel.csv"] = csv_bytes(example)
    lag = [r["production_lag_s"] for r in orbits]
    summary["satellite"] = {
        "aod_files": sum(bool(d["aod_source"]) for d in daily.values()),
        "lst_files": sum(bool(d["lst_source"]) for d in daily.values()),
        "days_with_aod": sum(bool(d["usable_aod_cells"]) for d in daily.values()),
        "days_with_display_no_hdf": sum(bool(d["aod_drawn"]) and not d["aod_source"] for d in daily.values()),
        "days_with_aod_file_no_usable_cells": sum(d["usable_aod_cells"] == 0 for d in daily.values()),
        "days_with_lst_day": sum(bool(d["lst_day_cells"]) for d in daily.values()),
        "days_with_lst_night": sum(bool(d["lst_night_cells"]) for d in daily.values()),
        "orbits": len(orbits),
        "orbits_with_aod": sum(r["usable_cells"] > 0 for r in orbits),
        "pixel_counts": {
            k: sum(r[k] for r in orbits)
            for k in ("no_qa", "cloud_or_shadow", "nonland_remaining", "other_rejected", "usable_cells")
        },
        "min_production_lag_s": min(lag),
        "max_production_lag_s": max(lag),
        "min_matched_lag_s": min(r["production_lag_s"] for r in orbits if r["station_matches"] > 0),
        "produced_within_6h": sum(s <= 6 * 3600 for s in lag),
        "matched_rows": len(pairs),
        "matched_orbits": len({r["orbit_utc"] for r in pairs}),
        "matched_dates": len({r["orbit_utc"][:10] for r in pairs}),
        "matched_cells_times": len({(r["orbit_utc"], r["row"], r["column"]) for r in pairs}),
        "later_station": sum(r["offset_minutes"] > 0 for r in pairs),
        "same_time": sum(r["offset_minutes"] == 0 for r in pairs),
        "earlier_station": sum(r["offset_minutes"] < 0 for r in pairs),
    }
