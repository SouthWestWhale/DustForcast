"""Validate station, forecast target and point weather tables against saved source responses."""

import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from itertools import groupby
from math import cos, isfinite, radians, sin

from pyproj import Transformer

from . import ICT, asset, check, csv_bytes, rows, utc

SITES = ("bkp128t", "bkp118t", "bkp78t", "bkp129t", "bkp117t", "61t")
HOUR = timedelta(hours=1)
ORIGINAL_HOURLY = "b7f6b14e24ffe045802154d8427c52447e3fec41c4311c5a1476f4fc86c1ef93"


def as_utc(local):
    t = datetime.fromisoformat(local)
    check(t.tzinfo is None and t.minute == t.second == t.microsecond == 0, f"Expected ICT hour: {local}")
    return t.replace(tzinfo=ICT).astimezone(UTC)


def hourly_values(records):
    values, receipts = {}, {}
    repeats = 0
    for rec in records["pm"]:
        raw = json.loads(asset(rec, "json").read_bytes())
        batch = {}
        receipt = datetime.fromisoformat(rec["retrieved"])
        for station in raw["stations"]:
            site = station["stationID"]
            check(site in SITES and station["params"] == ["PM25"], f"Unexpected station or pollutant: {site}")
            for item in station["data"]:
                t = as_utc(item["DATETIMEDATA"])
                v = item["PM25"]
                check(v is None or (isfinite(v) and v >= 0), f"Invalid PM2.5: {site} {t}")
                key = (t, site)
                check(t <= receipt and key not in batch, f"Future or duplicate PM hour: {key}")
                if key in values:
                    check(values[key] == v, f"Conflicting PM reports: {key}")
                    repeats += 1
                batch[key] = values[key] = v
                receipts[key] = min(receipt, receipts.get(key, receipt))
        normalized = {}
        for r in rows(asset(rec, "csv").read_bytes()):
            t = datetime.fromisoformat(r["time_ict"])
            check(t.utcoffset() == ICT.utcoffset(None), "PM time offset")
            for site in SITES:
                check((t, site) not in normalized, "Duplicate normalized PM key")
                normalized[t, site] = float(r[site]) if r[site] else None
        check(normalized == batch, f"PM normalization: {rec['key']}")
        check(
            [min(batch)[0], max(batch)[0]] == [datetime.fromisoformat(rec[k]) for k in ("start", "end")],
            f"PM time bounds: {rec['key']}",
        )
    return values, receipts, repeats


def weather_values(records):
    weather = {}
    for kind, label in (("reanalysis", "archive"), ("wind", "forecast")):
        (rec,) = records[kind]
        raw = json.loads(asset(rec, "json").read_bytes())
        columns = [
            "time",
            "wind_speed_10m",
            "wind_direction_10m",
            "relative_humidity_2m",
            "precipitation",
            "boundary_layer_height",
        ]
        check(raw["utc_offset_seconds"] == 25200 and raw["timezone"] == "Asia/Bangkok", "Weather clock")
        check(
            [raw["hourly_units"][k] for k in columns] == ["iso8601", "m/s", "°", "%", "mm", "m"],
            "Weather units",
        )
        data = zip(*(raw["hourly"][k] for k in columns), strict=True)
        for item, saved in zip(data, rows(asset(rec, "csv").read_bytes()), strict=True):
            local, *v = item
            check(saved["time"] == local and [float(saved[k]) for k in columns[1:]] == v, "Weather CSV")
            t = as_utc(local)
            speed, angle, rh, rain, depth = v
            check(
                all(isfinite(x) for x in v)
                and min(speed, angle, rh, rain, depth) >= 0
                and angle <= 360
                and rh <= 100
                and t not in weather,
                f"Point weather at {t}",
            )
            weather[t] = label, list(map(float, v)), datetime.fromisoformat(rec["retrieved"])
    return weather


