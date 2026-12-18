"""Acquire KMITL receiver products and Himawari Band 13 display tiles."""
from io import BytesIO
from datetime import UTC, datetime, timedelta
import json
import re
from urllib.parse import unquote
from PIL import Image, ImageOps
from observations import fetch, save, manifest, ThreadPoolExecutor

PORTAL = "https://contest.wxbunka.com/data.json"
ARCHIVE_PAGE = "https://thailand.wxbunka.com/archive.html"
JMA = "https://www.jma.go.jp/bosai/himawari/data/satimg"
PRODUCTS = {
    "dataset.json": "dataset.json", "telemetry.json": "telemetry.json",
    "product.cbor": "product.cbor", "raw.cadu": "meteor_m2-x_lrpt.cadu",
    "msa.png": "msu_mr_rgb_MSA_corrected.png",
    "false.png": "msu_mr_rgb_AVHRR_221_False_Color_corrected.png",
    "mcir.png": "msu_mr_rgb_MCIR_corrected.png",
}


def pass_key(url):
    match = re.search(r"/(\d{4}-\d\d-\d\d)_(\d\d)-(\d\d)_", url)
    if not match:
        raise ValueError("Unknown reception ID")
    day, hour, minute = match.groups()
    return f"{day}-meteor-{hour}{minute}"


def check_url(url):
    if not url.startswith("https://data.wxbunka.com/thailand/"):
        raise ValueError("Unexpected station host")
    return url


def receive(links, portal_time):
    key = pass_key(links["dataset.json"])
    if manifest(key).exists():
        return
    with ThreadPoolExecutor(3) as pool:
        files = dict(zip(links, pool.map(fetch, map(check_url, links.values()))))
    meta = json.loads(files["dataset.json"])
    timestamp = datetime.fromtimestamp(meta["timestamp"], UTC)
    telemetry = json.loads(files.get("telemetry.json", b"[]"))
    if any(data.lstrip().startswith(b"<") for data in files.values()):
        raise ValueError("Unexpected HTML response")
    previews = [k for k in ("msa.png", "false.png", "mcir.png") if k in files]
    if not previews:
        raise ValueError("No corrected composite")
    for k in previews:
        with Image.open(BytesIO(files[k])) as test:
            test.verify()
    im = Image.open(BytesIO(files[previews[0]])).convert("RGB")
    dark = sum(im.convert("L").histogram()[:6]) / (im.width * im.height)
    size = im.size
    im.thumbnail((1280, 960))
    out = BytesIO()
    ImageOps.autocontrast(im, cutoff=1, preserve_tone=True).save(out, "JPEG", quality=89)
    files["preview.jpg"] = out.getvalue()
    conflict = bool(portal_time and abs(timestamp - datetime.fromisoformat(portal_time)) > timedelta(hours=1))
    save(key, dict(kind="meteor", time=timestamp.isoformat(), source=links,
                   portalTime=portal_time, conflict=conflict, name=meta["satellite"],
                   telemetry=len(telemetry), size=size, primary=previews[0], dark=round(dark, 4)), files)


def meteor():
    s = next(st for st in json.loads(fetch(PORTAL))["stations"] if st["country_code"] == "TH")
    latest = s["downloads"]["dataset"]
    if manifest(pass_key(latest)).exists():
        return
    # A new pass can follow a period when the collector was off.
    blocks = fetch(ARCHIVE_PAGE).decode().split('<section class="reception">')[1:5]
    batches = []
    for block in blocks:
        urls = re.findall(r'href="(https://data\.wxbunka\.com/thailand/[^"]+)"', block)
        by_name = {unquote(u.rsplit("/", 1)[-1]): u for u in urls}
        links = {k: by_name[v] for k, v in PRODUCTS.items() if v in by_name}
        if "dataset.json" in links and any(k.endswith(".png") for k in links):
            batches.append(links)
    if not any(latest == b["dataset.json"] for b in batches):
        aliases = ["dataset", "telemetry", "product", "cadu", "msa", "avhrr221", "mcir"]
        batches.insert(0, {k: s["downloads"][a] for k, a in zip(PRODUCTS, aliases)
                           if s["downloads"].get(a)})
    errors = []
    for links in reversed(batches):
        try:
            receive(links, s["latest_reception"] if links["dataset.json"] == latest else None)
        except Exception as exc:
            errors.append(f'{pass_key(links["dataset.json"])} {exc}')
    if errors:
        raise ValueError(", ".join(errors))


def himawari(frames=1):
    times = json.loads(fetch(f"{JMA}/targetTimes_fd.json"))
    for item in sorted(times, key=lambda x: x["validtime"])[::-3][:frames]:
        base, stamp = item["basetime"], item["validtime"]
        t = datetime.strptime(stamp, "%Y%m%d%H%M%S").replace(tzinfo=UTC)
        key = t.strftime("%Y-%m-%d-b13-%H%M")
        if manifest(key).exists():
            continue
        positions = [(24, 14), (25, 14), (24, 15), (25, 15)]
        links = [f"{JMA}/{base}/fd/{stamp}/B13/TBB/5/{x}/{y}.jpg" for x, y in positions]
        mosaic = Image.new("RGB", (512, 512))
        with ThreadPoolExecutor(2) as pool:
            for (x, y), data in zip(positions, pool.map(fetch, links)):
                with Image.open(BytesIO(data)) as tile:
                    if tile.size != (256, 256):
                        raise ValueError("Unexpected JMA tile dimensions")
                    mosaic.paste(tile, (256 * (x - 24), 256 * (y - 14)))
        out = BytesIO()
        mosaic.save(out, "PNG")
        save(key, dict(kind="b13", time=t.isoformat(), source=links,
                       projection="XYZ z=5, x=24..25, y=14..15"), {"png": out.getvalue()})
