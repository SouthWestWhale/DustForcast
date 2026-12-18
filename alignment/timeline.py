"""Retrospective UTC joins with explicit gaps, later observations and unverified clocks."""

from datetime import datetime, timedelta
import json

import netCDF4
import numpy as np

from audit import asset, check, utc
from audit.grids import nearest_hour, patch_stats
from audit.stations import as_utc, hourly_values, station_cells
from . import BANDS, table

THERMAL_WINDOW = timedelta(minutes=5)
HOURLY_WINDOW = timedelta(minutes=30)


def nearest(t, times, window):
    best = min(times, key=lambda s: (abs(s - t), s), default=None)
    return best if best is not None and abs(best - t) <= window else None


def timing(prefix, reference, matched):
    delta = (matched - reference).total_seconds() if matched else None
    return {prefix + "_utc": utc(matched) if matched else "",
            prefix + "_offset_s": delta if matched else "",
            prefix + "_age_s": -delta if delta else (0 if matched else ""),
            prefix + "_later": int(delta > 0) if matched else ""}


def ground(records):
    sites = station_cells(records)
    locations = {s["station"]: s for s in table("station_coverage")}
    for site, cell in sites.items():
        ref = locations[site]
        check((cell["row"], cell["column"]) == (int(ref["row"]), int(ref["column"])),
              f"Changed station placement {site}")
    values, receipts, _ = hourly_values(records)
    labels = {}
    for rec in records["pm"]:
        batch = json.loads(asset(rec, "json").read_bytes())
        for station in batch["stations"]:
            for entry in station["data"]:
                label = entry["DATETIMEDATA"]
                key = as_utc(label), station["stationID"]
                if datetime.fromisoformat(rec["retrieved"]) == receipts[key]:
                    labels[key] = label, rec["key"]
    rows = {}
    for key in sorted(values):
        hour, site = key
        value = values[key]
        label, source = labels[key]
        cell = sites[site]
        rows[key] = dict(station_id=site, row=cell["row"], column=cell["column"], source_label_ict=label,
                         station_utc=utc(hour), pm25=value if value is not None else "",
                         pm_status="source_null" if value is None else "reported", source_key=source,
                         averaging_anchor="unconfirmed", production_utc="", publication_utc="",
                         record_utc=utc(receipts[key]))
    check(len(rows) == 10914 and sum(v is not None for v in values.values()) == 10258, "Ground coverage")
    return sites, rows


def align(folder, orbits, thermal, winds, sites, station):
    wind_by_time = {datetime.fromisoformat(w["valid_utc"]): w for w in winds if w["status"] == "usable"}
    thermal_by_time = {datetime.fromisoformat(r["band13_midpoint_utc"]): r for r in thermal}
    pairs = {(p["orbit_utc"], p["platform"], p["station_id"]): p for p in table("pairs")}
    results = []
    with netCDF4.Dataset(folder / "modis.nc") as modis, netCDF4.Dataset(folder / "thermal.nc") as ahi:
        modis.set_auto_mask(False)
        ahi.set_auto_mask(False)
        for orbit in orbits:
            ref = datetime.fromisoformat(orbit["orbit_utc"])
            hour = nearest_hour(ref)
            check(abs(hour - ref) <= HOURLY_WINDOW, "Station hour outside window")
            valid = hour if hour in wind_by_time else None
            bt = nearest(ref, thermal_by_time, THERMAL_WINDOW)
            scan = thermal_by_time[bt] if bt else None
            orbit.update(source_label=ref.strftime("%Y%j%H%M") + orbit["platform"],
                         aod_age_s=0, aod_availability="produced_later",
                         station_target_utc=utc(hour), **timing("wind_valid", ref, valid),
                         wind_index=wind_by_time[valid]["wind_index"] if valid else "",
                         wind_availability="unknown" if valid else "unmatched",
                         **timing("thermal", ref, bt), thermal_index=scan["thermal_index"] if bt else "",
                         thermal_nominal_utc=scan["nominal_utc"] if bt else "",
                         thermal_availability="produced_later" if bt else "unmatched")
            check(ref < datetime.fromisoformat(orbit["production_utc"]), "Unexpected AOD availability")
            if bt:
                check(ref < datetime.fromisoformat(scan["latest_band_production_utc"]), "Thermal availability")
                j = int(scan["thermal_index"])
                usable = np.logical_and.reduce([ahi[f"status{b}"][j] == 4 for b in BANDS])
            aod = modis["aod550"][int(orbit["orbit_index"])]
            for site, location in sites.items():
                row, col = location["row"], location["column"]
                n, median = patch_stats(aod, row, col)
                pm = station.get((hour, site))
                observed = pm is not None and pm["pm_status"] == "reported"
                paired = observed and median is not None
                result = dict(orbit_index=orbit["orbit_index"], orbit_utc=orbit["orbit_utc"],
                              platform=orbit["platform"], station_id=site, row=row, column=col,
                              valid_cells=n, aod550=median if median is not None else "",
                              station_target_utc=utc(hour), **timing("station", ref, hour if observed else None),
                              pm25=pm["pm25"] if observed else "", pm_status=pm["pm_status"] if pm else "outside_archive",
                              pm_record_utc=pm["record_utc"] if pm else "",
                              pm_availability="unknown" if observed else "unmatched",
                              thermal_index=orbit["thermal_index"], thermal_clear=int(usable[row, col]) if bt else "",
                              wind_index=orbit["wind_index"], paired=int(paired))
                if paired:
                    prior = pairs.pop((orbit["orbit_utc"], orbit["platform"], site))
                    check((n, median, float(pm["pm25"]), utc(hour), result["station_offset_s"], pm["record_utc"])
                          == (int(prior["valid_cells"]), float(prior["aod550"]), float(prior["pm25"]),
                              prior["station_utc"], 60 * int(prior["offset_minutes"]), prior["pm_record_utc"]),
                          f"Retrospective pair changed {site} {ref}")
                results.append(result)
    check(len(results) == 3336 and not pairs, "Missing station candidate or paired measurement")
    return results
