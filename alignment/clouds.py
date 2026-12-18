"""Read only the Bangkok blocks of the full-disk NOAA Enterprise Cloud Mask."""

from datetime import datetime, timedelta
from hashlib import sha256
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import h5py
import numpy as np

from observations import atomic
from . import CACHE, NOAA, check, digest, json_bytes, scans, utc
from .acquire import download, get

# Zero-based full-disk bounds with a margin around the HSD pixel centers.
ROWS = slice(1990, 2080)
COLS = slice(815, 895)
FIELDS = ("Latitude", "Longitude", "CloudMask", "CloudMaskQualFlag")


class RemoteFile(io.RawIOBase):
    """Single-version, bounded HDF5 random access with a receipt for every source range."""

    block_size = 131072

    def __init__(self, key, size, etag):
        self.key, self.size, self.etag = key, size, etag
        self.pos = 0
        self.blocks = {}
        self.ranges = []

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, self.size)[whence] + offset
        check(self.pos >= 0, "Invalid cloud file offset")
        return self.pos

    def readinto(self, buf):
        done = 0
        while done < len(buf) and self.pos < self.size:
            first = self.pos // self.block_size * self.block_size
            last = min(first + self.block_size, self.size) - 1
            if first not in self.blocks:
                headers = {"Range": f"bytes={first}-{last}", "If-Match": self.etag}
                data, meta, received = get(self.key, self.block_size, headers)
                check(meta["ETag"] == self.etag and len(data) == last - first + 1
                      and meta["Content-Range"] == f"bytes {first}-{last}/{self.size}", "S3 range mismatch")
                self.blocks[first] = data
                self.ranges.append(dict(first=first, last=last, sha256=sha256(data).hexdigest(),
                                        received_utc=received))
            n = min(len(buf) - done, last + 1 - self.pos)
            buf[done:done+n] = self.blocks[first][self.pos-first:self.pos-first+n]
            done += n
            self.pos += n
        return done


def prefix(t):
    return f"AHI-L2-FLDK-Clouds/{t:%Y/%m/%d/%H%M}/AHI-CMSK_"


def marker(t):
    return CACHE / f"{t:%Y%m%d_%H%M}-cmsk.json"


def cloud(t):
    receipt = marker(t)
    path = receipt.with_suffix(".npz")
    if receipt.exists():
        info = json.loads(receipt.read_bytes())
        check(info["nominal_utc"] == utc(t) and (info["status"] == "absent"
              or info["subset_sha256"] == digest(path)), f"Changed cloud subset {t}")
        return
    query = "?list-type=2&prefix=" + prefix(t)
    listing, _, when = get(query, 64000)
    root = ET.fromstring(listing)
    check(root.findtext("{*}IsTruncated") == "false", "Incomplete S3 listing")
    objects = root.findall("{*}Contents")
    if not objects:
        atomic(receipt, json_bytes(dict(status="absent", nominal_utc=utc(t), query=NOAA + query,
                                        checked_utc=when, listing_sha256=sha256(listing).hexdigest())))
        return
    item, = objects
    key = item.findtext("{*}Key")
    check(key.startswith(prefix(t)) and f"_h09_s{t:%Y%m%d%H%M}" in key, "Cloud product identity")
    stream = RemoteFile(key, int(item.findtext("{*}Size")), item.findtext("{*}ETag"))
    with h5py.File(stream, "r") as ds:
        meta = {k: ds.attrs[k].decode() for k in ("Metadata_Link", "resolution", "time_coverage_start",
                                                "time_coverage_end", "date_created", "satellite_name")}
        check(meta["Metadata_Link"] == Path(key).name and meta["satellite_name"] == "Himawari-9"
              and meta["resolution"] == "2km at nadir", key)
        start, end, created = (datetime.fromisoformat(meta[k]) for k in
                               ("time_coverage_start", "time_coverage_end", "date_created"))
        check(t <= start < end <= t + timedelta(minutes=10) and end <= created, f"Cloud time {key}")
        check(ds["CloudMask"].attrs["flag_meanings"] == b"clear probably_clear probably_cloudy cloudy"
              and list(ds["CloudMask"].attrs["flag_values"]) == [0, 1, 2, 3], "Cloud categories")
        check(all(ds[k].shape == (5500, 5500) for k in FIELDS), "Cloud grid changed")
        arrays = {k: ds[k][ROWS, COLS] for k in FIELDS}
        degraded = int(ds["granule_level_quality_flag"][()])
    data = io.BytesIO()
    np.savez_compressed(data, **arrays)
    payload = data.getvalue()
    info = dict(status="available", url=NOAA + key, nominal_utc=utc(t), start_utc=utc(start),
                end_utc=utc(end), production_utc=utc(created), s3_modified_utc=item.findtext("{*}LastModified"),
                s3_etag=stream.etag.strip('"'), source_bytes=stream.size, granule_quality=degraded,
                received_utc=stream.ranges[-1]["received_utc"], subset_sha256=sha256(payload).hexdigest(),
                rows=[ROWS.start, ROWS.stop], columns=[COLS.start, COLS.stop], ranges=stream.ranges)
    atomic(path, payload)
    atomic(receipt, json_bytes(info))


if __name__ == "__main__":
    download([(cloud, t) for t in scans()], 2)
