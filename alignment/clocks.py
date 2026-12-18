"""Cross-check the archived receiver labels. This module never retimes a measurement."""

import argparse
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
import math
import re

import numpy as np
from pyproj import Transformer
from sgp4.api import Satrec, jday
from sgp4.conveniences import sat_epoch_datetime
from sgp4.propagation import gstime

from audit import ICT, asset, check, utc
from audit.stations import as_utc
from observations import atomic, fetch
from . import CACHE, digest, json_bytes, table

ARCHIVE = "https://thailand.wxbunka.com/archive.html"
ELEMENTS = "https://db.satnogs.org/api/tle/?norad_cat_id=59051"
# Approximate KMITL study point also used for the archived weather request.
LAT, LON = 13.73, 100.77


def input_file(name, url, online):
    path = CACHE / name
    receipt = path.with_suffix(path.suffix + ".receipt.json")
    if not receipt.exists():
        check(online, f"First cache the clock references with py -B -m alignment.clocks --fetch ({name})")
        data = fetch(url, limit=8_000_000)
        meta = dict(url=url, received_utc=utc(datetime.now(UTC)), sha256=sha256(data).hexdigest())
        atomic(path, data)
        atomic(receipt, json_bytes(meta))
    info = json.loads(receipt.read_bytes())
    check(info["url"] == url and info["sha256"] == digest(path), f"Changed clock reference {name}")
    return path.read_bytes(), info


def pm_check(record, readings):
    """Compare a separately saved PCD rolling 24-hour display with two hour-label conventions."""
    result = []
    sites = {site for _, site in readings}
    for entry in json.loads(asset(record, "json").read_bytes())["stations"]:
        site = entry["stationID"]
        if site not in sites:
            continue
        display = entry["AQILast"]
        stamp = as_utc(display["date"] + " " + display["time"])
        values = [readings[stamp - timedelta(hours=k), site]["pm25"] for k in range(25)]
        check(all(x != "" for x in values), f"Incomplete 25-hour comparison for {site}")
        reported = float(display["PM25"]["value"])
        include, exclude = [round(math.fsum(values[i:i + 24]) / 24, 6) for i in (0, 1)]
        result.append(dict(station_id=site, display_utc=utc(stamp), display_pm25_24h=reported,
                           mean_including_hour=include, mean_excluding_hour=exclude,
                           include_matches=int(round(include, 1) == reported),
                           exclude_matches=int(round(exclude, 1) == reported),
                           hour_record_utc=readings[stamp, site]["record_utc"],
                           averaging_anchor="unconfirmed"))
    check(len(result) == 6, "Expected one PM clock comparison per station")
    return result


def station_up(lat, lon):
    xyz = Transformer.from_crs(4979, 4978, always_xy=True).transform(lon, lat, 0)
    phi, lam = map(math.radians, (lat, lon))
    up = np.array([math.cos(phi) * math.cos(lam), math.cos(phi) * math.sin(lam), math.sin(phi)])
    return np.array(xyz) / 1000, up


def elevation(sat, stamp):
    """Approximate topocentric elevation. UTC approximates UT1 and polar motion is ignored."""
    station, up = station_up(LAT, LON)
    jd, fr = jday(stamp.year, stamp.month, stamp.day, stamp.hour, stamp.minute,
                  stamp.second + stamp.microsecond / 1e6)
    error, (x, y, z), _ = sat.sgp4(jd, fr)
    check(error == 0, f"SGP4 propagation error {error}")
    theta = gstime(jd + fr)
    c, s = math.cos(theta), math.sin(theta)
    line = np.array([c*x + s*y, -s*x + c*y, z]) - station
    return round(math.degrees(math.asin(np.dot(up, line) / np.linalg.norm(line))), 2)


def evidence(online=False):
    html, archive = input_file("kmitl-archive.html", ARCHIVE, online)
    raw, tle = input_file("satnogs-59051.json", ELEMENTS, online)
    item, = json.loads(raw)
    sat = Satrec.twoline2rv(item["tle1"], item["tle2"])
    check(sat.satnum == 59051 and item["tle0"].endswith("METEOR M2-4"), "Unexpected satellite")
    epoch = sat_epoch_datetime(sat)
    blocks = html.decode().split('<section class="reception">')[1:]
    passes = {}
    for r in table("receiver"):
        passes.setdefault(r["pass_id"], []).append(r)
    result = []
    for key, channels in passes.items():
        r = channels[0]
        token = f"{key[:10]}_{key[-4:-2]}-{key[-2:]}_meteor"
        block, = [b for b in blocks if token in b]
        check("METEOR-M2-4" in block, "Station satellite mismatch")
        raw_utc, raw_ict = re.findall(r"(?:Reception Time \(UTC\)|Local Time \(Thailand, UTC\+7\)):"
                                      r"</strong>\s*([\d/]+ [\d:]+)", block)
        start = datetime.strptime(raw_utc, "%Y/%m/%d %H:%M:%S").replace(tzinfo=UTC)
        local = datetime.strptime(raw_ict, "%Y/%m/%d %H:%M:%S").replace(tzinfo=ICT)
        check(local == start, f"Archive local and UTC disagree {key}")
        dataset = datetime.fromisoformat(r["dataset_utc"])
        check(abs((epoch - dataset).total_seconds()) < 5 * 86400, "Use a nearby TLE for the timing check")
        portal = datetime.fromisoformat(r["portal_utc"]) if r["portal_utc"] else None
        result.append(dict(pass_id=key, portal_label=r["portal_label"], portal_utc=r["portal_utc"],
                           archive_utc=utc(start), archive_ict=local.isoformat(), dataset_utc=utc(dataset),
                           dataset_minus_archive_s=round((dataset - start).total_seconds(), 3),
                           first_channel_utc=min(c["first_utc"] for c in channels),
                           last_channel_utc=max(c["last_utc"] for c in channels),
                           archive_elevation_deg=elevation(sat, start), dataset_elevation_deg=elevation(sat, dataset),
                           portal_elevation_deg=elevation(sat, portal) if portal else "",
                           clock_status="portal_conflict" if portal and portal != start else "unverified",
                           quantitative_join="excluded"))
    sources = dict(archive=archive, elements=tle, norad_id=59051, tle_epoch_utc=utc(epoch),
                   observer_lat=LAT, observer_lon=LON, observer_altitude_m=0)
    return result, sources


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Cache public archive and orbital references once")
    records, sources = evidence(parser.parse_args().fetch)
    print(json.dumps([sources, records], indent=2))
