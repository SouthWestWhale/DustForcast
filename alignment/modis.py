"""Keep NASA source counts, QA and the frozen screening rules on the common grid."""

from datetime import UTC, datetime

import netCDF4
import numpy as np
from pyhdf.SD import SD

from audit import ROOT, asset, check, utc
from audit.grids import grid_coordinates, read_source, source_indices
from . import digest, table
from .grid import USABLE, aerosol_status, counts, field, grid, quality, surface_status

DOIS = "https://doi.org/10.5067/MODIS/MCD19A2.061 https://doi.org/10.5067/MODIS/MYD11A1.061"


def schema(ds):
    field(ds, "aod550", "orbit", "f4", "1", "Screened aerosol optical depth at 550 nm")
    field(ds, "aod_count", "orbit", "i2", "1", "Optical_Depth_055 before screening, -28672 fill")
    field(ds, "aod_qa", "orbit", "u2", "1", "MCD19A2 AOD_QA, zero fill")
    quality(ds, "aod_status", "orbit")
    ds["aod550"].ancillary_variables = "aod_status aod_qa"
    ds.createVariable("platform", "S1", ("orbit",)).long_name = "T Terra or A Aqua"
    for k in ("aod", "lst"):
        v = ds.createVariable(k + "_present", "u1", ("day",), fill_value=False)
        v.units, v.long_name = "1", f"Daily {k} file present (1) or absent (0)"
    for part in ("day", "night"):
        suffix = "_" + part
        v = field(ds, "lst" + suffix, "day", "f4", "K", f"Screened Aqua {part} land surface temperature")
        v.ancillary_variables = "lst_status" + suffix + " qc" + suffix
        field(ds, "lst_count" + suffix, "day", "u2", "1", "Unscreened LST count, zero fill")
        field(ds, "qc" + suffix, "day", "u1", "1", f"MYD11A1 QC_{part.title()} when lst_present=1")
        field(ds, "view" + suffix, "day", "f4", "h", "Screened decimal local solar hour")
        quality(ds, "lst_status" + suffix, "day")


def build_modis(folder, records):
    daily, orbits = table("daily"), table("orbits")
    dates = [datetime.fromisoformat(d["utc_day"]).replace(tzinfo=UTC) for d in daily]
    times = [datetime.fromisoformat(o["orbit_utc"]) for o in orbits]
    day_index = {d["utc_day"]: n for n, d in enumerate(daily)}
    sources, coverage, geometry = [], [], {}
    with grid(folder / "modis.nc", "NASA MCD19A2.061 and MYD11A1.061, nearest source pixel", DOIS,
              {"day": (dates, "UTC product date label, not an observation time"),
               "orbit": (times, "MAIAC orbit stamp, approximate UTC")}) as ds:
        schema(ds)
        ds.native_resolution_km = 1
        for k in ("aod", "lst"):
            ds[k + "_present"][:] = [bool(d[k + "_source"]) for d in daily]
        for i, d in enumerate(daily):
            if not d["lst_source"]:
                for part in ("day", "night"):
                    for field_name in ("lst_count", "qc", "lst_status", "view", "lst"):
                        ds[field_name + "_" + part][i] = np.nan if field_name in ("view", "lst") else 0
                    coverage.append(dict(day_index=i, utc_day=d["utc_day"], phase=part, source="",
                                         **counts(np.zeros((160, 160), "u1"))))
        n = 0
        for rec in records:
            with netCDF4.Dataset(asset(rec, "nc")) as src:
                src.set_auto_mask(False)
                xy = grid_coordinates(src)
                j = 0
                for source in rec["source"]:
                    name = source["id"]
                    day = datetime.strptime(name[9:16], "%Y%j").date().isoformat()
                    i = day_index[day]
                    kind = "aod" if name.startswith("MCD19A2") else "lst"
                    check(daily[i][kind + "_source"] == name, "NASA source mismatch")
                    path = ROOT / "local" / (name + ".hdf")
                    check(digest(path) == source["sha256"], f"Changed {name}")
                    hdf = SD(str(path))
                    try:
                        meta = hdf.attributes()["StructMetadata.0"]
                        if meta not in geometry:
                            geometry[meta] = source_indices(meta, xy)
                        coords = geometry[meta]
                        if kind == "lst":
                            check(src["day"][j] == dates[i].timestamp(), f"LST day {day}")
                            for part in ("day", "night"):
                                raw, attr = read_source(hdf, f"LST_{part.title()}_1km", coords)
                                qc, value = src["qc_" + part][j], src["lst_" + part][j]
                                status = surface_status(qc, raw, attr["_FillValue"], value)
                                check((status == USABLE).sum() == int(daily[i][f"lst_{part}_cells"]),
                                      f"LST count {day} {part}")
                                for field_name in ("qc", "lst", "view"):
                                    key = field_name + "_" + part
                                    ds[key][i] = src[key][j]
                                ds["lst_count_" + part][i] = raw
                                ds["lst_status_" + part][i] = status
                                coverage.append(dict(day_index=i, utc_day=day, phase=part, source=name,
                                                     **counts(status)))
                            j += 1
                        else:
                            raw, attr = read_source(hdf, "Optical_Depth_055", coords)
                            for sample in raw:
                                orbit = orbits[n]
                                k = int(orbit["slice_index"])
                                check(orbit["source"] == name and orbit["grid_key"] == rec["key"]
                                      and times[n].timestamp() == src["orbit"][k], "Orbit order")
                                qa, value = src["aod_qa"][k], src["aod550"][k]
                                status = aerosol_status(qa, value)
                                check((status == USABLE).sum() == int(orbit["usable_cells"]), "AOD count")
                                ds["platform"][n] = src["platform"][k]
                                ds["aod_count"][n], ds["aod_qa"][n] = sample, qa
                                ds["aod550"][n], ds["aod_status"][n] = value, status
                                orbit.update(orbit_index=n, **counts(status))
                                n += 1
                    finally:
                        hdf.end()
                    sources.append(dict(source_id=name, sha256=source["sha256"], native_km=1,
                                        product_day=day, scale=attr["scale_factor"], fill=attr["_FillValue"],
                                        valid_min=attr["valid_range"][0], valid_max=attr["valid_range"][1],
                                        production_utc=daily[i][kind + "_production_utc"],
                                        publication_utc="", source_receipt_utc="",
                                        grid_record_utc=utc(datetime.fromisoformat(rec["retrieved"])),
                                        grid_key=rec["key"], grid_sha256=rec["files"]["nc"]["sha256"]))
    check(n == 556 and len(coverage) == 366 and len(sources) == 355, "Incomplete MODIS conversion")
    return orbits, sources, sorted(coverage, key=lambda d: (d["day_index"], d["phase"]))
