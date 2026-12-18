"""Station measurements and model context. Keep hourly and AQI feeds separate."""
from datetime import date, datetime, timedelta
import csv
from io import StringIO
import json
import math

from observations import ICT, fetch, manifest, save

STATIONS = ["bkp128t", "bkp118t", "bkp78t", "bkp129t", "bkp117t", "61t"]
HISTORY = "https://air4thai.pcd.go.th/forweb/getHistoryData.php"
WEATHER = ("latitude=13.73&longitude=100.77&wind_speed_unit=ms&timezone=Asia%2FBangkok"
           "&hourly=wind_speed_10m,wind_direction_10m,relative_humidity_2m,precipitation,boundary_layer_height")


def number(value):
    try:
        x = float(value)
        return x if math.isfinite(x) and x >= 0 else None
    except (ValueError, TypeError):
        return None


def csv_bytes(header, rows):
    text = StringIO(newline="")
    out = csv.writer(text)
    out.writerow(header)
    out.writerows(rows)
    return text.getvalue().encode()


def hourly(start, end, hour=23, current=False):
    key = f"{end}-pm-{hour:02d}" if current else f"{end}-pm-history-{start}"
    if manifest(key).exists():
        return
    url = (f"{HISTORY}?stationID={','.join(STATIONS)}&param=PM25&type=hr"
           f"&sdate={start}&edate={end}&stime=00&etime={hour:02d}")
    raw = fetch(url)
    series = {}
    for station in json.loads(raw)["stations"]:
        if station["stationID"] not in STATIONS:
            continue
        for row in station["data"]:
            t = datetime.fromisoformat(row["DATETIMEDATA"]).replace(tzinfo=ICT)
            series.setdefault(t.isoformat(timespec="minutes"), {})[station["stationID"]] = number(row["PM25"])
    hours = sorted(series)
    if not any(x is not None for row in series.values() for x in row.values()):
        raise ValueError("No hourly PM2.5 values")
    rows = [[t] + [series[t].get(s) for s in STATIONS] for t in hours]
    # Retry a delayed endpoint at the next poll instead of sealing an empty hour.
    if current and hours[-1][:13] != f"{end}T{hour:02d}":
        key += "-delayed"
    save(key, dict(kind="pm", source=url, start=hours[0], end=hours[-1]),
         {"json": raw, "csv": csv_bytes(["time_ict"] + STATIONS, rows)})


def overview(t):
    key = t.strftime("%Y-%m-%d-stations-%H")
    if manifest(key).exists():
        return
    url = "https://air4thai.pcd.go.th/services/getNewAQI_JSON.php"
    raw = fetch(url)
    if not json.loads(raw)["stations"]:
        raise ValueError("Empty Air4Thai station snapshot")
    save(key, dict(kind="stations", source=url), {"json": raw})


def weather(t, start=None):
    if start:
        key = f"{t.date()}-weather-history-{start}"
        url = (f"https://archive-api.open-meteo.com/v1/archive?{WEATHER}"
               f"&start_date={start}&end_date={t.date()}")
    else:
        key = t.strftime("%Y-%m-%d-weather-%H")
        url = f"https://api.open-meteo.com/v1/forecast?{WEATHER}&forecast_days=2"
    if manifest(key).exists():
        return
    raw = fetch(url)
    data = json.loads(raw)
    hourly_data = data["hourly"]
    if data["utc_offset_seconds"] != 25200 or not hourly_data["time"]:
        raise ValueError("Invalid weather data")
    columns = list(hourly_data)
    rows = list(zip(*(hourly_data[k] for k in columns), strict=True))
    save(key, dict(kind="reanalysis" if start else "wind", source=url, units=data["hourly_units"]),
         {"json": raw, "csv": csv_bytes(columns, rows)})


if __name__ == "__main__":
    start = date(2026, 6, 15)
    end = date(2026, 12, 14)
    weather(datetime.combine(end, datetime.min.time(), ICT), start)
    while start <= end:
        stop = min(end, start + timedelta(days=13))
        try:
            hourly(start, stop)
        except ValueError as exc:
            print(start, stop, exc)
        start = stop + timedelta(days=1)
