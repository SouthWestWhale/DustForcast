"""Freeze a dated research export containing observations and derived data only."""
import csv
from datetime import datetime, timedelta
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

from ground import csv_bytes
from observations import ROOT, ICT, save, encode, manifest
from monitor import records


def package():
    groups = records()
    export = groups["station_export"][-1]
    key = export["record"].split("/")[-1][:10]+"-team"
    if manifest(key).exists():
        return
    with (ROOT / export["assets"]["csv"]).open() as f:
        station = {(datetime.fromisoformat(r["utc"]),r["station"]):r for r in csv.DictReader(f)}
    matches = []
    payload = BytesIO()
    with ZipFile(payload,"w") as z:
        def put(name,data):
            z.writestr(ZipInfo(name),data,compress_type=ZIP_DEFLATED)
        put("stations.csv",(ROOT / export["assets"]["csv"]).read_bytes())
        put("coverage.csv",(ROOT/"coverage.csv").read_bytes())
        for rec in groups["grid"]+groups["era5"]+groups["thermal"]:
            for file in [*rec["assets"].values(),rec["record"]]:
                put("data/"+file.split("/")[-1],(ROOT/file).read_bytes())
            if rec["kind"] != "grid":
                continue
            with (ROOT/rec["assets"]["csv"]).open() as f:
                for sample in csv.DictReader(f):
                    if not sample["median_aod_550"]:
                        continue
                    stamp = datetime.fromisoformat(sample["orbit_utc"])
                    hour = stamp.replace(minute=0)
                    if stamp.minute > 30:
                        hour += timedelta(hours=1)
                    obs = station.get((hour, sample["station_id"]))
                    if obs and obs["pm25"]:
                        matches.append([*sample.values(),hour.isoformat(),int((hour-stamp).total_seconds()/60),
                                        obs["pm25"],obs["u10"],obs["v10"]])
        fields = ["orbit_utc","platform","station_id","row","column","n_clear_3x3","median_aod_550",
                  "nearest_hour_utc","offset_minutes","pm25","u10","v10"]
        put("coincidences.csv",csv_bytes(fields,sorted(matches)))
        put("schema.json",encode({
            "scope":"Bangkok study area, retrospective alignment only. No operational alerts.",
            "crs":"EPSG:32647, x east and y north in metres. Rows run north to south, 0-based.",
            "stations":"PCD Air4Thai hourly PM2.5 in ug/m3. UTC. pm25_t1/t3/t6 are future targets only.",
            "weather":"Open-Meteo CC BY 4.0, https://open-meteo.com/. u east, v north in m/s. Station CSV uses one model point near KMITL. ERA5 NetCDF has a separate coarse 5x5 grid.",
            "aod550":"NASA MCD19A2.061 dimensionless, per orbit UTC, raw QA retained. NaN means unavailable.",
            "thermal":"NASA MYD11A1.061 land surface K by day/night. view times local solar hours. AHI case file is JMA brightness temperature in K, nominal scan start UTC, 2 km at nadir.",
            "coincidences":"At least three valid pixels in 3x3. Nearest station hour within 30 minutes. Positive offsets are future measurements. Never use this table directly as live forecast features.",
            "coverage":"NASA GIBS display availability only. Image paths refer to collector workspace."}))
    save(key, dict(kind="team",matches=len(matches),source="Derived from observation records"),
         {"zip":payload.getvalue()})
    print(len(matches),"paired observations")


if __name__ == "__main__":
    package()
