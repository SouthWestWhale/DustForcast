"""Standalone reader and cross-checks. Requires only NumPy, netCDF4 and pyproj."""

import csv
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path

import netCDF4
import numpy as np
from pyproj import CRS, Transformer

ROOT = Path(__file__).resolve().parent
REFERENCE = "2026-10-24T01:20:00Z"
DIM = (160, 160)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(folder, filename):
    with (folder / filename).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def checksums(folder):
    entries = (folder / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    found = set()
    for line in entries:
        expected, name = line.split("  ", 1)
        require(Path(name).name == name and name not in found, "Unsafe or duplicate manifest name")
        found.add(name)
        h = sha256()
        with (folder / name).open("rb") as f:
            for data in iter(lambda: f.read(1024 * 1024), b""):
                h.update(data)
        require(h.hexdigest() == expected, f"SHA-256 mismatch for {name}")
    require(found == {p.name for p in folder.iterdir() if p.is_file()} - {"SHA256SUMS"},
            "Incomplete manifest or extra files")
    return len(found)


def check_metadata(folder):
    schema = json.loads((folder / "schema.json").read_bytes())
    provenance = json.loads((folder / "provenance.json").read_bytes())
    require(schema["release_id"] == provenance["release_id"] == "2026-12-18-bangkok-v1", "Release ID")
    require(set(schema["netcdf"]) == {"thermal.nc", "modis.nc", "wind.nc", "era5_source.nc"},
            "Incomplete numerical schema")
    require(set(schema["csv"]) == {p.name for p in folder.glob("*.csv")}, "Incomplete CSV schema")
    for name, spec in schema["csv"].items():
        with (folder / name).open(encoding="utf-8-sig", newline="") as f:
            rows = csv.reader(f)
            require(next(rows) == spec["fields"] and sum(1 for _ in rows) == spec["rows"], f"Table shape {name}")
    for name, spec in schema["netcdf"].items():
        with netCDF4.Dataset(folder / name) as ds:
            require(spec["dimensions"] == {k: len(v) for k, v in ds.dimensions.items()}, f"Dimensions {name}")
            require(set(spec["variables"]) == set(ds.variables), f"Variables {name}")
            if name != "era5_source.nc":
                require(ds.release_id == schema["release_id"], f"Mixed versions {name}")
                for axis in {"day", "orbit", "time"} & set(ds.dimensions):
                    require(ds[axis].units == "seconds since 1970-01-01 00:00:00 UTC", f"Epoch {name}")
            for key, meta in spec["variables"].items():
                var = ds[key]
                require(list(var.dimensions) == meta["dimensions"] and meta["units"] == getattr(var, "units", "1")
                        and str(var.dtype) == meta["type"], f"Variable metadata {key}")
    coarse, = [r for r in provenance["parent_sources"] if r["type"] == "era5"]
    require(sha256((folder / "era5_source.nc").read_bytes()).hexdigest() == coarse["sha256"], "Source wind hash")


def spatial(ds):
    x, y = np.arange(611500, 771000, 1000), np.arange(1598500, 1439000, -1000)
    require(CRS.from_wkt(ds["crs"].crs_wkt).to_epsg() == 32647, "Wrong projection")
    for name, expected in (("x", x), ("y", y)):
        np.testing.assert_array_equal(ds[name][:], expected)
        require(ds[name].units == "m", f"{name} units")
    lon, lat = Transformer.from_crs(32647, 4326, always_xy=True).transform(*np.meshgrid(x, y))
    for name, expected, units in (("lat", lat, "degrees_north"), ("lon", lon, "degrees_east")):
        require(ds[name].dimensions == ("y", "x") and ds[name].units == units, f"{name} geometry")
        np.testing.assert_allclose(ds[name][:], expected, atol=1e-8, rtol=0)
    for name, var in ds.variables.items():
        if var.ndim >= 2:
            require(var.dimensions[-2:] == ("y", "x") and var.shape[-2:] == DIM, f"{name} alignment")
    return lon, lat


def check_wind(folder):
    hours = read(folder, "wind_hours.csv")
    expected_start = datetime(2026, 6, 15, tzinfo=UTC)
    maximum = 0
    with netCDF4.Dataset(folder / "wind.nc") as out, netCDF4.Dataset(folder / "era5_source.nc") as src:
        out.set_auto_mask(False)
        lon, lat = spatial(out)
        np.testing.assert_array_equal(src["time"][:], np.arange(4392))
        np.testing.assert_array_equal(src["lat"][:], np.arange(12.75, 15, 0.5))
        np.testing.assert_array_equal(src["lon"][:], np.arange(99.75, 102, 0.5))
        require(len(hours) == 4392 and src["time"].units == "hours since 2026-06-15 00:00:00 UTC",
                "Wind time reference")
        np.testing.assert_array_equal(out["time"][:], expected_start.timestamp() + 3600 * np.arange(4392))
        for i, r in enumerate(hours):
            require(int(r["wind_index"]) == i and datetime.fromisoformat(r["valid_utc"]) ==
                    expected_start + timedelta(hours=i) and int(r["usable_cells"]) == (25600 if i < 4272 else 0)
                    and r["status"] == ("usable" if i < 4272 else "missing"), f"Wind hour {i}")
        # Independently interpolate in two nested linear steps on this regular source grid.
        x, y = 2 * (lon - 99.75), 2 * (lat - 12.75)
        j, i = x.astype(int), y.astype(int)
        a, b = x - j, y - i
        for name in ("u10", "v10", "u100", "v100"):
            require(src[name].units == out[name].units == "m s-1" and out[name].height_m == int(name[1:])
                    and out[name].standard_name == ("eastward_wind" if name[0] == "u" else "northward_wind"),
                    f"{name} semantics")
            coarse = src[name][:].filled(np.nan).astype(float)
            require(np.isfinite(coarse[:4272]).all() and np.isnan(coarse[4272:]).all(), "Source outages")
            for k in range(0, len(hours), 24):
                r = slice(k, k + 24)
                v = coarse[r]
                actual = out[name][r]
                if name == "u10":
                    require(np.all(out["wind_status"][r] == (4 if k < 4272 else 0)), f"Wind mask {k}")
                if k >= 4272:
                    require(np.isnan(actual).all(), f"Filled missing source hour in {name}")
                    continue
                south = v[:, i, j] + a * (v[:, i, j + 1] - v[:, i, j])
                north = v[:, i + 1, j] + a * (v[:, i + 1, j + 1] - v[:, i + 1, j])
                error = np.max(np.abs(actual - (south + b * (north - south))))
                require(error < 1e-6, f"{name} interpolation at hour {k}, error {error}")
                maximum = max(maximum, float(error))
    return maximum


def check_counts(row, status):
    nums = np.bincount(status.ravel(), minlength=5)
    require(len(nums) == 5 and sum(nums) == 25600, "Invalid mask dimensions or status")
    for label, n in zip(("missing", "cloud", "invalid", "unknown", "usable"), nums, strict=True):
        require(int(row[label + "_cells"]) == n, f"{label} coverage mismatch")


def check_modis(folder, orbits):
    days, sources = read(folder, "daily.csv"), read(folder, "modis_sources.csv")
    lst = read(folder, "lst_coverage.csv")
    source = {r["source_id"]: r for r in sources}
    require(len(source) == len(sources) == 355 and len(days) == 183 and len(lst) == 366, "NASA inventory")
    with netCDF4.Dataset(folder / "modis.nc") as ds:
        ds.set_auto_mask(False)
        spatial(ds)
        require(ds["aod550"].units == "1" and ds["aod_qa"].dtype == np.dtype("u2"), "AOD metadata")
        ns, zeros = 0, 0
        union = {}
        for n, r in enumerate(orbits):
            date = r["orbit_utc"][:10]
            src = source[r["source"]]
            t = datetime.fromisoformat(r["orbit_utc"])
            require(int(r["orbit_index"]) == n and ds["orbit"][n] == t.timestamp()
                    and ds["platform"][n].decode() == r["platform"] and src["product_day"] == date
                    and r["production_utc"] == src["production_utc"] and r["grid_record_utc"] == src["grid_record_utc"]
                    and r["source_label"] == t.strftime("%Y%j%H%M") + r["platform"], "AOD identity")
            q, raw = ds["aod_qa"][n], ds["aod_count"][n]
            code = q & 7
            keep = (q & 4095 == 1) & (raw >= int(src["valid_min"])) & (raw <= int(src["valid_max"]))
            status = np.full(DIM, 2, np.uint8)
            status[code == 0] = 3
            status[q == 0] = 0
            status[(code == 2) | (code == 3) | (code == 5)] = 1
            status[keep] = 4
            np.testing.assert_array_equal(ds["aod_status"][n], status)
            expected = np.where(keep, raw * float(src["scale"]), np.nan)
            np.testing.assert_allclose(ds["aod550"][n], expected, rtol=2e-7, atol=1e-7)
            check_counts(r, status)
            union.setdefault(date, np.zeros(DIM, bool))
            union[date] |= keep
            ns += int(keep.sum())
            zeros += int((expected == 0).sum())
        require(ns == 587483 and zeros == 4093, "AOD counts including genuine zeros")
        for i, day in enumerate(days):
            date = day["utc_day"]
            require(ds["day"][i] == datetime.fromisoformat(date).replace(tzinfo=UTC).timestamp(), "Product day")
            for k in ("aod", "lst"):
                key = day[k + "_source"]
                require(ds[k + "_present"][i] == bool(key) and (not key or source[key]["product_day"] == date),
                        f"File availability {date} {k}")
            require((date in union) == bool(day["aod_source"]), "Absent AOD file confused with zero coverage")
            if date in union:
                require(union[date].sum() == int(day["usable_aod_cells"]), "AOD daily union")
            for j, phase in enumerate(("day", "night")):
                r = lst[i * 2 + j]
                require(r["utc_day"] == date and r["phase"] == phase and r["source"] == day["lst_source"],
                        "LST row identity")
                v = ds["lst_" + phase]
                require(v.units == "K" and ds["view_" + phase].units == "h", "LST metadata")
                raw, qc = ds["lst_count_" + phase][i], ds["qc_" + phase][i]
                keep = (raw >= 7500) & ((qc & 207) == 0)
                status = np.full(DIM, 2, np.uint8)
                status[(qc == 0) & (raw == 0)] = 0
                status[(qc & 3) == 2] = 1
                status[keep] = 4
                np.testing.assert_array_equal(ds["lst_status_" + phase][i], status)
                np.testing.assert_allclose(v[i], np.where(keep, raw * 0.02, np.nan), atol=0.00005, rtol=0)
                check_counts(r, status)
                if day["lst_source"]:
                    require(int(day["lst_" + phase + "_cells"]) == keep.sum(), "LST daily count")
                else:
                    require((status == 0).all(), "Absent LST source must remain missing")
    return ns


def check_thermal(folder, scans):
    segments = read(folder, "segments.csv")
    clouds = json.loads((folder / "cloud_sources.json").read_bytes())
    require(len(scans) == len(clouds) == 39 and len(segments) == 117, "AHI files")
    max_error = 0
    with netCDF4.Dataset(folder / "thermal.nc") as ds:
        ds.set_auto_mask(False)
        spatial(ds)
        require(ds.native_resolution_km_at_nadir == 2, "AHI native resolution")
        y, x = ds["ahi_row"][:], ds["ahi_column"][:]
        require((y.min(), y.max(), x.min(), x.max()) == (1997, 2072, 822, 887), "Native pixel bounds")
        for i, scan in enumerate(scans):
            cloud = clouds[i]
            require(scan["nominal_utc"] == cloud["nominal_utc"] and int(scan["thermal_index"]) == i
                    and ds["time"][i] == datetime.fromisoformat(scan["nominal_utc"]).timestamp(), "AHI slot")
            mask, quality = ds["cloud_mask"][i], ds["cloud_quality"][i]
            require(np.isin(mask, [-128, 0, 1, 2, 3]).all(), "Unknown cloud code")
            if cloud["status"] == "absent":
                require((mask == -128).all() and (quality == -128).all(), "Missing cloud file")
            else:
                require(cloud["max_abs_latitude_error_deg"] <= 1e-5 and cloud["max_abs_longitude_error_deg"] <= 1e-5,
                        "AHI cloud mask navigation")
            usable = np.ones(DIM, bool)
            for j, band in enumerate((11, 13, 15)):
                r = segments[3 * i + j]
                require(r["nominal_utc"] == scan["nominal_utc"] and int(r["band"]) == band
                        and int(r["thermal_index"]) == i and len(r["source_sha256"]) == 64, "HSD identity")
                start, end, made, received = [datetime.fromisoformat(r[k]) for k in
                                              ("segment_start_utc", "segment_end_utc", "created_utc", "cache_receipt_utc")]
                require(datetime.fromisoformat(scan["nominal_utc"]) <= start < end <= made <= received,
                        "Segment provenance")
                if band == 13:
                    require(start + (end - start) / 2 == datetime.fromisoformat(scan["band13_midpoint_utc"]),
                            "Band 13 time proxy")
                # Independent Planck inversion from unsigned native counts and calibration metadata.
                count = ds[f"count{band}"][i]
                c, h, k, wavelength = (float(r[key]) for key in ("speed_of_light", "planck", "boltzmann", "wavelength_um"))
                radiance = count * float(r["gain"]) + float(r["intercept"])
                ok = (count < (1 << int(r["valid_bits"]))) & (radiance > 0)
                t = h*c*1e6 / (k*wavelength*np.log1p(2*h*c*c*1e24 / (wavelength**5 * np.where(ok, radiance, np.nan))))
                expected = float(r["c0"]) + t * (float(r["c1"]) + float(r["c2"]) * t)
                temp = ds[f"bt{band}"][i]
                require(ds[f"bt{band}"].units == "K" and np.array_equal(np.isfinite(temp), ok), "Thermal validity")
                if ok.any():
                    error = float(np.max(np.abs(expected[ok] - temp[ok])))
                    require(error < 0.0001, f"Thermal calibration {i}, band {band}")
                    max_error = max(max_error, error)
                status = np.full(DIM, 3, np.uint8)
                if cloud.get("granule_quality") == 0:
                    status[(quality == 0) & (mask == 0)] = 4
                    status[(quality == 0) & (mask >= 2)] = 1
                status[~ok | (int(r["operation_flag"]) != 0)] = 2
                status[count == 65534] = 0
                np.testing.assert_array_equal(ds[f"status{band}"][i], status)
                check_counts(r, status)
                usable &= status == 4
            require(usable.sum() == int(scan["all_bands_usable_cells"]), "Clear-band overlap")
    return max_error


def check_time(row, key, stamp, reference):
    fields = [row[key + suffix] for suffix in ("_utc", "_offset_s", "_age_s", "_later")]
    if stamp is None:
        require(fields == [""] * 4, f"Spurious {key} match")
        return
    delta = (stamp - reference).total_seconds()
    require(datetime.fromisoformat(fields[0]) == stamp and float(fields[1]) == delta
            and float(fields[2]) == -delta and int(fields[3]) == (delta > 0), f"{key} offsets")


def check_stations(folder):
    stations = read(folder, "station_coverage.csv")
    grid = Transformer.from_crs(4326, 32647, always_xy=True)
    placement = {}
    for s in stations:
        x, y = grid.transform(float(s["lon"]), float(s["lat"]))
        cell = round((1598500 - y) / 1000), round((x - 611500) / 1000)
        require(cell == (int(s["row"]), int(s["column"])) and all(0 <= i < 160 for i in cell),
                "Station placement")
        placement[s["station"]] = cell
    require(len(placement) == 6 and len(set(placement.values())) == 5
            and placement["bkp128t"] == placement["bkp78t"] == (81, 81), "Station identity")
    pm = {}
    for s in read(folder, "station_hours.csv"):
        t = datetime.fromisoformat(s["station_utc"])
        key = t, s["station_id"]
        require(key not in pm and (int(s["row"]), int(s["column"])) == placement[key[1]], "PM key")
        require(t == datetime.fromisoformat(s["source_label_ict"] + "+07:00")
                and s["averaging_anchor"] == "unconfirmed", "PM clock")
        require(s["pm_status"] == ("source_null" if s["pm25"] == "" else "reported"), "PM mask")
        pm[key] = s
    require(len(pm) == 10914 and sum(bool(s["pm25"]) for s in pm.values()) == 10258, "Station hours")
    require(float(pm[datetime(2026, 10, 14, 9, tzinfo=UTC), "bkp129t"]["pm25"]) == 0, "Lost PM zero")
    return placement, pm


def check_timeline(folder, orbits, scans):
    sites, pm = check_stations(folder)
    winds = {datetime.fromisoformat(w["valid_utc"]): w["wind_index"]
             for w in read(folder, "wind_hours.csv") if w["status"] == "usable"}
    thermal = {datetime.fromisoformat(s["band13_midpoint_utc"]): s for s in scans}
    candidates = read(folder, "station_orbits.csv")
    keyed = {(int(r["orbit_index"]), r["station_id"]): r for r in candidates}
    require(len(keyed) == len(candidates) == 3336 and len(orbits) == 556, "Station-orbit keys")
    paired, later, clear = 0, 0, 0
    with netCDF4.Dataset(folder / "modis.nc") as aod, netCDF4.Dataset(folder / "thermal.nc") as ahi:
        aod.set_auto_mask(False)
        for i, orbit in enumerate(orbits):
            t = datetime.fromisoformat(orbit["orbit_utc"])
            hour = datetime.fromtimestamp(((int(t.timestamp()) + 1799) // 3600) * 3600, UTC)
            require(datetime.fromisoformat(orbit["station_target_utc"]) == hour, "Station tie rule")
            check_time(orbit, "wind_valid", hour if hour in winds else None, t)
            require(winds.get(hour, "") == orbit["wind_index"], "Wind match")
            nearby = [s for s in thermal if abs((s - t).total_seconds()) <= 300]
            stamp = min(nearby, key=lambda s: (abs(s - t), s), default=None)
            check_time(orbit, "thermal", stamp, t)
            require(thermal[stamp]["thermal_index"] == orbit["thermal_index"] if stamp
                    else orbit["thermal_index"] == "", "Thermal match")
            require(orbit["aod_availability"] == "produced_later"
                    and (datetime.fromisoformat(orbit["production_utc"]) - t).total_seconds()
                    == int(orbit["production_lag_s"]) > 21600, "Delayed AOD")
            values = aod["aod550"][i]
            match_count = 0
            for site, (y, x) in sites.items():
                r = keyed[i, site]
                require((r["orbit_utc"], r["platform"], int(r["row"]), int(r["column"])) ==
                        (orbit["orbit_utc"], orbit["platform"], y, x), "Station-orbit location")
                require(r["wind_index"] == orbit["wind_index"] and r["thermal_index"] == orbit["thermal_index"],
                        "Station field indices")
                patch = values[y-1:y+2, x-1:x+2]
                n = int(np.isfinite(patch).sum())
                median = round(float(np.nanmedian(patch)), 4) if n >= 3 else None
                require(n == int(r["valid_cells"]) and (float(r["aod550"]) if r["aod550"] else None) == median,
                        "Station 3 by 3 patch")
                obs = pm.get((hour, site), {})
                require(obs.get("pm25", "") == r["pm25"] and obs.get("pm_status", "outside_archive") == r["pm_status"]
                        and obs.get("record_utc", "") == r["pm_record_utc"], "Station value or gap")
                check_time(r, "station", hour if r["pm25"] else None, t)
                if stamp:
                    j = int(r["thermal_index"])
                    good = all(ahi[f"status{band}"][j, y, x] == 4 for band in (11, 13, 15))
                    require(int(r["thermal_clear"]) == good, "Station thermal mask")
                else:
                    require(r["thermal_clear"] == "", "Unknown thermal status must remain blank")
                keep = n >= 3 and bool(r["pm25"])
                require(int(r["paired"]) == keep, "Pair eligibility")
                if keep:
                    require(stamp and hour in winds, "Missing context for a selected station pair")
                    match_count += 1
                    later += int(hour > t)
                    clear += int(r["thermal_clear"])
            require(match_count == int(orbit["station_matches"]), "Changed station matches")
            paired += match_count
    require((paired, later, clear) == (132, 34, 124), "Pair totals")
    selected = read(folder, "windows.csv")
    require(len(selected) == 35 and {int(r["orbit_index"]) for r in selected} ==
            {i for i, r in enumerate(orbits) if int(r["station_matches"])}, "Selected orbit coverage")
    for window in selected:
        orbit = orbits[int(window["orbit_index"])]
        require(orbit["thermal_nominal_utc"] == window["nominal_utc"] and
                orbit["station_matches"] == window["paired_sites"] and
                all(orbit[k] == window[k] for k in ("orbit_utc", "platform", "thermal_index", "wind_index")),
                "Window key mismatch")
    for stamp, expected in ((REFERENCE, (0.343, 12.1, 25.1)), ("2026-11-20T02:30:00Z", (0.026, 10.2, 22))):
        case = {r["station_id"]: r for r in candidates if r["orbit_utc"] == stamp and r["platform"] == "T"}
        require((float(case["bkp128t"]["aod550"]), float(case["bkp128t"]["pm25"]),
                 float(case["bkp78t"]["pm25"])) == expected, "Reference comparison")
    return paired, clear


def verify(folder=ROOT):
    n = checksums(folder)
    check_metadata(folder)
    print(f"Verified {n} file checksums", flush=True)
    orbits, scans = read(folder, "orbits.csv"), read(folder, "thermal_scans.csv")
    aod = check_modis(folder, orbits)
    temp_error = check_thermal(folder, scans)
    paired, clear = check_timeline(folder, orbits, scans)
    receiver = read(folder, "receiver_clocks.csv")
    require(len(receiver) == 4 and all(r["quantitative_join"] == "excluded" for r in receiver),
            "Unverified receiver joins")
    print(f"{aod} usable AOD cells, {paired} pairs, {clear} with clear thermal pixels", flush=True)
    print(f"October and November cases verified. Maximum calibration difference {temp_error:.8f} K", flush=True)
    wind_error = check_wind(folder)
    print(f"4,272 wind hours and 120 gaps verified. Maximum error {wind_error:.9f} m/s", flush=True)
    return dict(files=n, aod_cells=aod, pairs=paired, thermal_clear_pairs=clear,
                max_wind_error_ms=wind_error, max_thermal_error_K=temp_error)


if __name__ == "__main__":
    verify()
