"""Map NOAA cloud classes to the same native pixels as the three calibrated AHI bands."""

from datetime import datetime
import json
from pathlib import Path
import struct

import netCDF4
import numpy as np
from pyproj import Transformer

from audit import asset, check, utc
from audit.ahi import check_segment
from science import LAT, LON
from thermal import decode_segment
from . import BANDS, CACHE, NOAA, ORIGINAL, digest, json_bytes, scans, segment_key, table
from .clouds import ROWS, COLS, marker, prefix
from .grid import USABLE, counts, field, grid, quality, thermal_status


def cloud_subset(t, row, col, projection):
    """Use zero-based full-disk HSD indices after checking the Level 2 pixel coordinates."""
    path = marker(t)
    info = json.loads(path.read_bytes())
    check(info["nominal_utc"] == utc(t), "Cloud receipt timestamp")
    if info["status"] == "absent":
        check(info["query"].endswith(prefix(t)), "Cloud listing mismatch")
        return np.full(row.shape, -128, "i1"), np.full(row.shape, -128, "i1"), info
    subset = path.with_suffix(".npz")
    check(info["status"] == "available" and info["url"].startswith(NOAA + prefix(t))
          and digest(subset) == info["subset_sha256"], "Cloud identity or hash")
    check(info["rows"] == [ROWS.start, ROWS.stop] and info["columns"] == [COLS.start, COLS.stop]
          and ROWS.start <= row.min() <= row.max() < ROWS.stop
          and COLS.start <= col.min() <= col.max() < COLS.stop, "Cloud subset bounds")
    sublon, fx, fy, ox, oy, distance, a, b = struct.unpack_from("<dIIffddd", projection, 3)
    h = (distance - a) * 1000
    geos = f"+proj=geos +sweep=y +lon_0={sublon} +a={a*1000} +b={b*1000} +h={h}"
    r, c = np.mgrid[ROWS, COLS]
    lon, lat = Transformer.from_crs(geos, 4326, always_xy=True).transform(
        np.radians((c + 1 - ox) * 65536 / fx) * h, np.radians((oy - 1 - r) * 65536 / fy) * h)
    with np.load(subset, allow_pickle=False) as data:
        for name, ref in (("Latitude", lat), ("Longitude", lon)):
            np.testing.assert_allclose(data[name], ref, rtol=0, atol=1e-5)
            info["max_abs_" + name.lower() + "_error_deg"] = float(np.max(np.abs(data[name] - ref)))
        index = row - ROWS.start, col - COLS.start
        return data["CloudMask"][index], data["CloudMaskQualFlag"][index], info


def read_band(t, band):
    key = segment_key(t, band)
    path = CACHE / Path(key).name
    receipt = json.loads(path.with_suffix(".json").read_bytes())
    check(receipt["url"] == NOAA + key and receipt["bytes"] == path.stat().st_size
          and receipt["sha256"] == digest(path), f"Changed segment {key}")
    raw = path.read_bytes()
    kelvin, count, row, col, headers = decode_segment(raw, band)
    temp = kelvin.astype("f4")
    record = check_segment(raw, receipt, t, band, LON, LAT, temp)
    check(datetime.fromisoformat(record["created_utc"]) <= datetime.fromisoformat(receipt["received_utc"]),
          "Receipt before production")
    depth, error, outside = struct.unpack_from("<HHH", headers[5], 13)
    check((error, outside) == (65535, 65534), "HSD count sentinels")
    check(struct.unpack_from("<H", headers[10], 5)[0] == 0, f"Review HSD error lines {key}")
    record.update(product="AHI-L1b-FLDK", native_km_at_nadir=2, source_id=path.name,
                  wavelength_um=struct.unpack_from("<d", headers[5], 5)[0], valid_bits=depth,
                  operation_flag=headers[1][78], flags_hex=headers[1][78:82].hex(),
                  url=receipt["url"], source_bytes=receipt["bytes"], s3_etag=receipt["s3_etag"],
                  s3_modified_utc=receipt["s3_modified_utc"], publication_utc="",
                  cache_receipt_utc=receipt["received_utc"],
                  first_receipt_utc=receipt["received_utc"] if t not in ORIGINAL else "")
    names = ("gain", "intercept", "c0", "c1", "c2", "speed_of_light", "planck", "boltzmann")
    coefficients = struct.unpack_from("<5d", headers[5], 19) + struct.unpack_from("<3d", headers[5], 83)
    record.update(zip(names, coefficients, strict=True))
    return temp, count, row, col, headers[3], record


