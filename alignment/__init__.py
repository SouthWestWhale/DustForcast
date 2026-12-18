"""Build a local, retrospective Bangkok release from the frozen audit and new AHI inputs."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json

from audit import REPORT, ROOT, check, rows, utc
from audit.grids import nearest_hour

RELEASE = "2026-12-18-bangkok-v1"
CACHE = ROOT / "local" / RELEASE
DEST = ROOT / "releases" / RELEASE
BANDS = (11, 13, 15)
REFERENCE = datetime(2026, 10, 24, 1, 20, tzinfo=UTC)
ORIGINAL = [REFERENCE + timedelta(minutes=m) for m in (-60, -30, 0, 30, 60)]
NOAA = "https://noaa-himawari9.s3.amazonaws.com/"
TIME_UNITS = "seconds since 1970-01-01 00:00:00 UTC"


def digest(path):
    with path.open("rb") as stream:
        h = sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
        return h.hexdigest()


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def table(name):
    return rows((REPORT / (name + ".csv")).read_bytes())


def nominal(t):
    """Choose the nearest ten-minute nominal start. Break a five-minute tie earlier."""
    before = t.replace(minute=t.minute // 10 * 10, second=0, microsecond=0)
    return before + timedelta(minutes=10) if t - before > timedelta(minutes=5) else before


def windows():
    daily = {d["utc_day"]: d for d in table("daily")}
    gaps = table("station_gaps")
    sites = table("station_coverage")
    out = []
    for orbit in table("orbits"):
        label = orbit["orbit_utc"]
        day = daily[label[:10]]
        t = datetime.fromisoformat(label)
        hour = utc(nearest_hour(t))
        excluded = {r["station"] for r in gaps if r["first_utc"] <= hour <= r["last_utc"]}
        n = int(orbit["station_matches"])
        if n == 0:
            continue
        check(day["aod_source"] == orbit["source"] and int(day["usable_aod_cells"]) > 0,
              f"Inconsistent daily AOD coverage {label}")
        active = {s["station"] for s in sites if s["first_utc"] <= hour <= s["last_utc"]} - excluded
        check(n <= len(active), f"PM gap clash at {label}")
        wind = int(day["era5_complete_hours"])
        check(wind == 24 and daily[hour[:10]]["era5_complete_hours"] == "24",
              f"Check hourly wind before selecting {label}")
        out.append(dict(orbit_utc=label, platform=orbit["platform"], station_hour_utc=hour,
                        reporting_sites=len(active), gap_sites=" ".join(sorted(excluded)), paired_sites=n,
                        orbit_aod_cells=int(orbit["usable_cells"]), daily_aod_cells=int(day["usable_aod_cells"]),
                        era5_complete_hours=wind, nominal_utc=utc(nominal(t)),
                        selection="reference" if t == REFERENCE else "additional"))
    check(len(out) == 35 and sum(r["paired_sites"] for r in out) == 132, "Unexpected snapshot matches")
    return out


def scans():
    return sorted(set(ORIGINAL) | {datetime.fromisoformat(w["nominal_utc"]) for w in windows()})


def segment_key(t, band):
    return (f"AHI-L1b-FLDK/{t:%Y/%m/%d/%H%M}/"
            f"HS_H09_{t:%Y%m%d_%H%M}_B{band}_FLDK_R20_S0410.DAT.bz2")
