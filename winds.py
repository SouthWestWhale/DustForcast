"""Fetch a coarse 5 x 5 ERA5 wind grid for the six-month case archive."""
import json
import tempfile
from pathlib import Path

from observations import fetch, save, manifest
from science import np, netCDF4, CACHE


def historical():
    key = "2026-12-14-era5"
    if manifest(key).exists():
        return
    x = np.arange(99.75, 102, 0.5)
    y = np.arange(12.75, 15, 0.5)
    urls = []
    winds = {}
    for i, lat in enumerate(y):
        url = ("https://archive-api.open-meteo.com/v1/archive?latitude="+",".join([str(lat)]*len(x))
               +"&longitude="+",".join(map(str,x))+
               "&hourly=wind_speed_10m,wind_direction_10m,wind_speed_100m,wind_direction_100m"
               "&wind_speed_unit=ms&start_date=2026-06-15&end_date=2026-12-14&timezone=GMT"
               "&cell_selection=nearest&models=era5")
        urls.append(url)
        data = json.loads(fetch(url))
        for j, r in enumerate(data):
            if abs(r["latitude"]-lat)>.01 or abs(r["longitude"]-x[j])>.01:
                raise ValueError("Model coordinates changed")
            h = r["hourly"]
            if not winds:
                times = h["time"]
                winds = {name:np.full((len(times), len(y), len(x)), np.nan, dtype='f4')
                         for name in ("u10","v10","u100","v100")}
            if times != h["time"]:
                raise ValueError("Model timestamps differ")
            for z in ("10","100"):
                speed = np.array(h[f"wind_speed_{z}m"], dtype=float)
                angle = np.radians(np.array(h[f"wind_direction_{z}m"], dtype=float))
                winds["u"+z][:,i,j] = -speed*np.sin(angle)
                winds["v"+z][:,i,j] = -speed*np.cos(angle)
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        path = Path(tmp)/"winds.nc"
        with netCDF4.Dataset(path,"w") as ds:
            ds.title = "ERA5 via Open-Meteo CC BY 4.0, sampled every 0.5 degree"
            for name, values, units in (("lat", y, "degrees_north"), ("lon", x, "degrees_east"),
                    ("time", np.arange(len(times)), f"hours since {times[0].replace('T',' ')}:00 UTC")):
                ds.createDimension(name, len(values))
                v = ds.createVariable(name, "f8", (name,))
                v[:] = values
                v.units = units
            for name, arr in winds.items():
                v = ds.createVariable(name, "f4", ("time","lat","lon"), zlib=True, fill_value=np.nan)
                v[:] = arr
                v.units = "m s-1"
                v.long_name = ("eastward" if name.startswith("u") else "northward")+" wind at "+name[1:]+" m"
        valid = np.where(np.isfinite(winds["u10"]).all(axis=(1,2)))[0]
        print(len(valid), times[valid[-1]])
        save(key, dict(kind="era5", source=urls, lastComplete=times[valid[-1]]+"Z"), {"nc":path.read_bytes()})


if __name__ == "__main__":
    historical()
