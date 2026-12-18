"""Build model inputs on a 160 x 160 km grid around Lat Krabang."""
from datetime import datetime, timedelta, UTC, date
from hashlib import sha256
from pathlib import Path
import csv
import math
import re
import sys
import tempfile

from observations import ROOT, ICT, save, manifest, atomic
from earthdata import CACHE, PRODUCTS, catalog, download
from ground import STATIONS, csv_bytes
from monitor import records, load

sys.path.insert(0, str(ROOT / ".packages"))
import netCDF4
import numpy as np
from pyhdf.SD import SD
from pyproj import Transformer, CRS

X = np.arange(611500, 771000, 1000)
Y = np.arange(1598500, 1439000, -1000)
TO_GRID = Transformer.from_crs(4326, 32647, always_xy=True)
LON, LAT = Transformer.from_crs(32647, 4326, always_xy=True).transform(*np.meshgrid(X, Y))
EPOCH = datetime(1970, 1, 1)
HEADER = ["orbit_utc", "platform", "station_id", "row", "column", "n_clear_3x3", "median_aod_550"]


def source_cells():
    """Nearest source pixel in MODIS tile h27v07 from each destination cell center."""
    r = 6371007.181
    sx = r * np.radians(LON) * np.cos(np.radians(LAT))
    sy = r * np.radians(LAT)
    step = 1111950.519667 / 1200
    i = np.floor((2223901.039333 - sy) / step).astype(int)
    j = np.floor((sx - 10007554.677) / step).astype(int)
    if min(i.min(), j.min()) < 0 or max(i.max(), j.max()) >= 1200:
        raise ValueError("ROI outside h27v07")
    return i, j


I, J = source_cells()


def subset(ds, name):
    obj = ds.select(name)
    try:
        window = (slice(int(I.min()), int(I.max())+1), slice(int(J.min()), int(J.max())+1))
        src = obj[(slice(None),)*(obj.info()[1]-2) + window]
        return src[..., I-I.min(), J-J.min()], obj.attributes()
    finally:
        obj.endaccess()


def scale(raw, attrs, good):
    low, high = attrs["valid_range"]
    valid = good & (raw != attrs["_FillValue"]) & (raw >= low) & (raw <= high)
    return np.where(valid, (raw.astype("f4")-attrs.get("add_offset", 0))*attrs["scale_factor"], np.nan)


def aod_good(q):
    return ((q & 7) == 1) & (((q >> 3) & 3) == 0) & (((q >> 5) & 7) == 0) & (((q >> 8) & 15) == 0)


def extract(path):
    ds = SD(str(path))
    try:
        attrs = ds.attributes()
        if "GCTP_SNSOID" not in attrs["StructMetadata.0"] or "h27v07" not in path.name:
            raise ValueError("Unexpected MODIS grid")
        if path.name.startswith("MCD19A2"):
            raw, meta = subset(ds, "Optical_Depth_055")
            qa, _ = subset(ds, "AOD_QA")
            times = attrs["Orbit_time_stamp"].split()
            if len(times) != raw.shape[0]:
                raise ValueError("MAIAC orbit metadata mismatch")
            return times, scale(raw, meta, aod_good(qa)), qa
        out = {}
        for part in ["Day", "Night"]:
            raw, meta = subset(ds, f"LST_{part}_1km")
            qa, _ = subset(ds, f"QC_{part}")
            view, view_meta = subset(ds, f"{part}_view_time")
            good = ((qa & 15) == 0) & ((qa >> 6) == 0)
            out["lst_"+part.lower()] = scale(raw, meta, good)
            out["qc_"+part.lower()] = qa
            out["view_"+part.lower()] = scale(view, view_meta, good & (raw > 0))
        return out
    finally:
        ds.end()


def stations():
    data = load(records()["stations"][-1])
    sites = {}
    for s in data["stations"]:
        if s["stationID"] in STATIONS:
            lon, lat = float(s["long"]), float(s["lat"])
            x, y = TO_GRID.transform(lon, lat)
            i, j = int(abs(Y-y).argmin()), int(abs(X-x).argmin())
            if max(abs(X[j]-x), abs(Y[i]-y)) > 500:
                raise ValueError("Station beyond grid")
            sites[s["stationID"]] = (i, j, lat, lon)
    if set(sites) != set(STATIONS):
        raise ValueError("Incomplete station coordinates")
    return sites


def create_grid(nc, spatial_only=False):
    nc.Conventions = "CF-1.8"
    nc.title = "Bangkok MODIS MAIAC and Aqua LST, nearest source cell"
    nc.references = "https://doi.org/10.5067/MODIS/MCD19A2.061 https://doi.org/10.5067/MODIS/MYD11A1.061"
    crs = nc.createVariable("crs", "i4")
    crs.setncatts(CRS.from_epsg(32647).to_cf())
    crs.assignValue(0)
    for name, values in (("x", X), ("y", Y)):
        nc.createDimension(name, len(values))
        coord = nc.createVariable(name, "i4", (name,))
        coord[:] = values
        coord.units = "m"
        coord.standard_name = "projection_"+name+"_coordinate"
    for name, values, units in (("lon", LON, "degrees_east"), ("lat", LAT, "degrees_north")):
        coord = nc.createVariable(name, "f8", ("y", "x"))
        coord[:] = values
        coord.units = units
        coord.standard_name = "longitude" if name == "lon" else "latitude"
    if spatial_only:
        return
    for name in ("orbit", "day"):
        nc.createDimension(name, None)
        v = nc.createVariable(name, "i8", (name,))
        v.units = "seconds since 1970-01-01 00:00:00 UTC"
        v.long_name = "MAIAC orbit stamp UTC" if name == "orbit" else "Aqua daily product date"
    nc.createVariable("platform", "S1", ("orbit",)).long_name = "T Terra or A Aqua"
    variables = {"aod550": ("orbit", "f4", "1"), "aod_qa": ("orbit", "u2", "1")}
    for period in ("day", "night"):
        variables.update({"lst_"+period: ("day", "f4", "K"), "qc_"+period: ("day", "u1", "1"),
                          "view_"+period: ("day", "f4", "h")})
    for name, (axis, dtype, units) in variables.items():
        v = nc.createVariable(name, dtype, (axis, "y", "x"), zlib=True, complevel=3,
                              chunksizes=(1, len(Y), len(X)), fill_value=np.nan if dtype=="f4" else False)
        v.units, v.coordinates, v.grid_mapping = units, "lat lon", "crs"
        if name.startswith("view_"):
            v.long_name = "Local solar time, decimal hours"


