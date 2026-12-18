"""Explicit, bounded NOAA downloads. Reuse the first successful receipt for each cached input."""

import argparse
import bz2
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from hashlib import md5, sha256
import json
from pathlib import Path
import threading

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from observations import atomic
from . import BANDS, CACHE, NOAA, check, digest, json_bytes, scans, segment_key, utc

_sessions = threading.local()


def get(key, limit, headers=None):
    if not hasattr(_sessions, "session"):
        session = requests.Session()
        session.headers.update({"User-Agent": "DustForcast/2.0 (KMITL student research)"})
        retry = Retry(total=4, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
        session.mount("https://", HTTPAdapter(max_retries=retry))
        _sessions.session = session
    with _sessions.session.get(NOAA + key, headers=headers, timeout=(25, 60), stream=True) as r:
        r.raise_for_status()
        check(r.status_code == (206 if headers and "Range" in headers else 200), f"HTTP status for {key}")
        size = int(r.headers.get("Content-Length", 0))
        check(size <= limit, f"Response too large for {key}")
        data = r.raw.read(limit + 1)
        received = utc(datetime.now(UTC))
        check(0 < len(data) <= limit and (not size or len(data) == size), f"Incomplete {key}")
        return data, r.headers, received


def segment(t, band):
    key = segment_key(t, band)
    path = CACHE / Path(key).name
    marker = path.with_suffix(".json")
    if marker.exists():
        info = json.loads(marker.read_bytes())
        check(info["url"] == NOAA + key and info["sha256"] == digest(path), f"Changed input {key}")
        return
    data, headers, received = get(key, 8_000_000)
    etag = headers["ETag"].strip('"')
    check(md5(data, usedforsecurity=False).hexdigest() == etag, f"Single-part S3 ETag mismatch for {key}")
    decoded = bz2.decompress(data)
    # HSD v1.3 block 1, field 20 follows the 32-byte format version.
    check(decoded[114:242].split(b"\0")[0].strip().decode() == path.stem, f"HSD identity for {key}")
    info = dict(url=NOAA + key, bytes=len(data), sha256=sha256(data).hexdigest(),
                s3_etag=etag, s3_modified_utc=utc(parsedate_to_datetime(headers["Last-Modified"])),
                received_utc=received)
    atomic(path, data)
    atomic(marker, json_bytes(info))


def download(jobs, workers):
    errors = []
    with ThreadPoolExecutor(workers) as pool:
        pending = {pool.submit(fn, *args): args for fn, *args in jobs}
        for i, task in enumerate(as_completed(pending), 1):
            try:
                task.result()
            except Exception as exc:
                errors.append((pending[task], str(exc)))
                print("Failed", errors[-1], flush=True)
            if i % 10 == 0 or i == len(pending):
                print(i, "of", len(pending), "checked,", len(errors), "failures", flush=True)
    check(not errors, "Some inputs unavailable. Inspect the failures before rebuilding.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--segments", action="store_true", help="Download or validate the 39 × 3 HSD segments")
    args = parser.parse_args()
    if args.segments:
        download([(segment, t, band) for t in scans() for band in BANDS], 4)
    else:
        parser.print_help()
