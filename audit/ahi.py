"""Explicit online recheck of the 15 original Himawari segments. No raw files retained."""

import argparse
import bz2
import struct
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from urllib.request import urlopen

import netCDF4
import numpy as np
from pyproj import Transformer

from . import asset, check, csv_bytes, inventory, output, utc

MJD_ZERO = datetime(1858, 11, 17, tzinfo=UTC)


def download(source):
    url = source["url"]
    check(url.startswith("https://noaa-himawari9.s3.amazonaws.com/AHI-L1b-FLDK/"), "Unexpected host")
    with urlopen(url, timeout=45) as response:
        raw = response.read(8_000_000)
    check(sha256(raw).hexdigest() == source["sha256"], f"Source hash mismatch: {url}")
    return raw


def check_segment(raw, source, stamp, band, lon, lat, exported):
    """Decode the HSD v1.3 header blocks and compare calibrated counts with the release."""
    data = bz2.decompress(raw)
    offset = 0
    header = {}
    for number in range(1, 12):
        check(data[offset] == number, "HSD header order")
        (length,) = struct.unpack_from("<I" if number == 10 else "<H", data, offset + 1)
        header[number] = data[offset : offset + length]
        offset += length
    slot, begin, end, created = struct.unpack_from("<H3d", header[1], 44)
    start, stop, made = [MJD_ZERO + timedelta(days=t) for t in (begin, end, created)]
    check(slot == int(stamp.strftime("%H%M")) and stamp <= start < stop <= made, "HSD timing")
    bits, width, height, compression = struct.unpack_from("<HHHB", header[2], 3)
    check((bits, compression) == (16, 0), "HSD counts")
    sublon, fx, fy, ox, oy, distance, a, b = struct.unpack_from("<dIIffddd", header[3], 3)
    channel, wavelength, depth, bad, space, gain, intercept = struct.unpack_from("<HdHHHdd", header[5], 3)
    coeff = struct.unpack_from("<3d", header[5], 35)
    c, h, k = struct.unpack_from("<3d", header[5], 83)
    total, segment, first_line = struct.unpack_from("<BBH", header[7], 3)
    check((total, segment, channel) == (10, 4, band), "Unexpected segment or band")
    # Use the nominal navigation in the file, as in this release. No cloud parallax correction.
    alt = (distance - a) * 1000
    proj = f"+proj=geos +lon_0={sublon} +a={a * 1000} +b={b * 1000} +h={alt} +sweep=y"
    x, y = Transformer.from_crs(4326, proj, always_xy=True).transform(lon, lat)
    cols = np.rint(ox + np.rad2deg(x / alt) * fx / 65536).astype(int) - 1
    lines = np.rint(oy - np.rad2deg(y / alt) * fy / 65536).astype(int)
    check(
        0 <= cols.min() <= cols.max() < width
        and first_line <= lines.min() <= lines.max() < first_line + height,
        "Grid outside AHI segment",
    )
    counts = np.frombuffer(data, dtype="<u2", offset=offset).reshape(height, width)[lines - first_line, cols]
    radiance = counts * gain + intercept
    use = (counts != bad) & (counts != space) & (counts < 2**depth) & (radiance > 0)
    # Invert Planck's law with wavelength in micrometers, then apply the sensor polynomial.
    a1 = 2 * h * c**2 * 1e24
    a2 = h * c / k * 1e6
    temp = a2 / (wavelength * np.log1p(a1 / (wavelength**5 * np.where(use, radiance, np.nan))))
    expected = np.polynomial.polynomial.polyval(temp, coeff)
    np.testing.assert_allclose(exported, expected, rtol=0, atol=0.0001, equal_nan=True)
    return {
        "nominal_utc": utc(stamp),
        "band": band,
        "segment_start_utc": utc(start),
        "segment_end_utc": utc(stop),
        "created_utc": utc(made),
        "first_grid_line": lines.min(),
        "last_grid_line": lines.max(),
        "cells": int(use.sum()),
        "max_abs_error_K": round(float(np.nanmax(abs(exported - expected))), 7),
        "source_sha256": source["sha256"],
    }


def run(write):
    (rec,) = inventory()["thermal"]
    table = []
    sources = rec["source"]
    with netCDF4.Dataset(asset(rec, "nc")) as ds, ThreadPoolExecutor(3) as pool:
        lon, lat = ds["lon"][:].data, ds["lat"][:].data
        slots = [
            (i, datetime.fromtimestamp(int(t), UTC), b)
            for i, t in enumerate(ds["time"][:])
            for b in (11, 13, 15)
        ]
        for source, raw, (i, stamp, band) in zip(sources, pool.map(download, sources), slots, strict=True):
            print(utc(stamp), band, flush=True)
            table.append(check_segment(raw, source, stamp, band, lon, lat, ds[f"bt{band}"][i].filled(np.nan)))
    output({"ahi_segments.csv": csv_bytes(table)}, write)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Save the segment evidence table")
    run(parser.parse_args().write)