def build_thermal(folder, reference):
    times = scans()
    thermal, segments, clouds = [], [], []
    original = {(r["nominal_utc"], int(r["band"])): r for r in table("ahi_segments")}
    with (netCDF4.Dataset(asset(reference, "nc")) as old,
          grid(folder / "thermal.nc", "JMA Himawari-9 AHI and NOAA Enterprise Cloud Mask",
               "https://registry.opendata.aws/noaa-himawari/",
               {"time": (times, "Nominal AHI scan start UTC")}) as ds):
        ds.native_resolution_km_at_nadir = 2
        ds.method = "Nearest HSD pixel with nominal navigation, no parallax correction"
        for axis in ("row", "column"):
            field(ds, "ahi_" + axis, None, "i2", "1", "Zero-based native full-disk " + axis)
        cls = field(ds, "cloud_mask", "time", "i1", "1", "NOAA AHI-CMSK CloudMask, -128 missing")
        cls.flag_values = np.array([0, 1, 2, 3], dtype="i1")
        cls.flag_meanings = "clear probably_clear probably_cloudy cloudy"
        field(ds, "cloud_quality", "time", "i1", "1", "NOAA CloudMaskQualFlag, -128 missing")
        for band in BANDS:
            field(ds, f"count{band}", "time", "u2", "1", f"HSD band {band} count, 65535 error, 65534 outside")
            v = field(ds, f"bt{band}", "time", "f4", "K", f"Band {band} brightness temperature before cloud screening")
            v.ancillary_variables = f"status{band} cloud_mask cloud_quality"
            quality(ds, f"status{band}", "time")
        for i, t in enumerate(times):
            channels = []
            for band in BANDS:
                temp, count, row, col, projection, record = read_band(t, band)
                if i == 0 and band == BANDS[0]:
                    ds["ahi_row"][:], ds["ahi_column"][:] = row, col
                    geometry = row, col, projection
                check(np.array_equal(geometry[0], row) and np.array_equal(geometry[1], col)
                      and geometry[2] == projection, "HSD geometry changed")
                if t in ORIGINAL:
                    prior = original[utc(t), band]
                    check(all(str(record[k]) == v for k, v in prior.items()), "Reference HSD audit differs")
                    np.testing.assert_array_equal(old[f"bt{band}"][ORIGINAL.index(t)].filled(np.nan), temp)
                if band == BANDS[0]:
                    mask, flag, info = cloud_subset(t, row, col, projection)
                    ds["cloud_mask"][i], ds["cloud_quality"][i] = mask, flag
                    clouds.append(info)
                if info["status"] == "available":
                    check(info["start_utc"] <= record["segment_start_utc"]
                          and record["segment_end_utc"] <= info["end_utc"], "Cloud scan mismatch")
                status = thermal_status(count, temp, mask, flag, record["operation_flag"],
                                        info.get("granule_quality", -1))
                ds[f"count{band}"][i], ds[f"bt{band}"][i], ds[f"status{band}"][i] = count, temp, status
                record.update(thermal_index=i, **counts(status))
                segments.append(record)
                channels.append(status == USABLE)
                if band == 13:
                    start = datetime.fromisoformat(record["segment_start_utc"])
                    end = datetime.fromisoformat(record["segment_end_utc"])
            midpoint = start + (end - start) / 2
            thermal.append(dict(thermal_index=i, nominal_utc=utc(t), band13_start_utc=utc(start),
                                band13_end_utc=utc(end), band13_midpoint_utc=utc(midpoint),
                                latest_band_production_utc=max(s["created_utc"] for s in segments[-3:]),
                                original_grid_record_utc=utc(datetime.fromisoformat(reference["retrieved"]))
                                if t in ORIGINAL else "",
                                latest_band_cache_receipt_utc=max(s["cache_receipt_utc"] for s in segments[-3:]),
                                cloud_product=info["status"], cloud_production_utc=info.get("production_utc", ""),
                                cloud_receipt_utc=info.get("received_utc", ""),
                                all_bands_usable_cells=int(np.logical_and.reduce(channels).sum())))
    (folder / "cloud_sources.json").write_bytes(json_bytes(clouds))
    return thermal, segments
