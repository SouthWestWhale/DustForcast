"""Interpolate eastward and northward ERA5 samples, retaining missing hours and source grid."""

from datetime import UTC, datetime, timedelta
import shutil

import netCDF4
import numpy as np

from audit import asset, check, utc
from science import LAT, LON
from .grid import MISSING, USABLE, field, grid, quality

COMPONENTS = ("u10", "v10", "u100", "v100")
START = datetime(2026, 6, 15, tzinfo=UTC)


def interval(axis, target):
    check(np.all(np.diff(axis) > 0) and np.all((axis[0] <= target) & (target <= axis[-1])),
          "Wind coordinates must be increasing and enclose the entire target grid")
    i = np.clip(np.searchsorted(axis, target, side="right") - 1, 0, len(axis) - 2)
    return i, (target - axis[i]) / (axis[i + 1] - axis[i])


def weights(lat, lon, y, x):
    i, fy = interval(lat, y)
    j, fx = interval(lon, x)
    return [(i, j, (1 - fx) * (1 - fy)), (i, j + 1, fx * (1 - fy)),
            (i + 1, j, (1 - fx) * fy), (i + 1, j + 1, fx * fy)]


def interpolate(values, stencil):
    # A missing node matters only when its weight is positive. No extrapolation or gap filling.
    return sum(np.where(w == 0, 0, values[..., i, j] * w) for i, j, w in stencil).astype("f4")


def build_wind(folder, record):
    original = folder / "era5_source.nc"
    shutil.copyfile(asset(record, "nc"), original)
    hours = []
    with netCDF4.Dataset(original) as src:
        check(src["time"].units == "hours since 2026-06-15 00:00:00 UTC", "ERA5 time origin")
        np.testing.assert_array_equal(src["time"][:], np.arange(4392))
        times = [START + timedelta(hours=i) for i in range(len(src["time"]))]
        lat, lon = src["lat"][:].data, src["lon"][:].data
        np.testing.assert_array_equal(lat, np.arange(12.75, 15, 0.5))
        np.testing.assert_array_equal(lon, np.arange(99.75, 102, 0.5))
        stencil = weights(lat, lon, LAT, LON)
        fields = {}
        for name in COMPONENTS:
            v = src[name]
            check(v.units == "m s-1" and v.dimensions == ("time", "lat", "lon"), f"Wind schema {name}")
            fields[name] = v[:].filled(np.nan)
        valid = np.isfinite(fields["u10"]).all(axis=(1, 2))
        for name, data in fields.items():
            check(np.all(np.isfinite(data) == valid[:, None, None]), f"Unexpected partial winds {name}")
        with grid(folder / "wind.nc", "C3S / ECMWF ERA5 via Open-Meteo, Earth-relative components",
                  "https://open-meteo.com/en/docs/historical-weather-api",
                  {"time": (times, "ERA5 valid time UTC")}) as ds:
            ds.source_file = original.name
            ds.source_spacing_degrees = 0.5
            ds.method = "Bilinear in latitude and longitude, each component and height independently"
            ds.license = "https://creativecommons.org/licenses/by/4.0/"
            status = quality(ds, "wind_status", "time")
            for name in COMPONENTS:
                target = field(ds, name, "time", "f4", "m s-1", src[name].long_name)
                target.standard_name = "eastward_wind" if name[0] == "u" else "northward_wind"
                target.height_m = int(name[1:])
                target.ancillary_variables = "wind_status"
            for i in range(0, len(times), 24):
                sl = slice(i, i + 24)
                for name, data in fields.items():
                    ds[name][sl] = interpolate(data[sl], stencil)
                status[sl] = np.broadcast_to(np.where(valid[sl, None, None], USABLE, MISSING),
                                             (len(times[sl]), 160, 160))
        for i, t in enumerate(times):
            hours.append(dict(wind_index=i, valid_utc=utc(t), status="usable" if valid[i] else "missing",
                              usable_cells=25600 if valid[i] else 0, issue_utc="", production_utc="",
                              publication_utc="", source_receipt_utc="", derived_record_utc=utc(
                                  datetime.fromisoformat(record["retrieved"]))))
    return hours
