# DustForcast — Thailand satellite and PM2.5 project

**From a Git checkout.** This repository includes the source, documentation, tests and four audit tables used to select observation windows. Install the test dependencies with `py -3.13 -m pip install -r requirements-alignment.txt` and run `py -3.13 -B -m unittest discover -s tests`. Links to local observations, generated reports, images, releases and Drive folders require the original workspace. A fresh checkout alone cannot display saved observations or rebuild the dataset.

**Drive configuration.** Use `collect.py --local-only` to collect without uploading. Uploads require the `gdrive:` rclone remote and a destination folder ID in `local/drive-folder.txt`. Keep that file and `local/drive-links.md` outside Git.

**Current work · Person 1 — Data Pipeline & Satellite Specialist.** Follow the [five active milestones](PLAN.md) from data acquisition through delivery of a time-aligned dataset on the Bangkok 1 km grid. See [where to resume](PLAN.md#where-to-resume) for the next task.

> **Warning for future sessions** — The [former eight-stage team roadmap](LATER.md) is inactive. Use it only as background unless the user explicitly requests a deferred task. See [project instructions](AGENTS.md).

**Aligned release · 18 December 2026.** Start with the [local Bangkok ZIP](releases/2026-12-18-bangkok-v1.zip) (1.09 GB), its [SHA-256](releases/2026-12-18-bangkok-v1.zip.sha256) and the [reading guide](releases/2026-12-18-bangkok-v1/README.md). The [loader](releases/2026-12-18-bangkok-v1/load_scene.py) opens the October 24 reference and November 20 example. The new data include 39 calibrated infrared scans with cloud masks, all four hourly wind components and 132 retrospective station–orbit pairs. Of those, 124 have usable thermal data at the station center. Himawari IR remains nominally 2 km at nadir on the 1 km output grid. The assignment's native-resolution requirement remains unconfirmed.

The ZIP is local. At the December 18 check the [private release folder](local/drive-links.md) contained only its verified checksum. Google Drive rejected the ZIP upload because the shared client reached its API quota. See [transfer status](PLAN.md#where-to-resume). The monitor's Drive button opens the previous release's backup.

## Explore the Bangkok observations

**View images without Python.** Open the [35-page PDF](releases/2026-12-18-bangkok-v1-images.pdf) or extract the [PNG collection](releases/2026-12-18-bangkok-v1-images.zip) into its own folder. These previews use the 35 passes with at least one station match. The original data ZIP stores the satellite measurements as numerical grids in NetCDF files. Keep the previews outside the extracted data folder so its checksums and file list remain verifiable.

**Try page 8.** On October 24, Terra observed Bangkok at 08:20 ICT. The left map shows aerosol optical depth (AOD), the center map shows cloud-screened Band 13 brightness temperature, and the table shows the nearest hourly PM2.5 readings at 08:00. Gray and dashes indicate unavailable or screened values. Zero is a valid reading.

1. In the [image index](releases/2026-12-18-bangkok-v1-images/index.csv), find page 8. The file name starts with the orbit number, `418`.
2. Open [station_orbits.csv](releases/2026-12-18-bangkok-v1/station_orbits.csv) in Excel and filter `orbit_index` to `418` and `paired` to `1`. The six rows match the table on page 8. Use [station_hours.csv](releases/2026-12-18-bangkok-v1/station_hours.csv) for hourly readings between satellite passes.
3. To use the grids in Python, follow the [reader setup](releases/2026-12-18-bangkok-v1/README.md#read-the-zip-independently). Start Python from the extracted dataset folder, then run the following example. Pick another time and platform from the index to change the scene.

```python
from load_scene import load

orbit, x, y, aod, temperature, status, wind, stations = load("2026-10-24T01:20:00Z", "T")
print(aod.shape, temperature[81, 81])  # (160, 160) and about 292.93 K
for site in stations:
    print(site["station_id"], site["aod550"], site["pm25"])
```

To regenerate the PDF and PNGs on this computer, run `py -3.13 -B examples/export_images.py` from the project root. It uses the extracted data, Matplotlib and the local map boundaries.

### Compare passes

Start with [November 24, morning and afternoon](examples/bangkok-nov24.png). The six stations all recorded lower PM2.5 at 16:00 than at 09:00. Their median fell from 36.65 to 11.95 µg/m³. Usable aerosol optical depth (AOD) coverage changed from 71.2% to 30.4% of the grid. Restricting the comparison to the 6,464 cells observed twice, median AOD rose from 0.185 to 0.208. AOD measures the atmospheric column, while stations measure particles near the ground. These summaries cover different locations and heights. They cannot identify what caused the change.

Scan [all 35 passes](examples/bangkok-matches.png) to find a comparison. Each row has a satellite time and a separate station hour. A gray pair means that the station and satellite could not be matched. A station reading may still exist. An asterisk marks the eight pairs without a usable three-band thermal measurement at the station center.

Open the [two Bangkok maps and station charts](examples/bangkok-scenes.png). Read across each row to compare aerosol optical depth (AOD) and 10 m wind, cloud-screened infrared brightness temperature and the six ground readings. Arrows point downwind. Gray areas have no usable value. The two dates use the same scales. The [nine-cell example](releases/2026-12-18-bangkok-v1-preview.png) zooms in on the ring. These examples use Bangkok time (ICT). Add seven hours to the UTC times in the reader and CSV files.

Run `py -3.13 -B examples/compare_scenes.py` from the project root to redraw the two comparisons and the station table with the local data, monitor boundaries and Matplotlib (tested with 3.11.2). The examples sit outside the verified ZIP. The maps show historical observations. Wind arrows describe the modeled wind at the labeled hour. They cannot establish the path of a dust plume between observations.

1. Open [station_orbits.csv](releases/2026-12-18-bangkok-v1/station_orbits.csv) in a spreadsheet. Filter `paired` to `1` for the 132 matches. Add `thermal_clear = 1` if you need all three thermal bands at the station. This leaves 124 rows.
2. Filter `orbit_index` to `418` for October 24 or `507` for November 20. Compare `bkp128t` (Phra Nakhon Park) with `bkp78t` (Lat Krabang Hospital). Keep both station IDs even though they share cell [81, 81].
3. Read `aod550` as the median aerosol optical depth across usable cells in the 3 × 3 neighborhood. The calculation requires at least three usable cells. On October 24 the center is 0.338 and the median is 0.343. The separate `pm25` readings at 08:00 ICT are 12.1 and 25.1 µg/m³. The satellite time is 08:20 ICT.

To print both examples, including Band 13 temperature and wind components, run the local reader in PowerShell from the project root.

```powershell
.\local\2026-12-18-bangkok-v1\check-env\Scripts\python.exe -I -B .\releases\2026-12-18-bangkok-v1\load_scene.py
```

For a fresh download, follow the [reader setup](releases/2026-12-18-bangkok-v1/README.md#read-the-zip-independently) in the ZIP. The [map monitor](index.html) displays the older observation archive. Its time slider changes the imagery while the side panels show the latest saved readings.

**Frozen reference from 15 December 2026.** The [snapshot audit](AUDIT.md) checked the original NASA grids, station targets, source clocks, coverage gaps and October thermal case. The 132 satellite–station pairs are suitable for retrospective comparisons. All archived aerosol files exceeded the proposed six-hour age limit at production. The [data contract](DATA_CONTRACT.md) describes fields, units, masks and a worked example.

**No recurring task is installed.** Opening the monitor reads saved files. It does not start downloading data or uploading to Drive. To verify the local snapshot offline, run `py -B -m audit` from this folder. See [reproduction instructions](AUDIT.md#reproduce-the-checks) for the optional online check of the original thermal data.

## Reproduce the aligned data

The [alignment package](alignment/) uses the verified December 15 archive, the NASA cache and versioned Himawari and clock inputs under `local/2026-12-18-bangkok-v1/`. Its outputs stay under `releases/`, separate from the monitor and collector. The reader package needs only the dependencies in [alignment/requirements.txt](alignment/requirements.txt). The producer uses [requirements-alignment.txt](requirements-alignment.txt), which includes the original audit dependencies.

From the project root with Python 3.13, use these offline checks.

```powershell
py -B -m unittest discover -s tests -v
py -B -m audit
py -B -m alignment
py -B -m alignment --reproduce
```

The first two commands check the code and frozen inputs. The third verifies the local archive checksum, compares every ZIP member with its extracted file, and runs the standalone reader checks. The last rebuilds in a temporary directory and compares the complete ZIP byte for byte. Allow about 2.5 GB of free space for the temporary build.

For a first build with the original versioned cache and no existing output, use `py -B -m alignment --build`. It refuses to overwrite any release component. Preserve the cache and receipt files. The optional one-time acquisition commands below contact public providers. They neither schedule collection nor upload anything.

```powershell
py -B -m alignment.acquire --segments
py -B -m alignment.clouds
py -B -m alignment.clocks --fetch
```

These read 117 full HSD segments, selected blocks of 39 cloud products, the KMITL archive and a SatNOGS orbital record. A completed cache entry is checked and reused. Fresh downloads have new receipts. The KMITL page and orbital elements change, so retain the original copies for this release. The orbital comparison requires elements within five days of the receiver passes. Use a separate release ID for changes to source versions, grid, station, mask or time conventions. Do not substitute a new download time for an earlier receipt.

## Inspect the December 15 snapshot

| Item | Use |
|---|---|
| [Local monitor](index.html) | Open in a desktop browser from this folder. Keep `web/`, `local/status.js`, `observations/` and `reports/` beside it. Select aerosol, true color or IR. The time slider changes the images while the side panels retain the latest saved readings. |
| [Initial team ZIP](observations/2026-12/2026-12-15-team.zip) | Frozen numerical release for modeling and visualization. Contains station targets, quality-controlled grids, weather fields, the October IR case, paired data and a schema. |
| [Station table](stations.csv) | Six station series, model-point weather and three future targets. See the data contract before selecting training inputs. |
| [Corrected hourly context](reports/2026-12-15/hourly_utc.csv) and [map coverage](coverage.csv) | The monitor exports the corrected CSV for this snapshot. Station and weather times remain in ICT. Image paths change at 07:00 ICT to follow UTC dates. The [original overview](hourly.csv) is retained until the next monitor rebuild. |
| [Daily science coverage](reports/2026-12-15/daily.csv) and [station gaps](reports/2026-12-15/station_gaps.csv) | Inspect usable cells separately from file availability, and check how missing hours affect each station. |
| [December 15 observation backup](local/drive-links.md) | The monitor and collector use this older folder. On December 18, Drive showed reader access for anyone with the link on both this folder and `2026-12/`. Check access before adding data. Keep the aligned release separate. |

The monitor is a research prototype. It has no validated forecast, continuous health-warning service or automatic background collection. Confirm station averaging intervals, receiver timing and [redistribution terms](AUDIT.md#source-use-and-attribution) before publication.

## Prototype boundaries

`observations.py` handles daily display maps, `satellite.py` receiver products and IR tiles, and `ground.py` weather and stations. `earthdata.py`, `science.py`, `thermal.py` and `winds.py` produced the scientific inputs. `handoff.py` packages the numerical release. `monitor.py` renders the local data index. `collect.py` coordinates one poll and `backup.py` targets the owner's configured Drive folder. The [audit package](audit/) verifies the frozen release independently of collection.

The collector can write to Drive if invoked. The snapshot is already present and requires no execution. The original NASA HDF files are in the local cache. The December 15 backup contains processed science products and provenance, excluding that raw cache, credentials and application PDFs. The configured rclone remote emitted a shared-client retirement warning. Review [rclone's Google Drive setup guidance](https://rclone.org/drive/#making-your-own-client-id) before relying on unattended backups. Keep the local cache, account-specific configuration and workspace private.

Keep source credits with the data release. See the [source-use and attribution review](AUDIT.md#source-use-and-attribution).
