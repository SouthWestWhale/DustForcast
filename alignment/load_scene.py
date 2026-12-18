"""Run from an extracted release. Print the October reference and a new clear November scene."""

import csv
from pathlib import Path

import netCDF4
import numpy as np

HERE = Path(__file__).resolve().parent


def rows(name):
    with (HERE / name).open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def load(orbit_utc, platform):
    orbit, = [r for r in rows("orbits.csv") if (r["orbit_utc"], r["platform"]) == (orbit_utc, platform)]
    if not orbit["thermal_index"] or not orbit["wind_index"]:
        raise ValueError("Choose a reference with both thermal and wind matches")
    a, t, w = (int(orbit[k]) for k in ("orbit_index", "thermal_index", "wind_index"))
    with (netCDF4.Dataset(HERE / "modis.nc") as modis,
          netCDF4.Dataset(HERE / "thermal.nc") as thermal,
          netCDF4.Dataset(HERE / "wind.nc") as wind):
        aod = modis["aod550"][a].filled(np.nan)
        status = thermal["status13"][t].data
        bt13 = np.where(status == 4, thermal["bt13"][t].filled(np.nan), np.nan)
        vectors = {k: wind[k][w].filled(np.nan) for k in ("u10", "v10", "u100", "v100")}
        x, y = modis["x"][:].data, modis["y"][:].data
    stations = [r for r in rows("station_orbits.csv") if int(r["orbit_index"]) == a and r["paired"] == "1"]
    return orbit, x, y, aod, bt13, status, vectors, stations


if __name__ == "__main__":
    for ref in ("2026-10-24T01:20:00Z", "2026-11-20T02:30:00Z"):
        orbit, x, y, aod, bt13, status, wind, stations = load(ref, "T")
        patch = aod[80:83, 80:83]
        median = np.nanmedian(patch) if np.isfinite(patch).sum() >= 3 else np.nan
        print(ref, "cell [81, 81], x/y in m", x[81], y[81], "median AOD", round(float(median), 4))
        print("Band 13 status", status[81, 81], "K", bt13[81, 81], "offset s", orbit["thermal_offset_s"])
        print("Wind m/s", {k: round(float(v[81, 81]), 3) for k, v in wind.items()},
              "offset s", orbit["wind_valid_offset_s"])
        for s in stations:
            if s["row"] == s["column"] == "81":
                print(s["station_id"], s["station_utc"], s["pm25"], "ug/m3, offset s", s["station_offset_s"])