def package(key, paths):
    if manifest(key).exists():
        return
    sites = stations()
    stats, sources = [], []
    with tempfile.TemporaryDirectory(dir=CACHE) as temp:
        filename = Path(temp) / "grid.nc"
        with netCDF4.Dataset(filename, "w") as nc:
            create_grid(nc)
            o = d = 0
            for path in sorted(paths):
                sources.append(dict(id=path.stem, sha256=sha256(path.read_bytes()).hexdigest()))
                if path.name.startswith("MYD11A1"):
                    data = extract(path)
                    day = datetime.strptime(path.name[9:16], "%Y%j")
                    nc["day"][d] = (day-EPOCH).total_seconds()
                    for k, v in data.items():
                        nc[k][d] = v
                    d += 1
                else:
                    timestamps, values, flags = extract(path)
                    for stamp, aod, qa in zip(timestamps, values, flags, strict=True):
                        when = datetime.strptime(stamp[:-1], "%Y%j%H%M")
                        nc["orbit"][o] = (when-EPOCH).total_seconds()
                        nc["platform"][o] = stamp[-1].encode()
                        nc["aod550"][o], nc["aod_qa"][o] = aod, qa
                        for site, (i,j,_,_) in sites.items():
                            patch = aod[i-1:i+2,j-1:j+2]
                            valid = int(np.isfinite(patch).sum())
                            median = round(float(np.nanmedian(patch)), 4) if valid >= 3 else None
                            stats.append([when.isoformat()+"Z",stamp[-1],site,i,j,valid,median])
                        o += 1
        save(key, dict(kind="grid", source=sources, orbits=o, thermalDays=d, epsg=32647),
             {"nc":filename.read_bytes(), "csv":csv_bytes(HEADER,stats)})
    print(key, o, "orbits,", d, "thermal dates,", sum(r[-1] is not None for r in stats), "matches")


def wind_uv(speed, bearing):
    angle = math.radians(float(bearing))
    return round(-float(speed)*math.sin(angle), 4), round(-float(speed)*math.cos(angle), 4)


def station_export(key):
    sites = stations()
    with (ROOT/"hourly.csv").open() as f:
        rows = {r["time_ICT"]:r for r in csv.DictReader(f)}
    fields = ["utc", "station", "lat", "lon", "row", "column", "pm25", "u10", "v10",
              "rh_pct", "rain_mm", "boundary_layer_m", "weather_source", "pm25_t1", "pm25_t3", "pm25_t6"]
    result = []
    for ts, r in rows.items():
        t = datetime.fromisoformat(ts)
        uv = wind_uv(r["wind_m_s"], r["wind_from_deg"]) if r["wind_m_s"] and r["wind_from_deg"] else ("","")
        future = [rows.get((t+timedelta(hours=h)).isoformat(timespec="minutes"), {}) for h in (1,3,6)]
        for site,(i,j,lat,lon) in sites.items():
            result.append([t.astimezone(UTC).isoformat(), site, lat, lon, i,j, r[site], *uv, r["rh_pct"],
                           r["rain_mm"], r["boundary_layer_m"], r["weather_source"], *[v.get(site) for v in future]])
    payload = csv_bytes(fields,result)
    atomic(ROOT/"stations.csv", payload)
    if key:
        save(key, dict(kind="station_export", source="PCD Air4Thai + Open-Meteo", rows=len(result)),
             {"csv":payload})


def refresh():
    today = datetime.now(ICT).date()
    key = str(today)+"-stations-model"
    if manifest(key).exists():
        return
    known = {entry["id"] for r in records()["grid"] for entry in r["source"]}
    for day, links in catalog(today-timedelta(days=14), today).items():
        new = [u for u in links.values() if Path(u).stem not in known]
        if new:
            paths = [download(url) for url in new]
            if None in paths:
                raise ValueError("NASA download failed. Check Earthdata authorization.")
            token = sha256("".join(sorted(new)).encode()).hexdigest()[:10]
            package(day+"-grid-"+token, paths)
    station_export(key)


if __name__ == "__main__":
    if "--refresh" in sys.argv:
        refresh()
    else:
        groups = {}
        for p in CACHE.glob("*.hdf"):
            if re.fullmatch(r"(MCD19A2|MYD11A1)\.A\d{7}\.h27v07\.061\.\d+\.hdf", p.name):
                period = datetime.strptime(p.name[9:16], "%Y%j").strftime("%Y-%m")
                groups.setdefault(period, []).append(p)
        for period, paths in sorted(groups.items(), reverse=True):
            package(period+"-grid-"+sha256("".join(sorted(p.name for p in paths)).encode()).hexdigest()[:10], paths)
        station_export(str(datetime.now(ICT).date())+"-stations-model")
