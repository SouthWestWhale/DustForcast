"""Build a static local monitor and CSV tables from committed files."""
from collections import defaultdict
from datetime import UTC, datetime, timedelta
import csv
import json

import backup
from ground import STATIONS, csv_bytes, number
from observations import ROOT, ARCHIVE, ICT, atomic, encode, now


def records():
    groups = defaultdict(list)
    for path in ARCHIVE.glob("????-??/*.record.json"):
        rec = json.loads(path.read_bytes())
        rec["assets"] = {k: f["path"] for k, f in rec.pop("files").items()}
        rec["record"] = path.relative_to(ROOT).as_posix()
        groups[rec["kind"]].append(rec)
    for group in groups.values():
        group.sort(key=lambda r: (r.get("time", r["retrieved"]), r["record"]))
    return groups


def load(rec):
    return json.loads((ROOT / rec["assets"]["json"]).read_bytes())


def read_hourly(group, target):
    for rec in group:
        with (ROOT / rec["assets"]["csv"]).open(newline="") as f:
            rows = csv.reader(f)
            next(rows)
            for t, *values in rows:
                target[t[:16]] = [None if v == "" else float(v) for v in values]


def build(errors, checked):
    data = records()
    days = defaultdict(dict)
    for layer in ("aod", "color"):
        for rec in data[layer]:
            days[rec["date"]][layer] = next(iter(rec["assets"].values()))
            days[rec["date"]][layer + "Fraction"] = rec["drawn"]
    if days:
        first = datetime.fromisoformat(min(days))
        for n in range((datetime.fromisoformat(max(days)) - first).days):
            days[(first + timedelta(days=n)).date().isoformat()]
    days = dict(sorted(days.items()))
    summary = []
    if data["stations"]:
        for s in load(data["stations"][-1])["stations"]:
            latest = s["AQILast"]
            summary.append(dict(id=s["stationID"], name=s["nameEN"], area=s["areaEN"],
                                lat=float(s["lat"]), lon=float(s["long"]),
                                value=number(latest["PM25"]["value"]),
                                t=latest["date"] + "T" + latest["time"]))
    pm, weather, forecast = {}, {}, {}
    read_hourly(data["pm"], pm)
    read_hourly(data["reanalysis"], weather)
    read_hourly(data["wind"], forecast)
    this_hour = datetime.now(ICT).strftime("%Y-%m-%dT%H:00")
    past = {t: v for t, v in forecast.items() if t <= this_hour}
    wind_time = max(past, default=None)
    pm_hours = sorted(pm)
    columns = ["time_ICT", *STATIONS, "wind_m_s", "wind_from_deg", "rh_pct", "rain_mm",
               "boundary_layer_m", "weather_source", "daily_aod_display", "daily_viirs_display"]
    rows = []
    for t in sorted(weather.keys() | pm.keys() | past.keys()):
        model = "archive" if t in weather else "forecast" if t in past else ""
        # Hourly keys are Bangkok civil time. Daily GIBS layers roll over at 07:00 ICT.
        utc = datetime.fromisoformat(t).replace(tzinfo=ICT).astimezone(UTC)
        day = days.get(utc.date().isoformat(), {})
        rows.append([t + "+07:00", *pm.get(t, [None]*len(STATIONS)),
                     *weather.get(t, past.get(t, [None]*5)), model,
                     day.get("aod"), day.get("color")])
    atomic(ROOT / "hourly.csv", csv_bytes(columns, rows))
    atomic(ROOT / "coverage.csv", csv_bytes(["day", "aod_drawn_fraction", "viirs_nonblack_fraction",
                                            "aod_path", "viirs_path"],
                                           [[d, r.get("aodFraction"), r.get("colorFraction"),
                                             r.get("aod"), r.get("color")] for d, r in days.items()]))
    inventory = backup.inventory()
    receipt = backup.receipt()
    pending = sum(receipt["verified"].get(p) != h for p, h in inventory.items())
    status = dict(built=now(), checked=checked, errors=errors, days=days, stations=summary,
                  passList=data["meteor"][-20:][::-1], frames=data["b13"][-48:],
                  sites=STATIONS, hours=[[t, *pm[t]] for t in pm_hours[-168:]],
                  windTime=wind_time, wind=past.get(wind_time), count=len(inventory),
                  pending=pending, folder=backup.FOLDER_ID, verified=receipt.get("checked"))
    atomic(ROOT / "local" / "status.js", b"window.observations=" + encode(status) + b";\n")
    print(len(days), "map dates,", len(pm), "PM hours,", len(inventory), "files,", pending, "pending")
    return status


if __name__ == "__main__":
    state = ROOT / "local" / "poll.json"
    build(**(json.loads(state.read_bytes()) if state.exists() else dict(errors={}, checked=None)))
