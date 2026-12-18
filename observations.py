"""Small, immutable observation bundles. A manifest is the commit marker."""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone, date
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from PIL import Image

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "observations"
ICT = timezone(timedelta(hours=7))
BOUNDS = (93, 4, 111, 22)  # west, south, east, north
GIBS = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"
LAYERS = {"aod": "MODIS_Combined_MAIAC_L2G_AerosolOpticalDepth",
          "color": "VIIRS_NOAA20_CorrectedReflectance_TrueColor"}


def fetch(url, limit=32_000_000):
    req = Request(url, headers={"User-Agent": "DustForcast/1.0 (KMITL student project)"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=25) as response:
                data = response.read(limit + 1)
                if not data or len(data) > limit:
                    raise ValueError("Empty or oversized response")
                return data
        except OSError as exc:
            if attempt == 2 or isinstance(exc, HTTPError) and exc.code in (400, 403, 404):
                raise
            time.sleep(2 ** (attempt + 1))


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def manifest(key):
    return ARCHIVE / key[:7] / (key + ".record.json")


def save(key, info, files):
    path = manifest(key)
    if path.exists():
        return
    assets = {}
    for suffix, data in files.items():
        target = path.with_name(key + "." + suffix)
        atomic(target, data)
        assets[suffix] = {"path": target.relative_to(ROOT).as_posix(), "bytes": len(data),
                          "sha256": sha256(data).hexdigest()}
    atomic(path, encode(dict(info, retrieved=now(), files=assets)))


def daily(day, layer):
    key = f"{day}-{layer}"
    if manifest(key).exists():
        return "cached"
    ext = "png" if layer == "aod" else "jpeg"
    size = 1800
    url = (f"{GIBS}?SERVICE=WMS&REQUEST=GetMap&VERSION=1.1.1&FORMAT=image/{ext}"
           f"&TRANSPARENT=TRUE&SRS=EPSG:4326&BBOX={','.join(map(str, BOUNDS))}"
           f"&WIDTH={size}&HEIGHT={size}&STYLES=&TIME={day}&LAYERS={LAYERS[layer]}")
    data = fetch(url)
    with Image.open(BytesIO(data)) as im:
        if im.size != (size, size) or im.format.lower() != ext:
            raise ValueError("Unexpected GIBS image")
        if layer == "aod":
            alpha = im.convert("RGBA").getchannel("A")
            fraction = 1 - alpha.histogram()[0] / size**2
        else:
            # Pure black is the GIBS background in true-color JPEGs.
            fraction = 1 - sum(im.convert("L").histogram()[:5]) / size**2
    if fraction < 0.0001:
        return "empty"
    save(key, dict(kind=layer, date=str(day), bounds=BOUNDS, source=url,
                   drawn=round(fraction, 5)), {ext: data})
    return "saved"


def backfill(start, end):
    if start > end or (end - start).days > 366:
        raise ValueError("Choose a date range of up to one year")
    jobs = [(end - timedelta(days=i), k) for i in range((end - start).days + 1) for k in LAYERS]

    def run(job):
        try:
            return daily(*job)
        except Exception as exc:
            return f"error {exc}"

    totals = {}
    with ThreadPoolExecutor(3) as pool:
        for n, (job, result) in enumerate(zip(jobs, pool.map(run, jobs)), 1):
            totals[result] = totals.get(result, 0) + 1
            if result not in ("saved", "cached"):
                print(*job, result, flush=True)
            if n % 20 == 0:
                print(n, totals, flush=True)
    print("Daily layers", totals)
    return not any(k.startswith("error") for k in totals)


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 3:
        sys.exit("Usage: py observations.py YYYY-MM-DD YYYY-MM-DD")
    sys.exit(0 if backfill(*map(date.fromisoformat, sys.argv[1:])) else 1)
