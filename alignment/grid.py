"""Shared output axes and disjoint per-cell reasons. Keep original source flags separately."""

from contextlib import contextmanager

import netCDF4
import numpy as np

from science import create_grid
from . import RELEASE, TIME_UNITS, check

MISSING, CLOUD, INVALID, UNKNOWN, USABLE = range(5)
CLASSES = ("missing", "cloud", "invalid", "unknown", "usable")


@contextmanager
def grid(path, title, references, axes):
    with netCDF4.Dataset(path, "w") as ds:
        create_grid(ds, spatial_only=True)
        ds.title, ds.references, ds.release_id = title, references, RELEASE
        ds.crs_epsg = 32647
        for axis, (labels, long_name) in axes.items():
            ds.createDimension(axis, len(labels))
            t = ds.createVariable(axis, "i8", (axis,))
            t.units, t.long_name = TIME_UNITS, long_name
            t[:] = [int(v.timestamp()) for v in labels]
        yield ds


def field(ds, key, axis, dtype, units, title):
    dims = (axis, "y", "x") if axis else ("y", "x")
    var = ds.createVariable(key, dtype, dims, fill_value=np.nan if dtype.startswith("f") else False,
                            zlib=True, complevel=2, chunksizes=(1, 160, 160) if axis else (160, 160))
    var.units, var.long_name = units, title
    var.grid_mapping, var.coordinates = "crs", "lat lon"
    return var


def quality(ds, key, axis):
    var = field(ds, key, axis, "u1", "1", "Screening status, use only class 4")
    var.flag_values = np.arange(5, dtype="u1")
    var.flag_meanings = " ".join(CLASSES)
    return var


def counts(classes):
    result = np.bincount(classes.ravel(), minlength=5)
    check(len(result) == 5 and result.sum() == 25600, "Unclassified cells or wrong grid shape")
    return {name + "_cells": int(n) for name, n in zip(CLASSES, result, strict=True)}


def aerosol_status(qa, screened):
    # Zero quality word is fill. Low bits give cloud code, including possible cloud and shadow.
    code = qa & 7
    return np.select([qa == 0, np.isin(code, [2, 3, 5]), np.isfinite(screened), code == 0],
                     [MISSING, CLOUD, USABLE, UNKNOWN], default=INVALID).astype("u1")


def surface_status(qc, raw, fill, screened):
    # QC=0 is also valid. Check the underlying LST count before treating it as missing.
    return np.select([(qc & 3) == 2, np.isfinite(screened), (raw == fill) & (qc == 0)],
                     [CLOUD, USABLE, MISSING], default=INVALID).astype("u1")


def thermal_status(count, temperature, mask, quality_flag, operational=0, degraded=0):
    # Use only confident clear. Even a valid temperature can have unknown cloud status.
    return np.select([count == 65534, ~np.isfinite(temperature) | (operational != 0),
                      (quality_flag != 0) | (degraded != 0), np.isin(mask, [2, 3]), mask == 0],
                     [MISSING, INVALID, UNKNOWN, CLOUD, USABLE], default=UNKNOWN).astype("u1")