def station_cells(records):
    data = json.loads(asset(records["stations"][0], "json").read_bytes())["stations"]
    grid = Transformer.from_crs(4326, 32647, always_xy=True)
    sites = {}
    for s in data:
        key = s["stationID"]
        if key in SITES:
            lat, lon = float(s["lat"]), float(s["long"])
            x, y = grid.transform(lon, lat)
            i, j = int((1599000 - y) // 1000), int((x - 611000) // 1000)
            check(0 <= i < 160 and 0 <= j < 160 and key not in sites, f"Station placement: {key}")
            sites[key] = {"station": key, "name": s["nameEN"], "lat": lat, "lon": lon, "row": i, "column": j}
    check(set(sites) == set(SITES), "Missing station coordinates")
    return sites


def gaps(hours, pm, station):
    result = []
    for missing, group in groupby(hours, key=lambda t: pm.get((t, station)) is None):
        if missing:
            span = list(group)
            flag = "leading" if span[0] == hours[0] else "trailing" if span[-1] == hours[-1] else "internal"
            result.append(
                {
                    "station": station,
                    "gap": flag,
                    "first_utc": utc(span[0]),
                    "last_utc": utc(span[-1]),
                    "hours": len(span),
                    "source_nulls": sum((t, station) in pm for t in span),
                }
            )
    return result


def display_row(t, pm, weather, coverage, local_day):
    local = t.astimezone(ICT)
    day = (local if local_day else t).date().isoformat()
    layer = coverage.get(day, {})
    label, vals, _ = weather[t]
    fields = ("wind_m_s", "wind_from_deg", "rh_pct", "rain_mm", "boundary_layer_m")
    return {
        "time_ICT": local.isoformat(timespec="minutes"),
        **{s: float(pm[t, s]) if pm.get((t, s)) is not None else None for s in SITES},
        **dict(zip(fields, vals, strict=True)),
        "weather_source": label,
        "daily_aod_display": layer.get("aod_path", ""),
        "daily_viirs_display": layer.get("viirs_path", ""),
    }


def audit_stations(records, tables, summary, files):
    pm, receipts, repeats = hourly_values(records)
    weather = weather_values(records)
    sites = station_cells(records)
    station = {}
    for r in tables["stations"]:
        t, s = datetime.fromisoformat(r["utc"]), r["station"]
        check(t.utcoffset() == timedelta(0) and (t, s) not in station, f"Invalid station key {s} {t}")
        station[t, s] = r
        for field in ("lat", "lon", "row", "column"):
            check(float(r[field]) == sites[s][field], f"Station {s} {field}")
        for h in (0, 1, 3, 6):
            name = f"pm25_t{h}" if h else "pm25"
            value = float(r[name]) if r[name] else None
            check(value == pm.get((t + h * HOUR, s)), f"{s} {name} mismatch at {t}")
        label, (speed, angle, rh, rain, depth), _ = weather[t]
        expected = [-speed * sin(radians(angle)), -speed * cos(radians(angle)), rh, rain, depth]
        check(label == r["weather_source"], f"Weather endpoint at {t}")
        for k, v in zip(("u10", "v10", "rh_pct", "rain_mm", "boundary_layer_m"), expected):
            check(abs(float(r[k]) - v) <= 0.00005001, f"Station weather {k} at {t}")
    times = sorted({t for t, _ in station})
    check(
        times[-1] - times[0] == (len(times) - 1) * HOUR
        and len(station) == len(times) * len(SITES)
        and set(pm) <= set(station),
        "Incomplete station time axis",
    )
    first, last = min(pm)[0], max(pm)[0]
    hours = [t for t in times if first <= t <= last]
    spans = []
    for site, meta in sites.items():
        valid = [t for t in hours if pm.get((t, site)) is not None]
        missing = gaps(hours, pm, site)
        spans.extend(missing)
        meta.update(
            first_utc=utc(valid[0]),
            last_utc=utc(valid[-1]),
            hours=len(hours),
            reported=len(valid),
            missing=len(hours) - len(valid),
            internal_missing=sum(g["hours"] for g in missing if g["gap"] == "internal"),
            zero_readings=sum(pm[t, site] == 0 for t in valid),
            min_pm25=min(pm[t, site] for t in valid),
            max_pm25=max(pm[t, site] for t in valid),
        )
        for h in (1, 3, 6):
            meta[f"pairs_{h}h"] = sum(pm.get((t + h * HOUR, site)) is not None for t in valid)
    files["station_coverage.csv"] = csv_bytes(list(sites.values()))
    files["station_gaps.csv"] = csv_bytes(spans)
    coverage = {r["day"]: r for r in tables["coverage"]}
    old = [display_row(t, pm, weather, coverage, True) for t in times]
    new = [display_row(t, pm, weather, coverage, False) for t in times]
    check(sha256(csv_bytes(old)).hexdigest() == ORIGINAL_HOURLY, "Cannot reproduce original hourly.csv")
    files["hourly_utc.csv"] = csv_bytes(new)
    summary["ground"] = {
        "station_rows": len(station),
        "repeated_identical_reports": repeats,
        "pm_hours": len(hours),
        "pm_values": sum(v is not None for v in pm.values()),
        "pm_missing": len(hours) * len(sites) - sum(v is not None for v in pm.values()),
        "before_pm_window": sum(t < hours[0] for t, s in station),
        "first_utc": utc(hours[0]),
        "last_utc": utc(hours[-1]),
        "pm_received_by_own_hour": sum(v is not None and receipts[t, s] <= t for (t, s), v in pm.items()),
        "weather_received_by_own_hour": sum(weather[t][2] <= t for t in times),
        "weather_hours": Counter(weather[t][0] for t in times),
        "complete_pairs": {h: sum(site[f"pairs_{h}h"] for site in sites.values()) for h in (1, 3, 6)},
        "complete_all_horizons": sum(
            all(r[k] for k in ("pm25", "pm25_t1", "pm25_t3", "pm25_t6")) for r in station.values()
        ),
        "links_changed": {
            k: sum(a[k] != b[k] for a, b in zip(old, new))
            for k in ("daily_aod_display", "daily_viirs_display")
        },
        "hourly_rows_changed": sum(a != b for a, b in zip(old, new)),
    }
    return sites, station, receipts
