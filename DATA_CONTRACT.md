# Data contract for satellite, modeling and visualization work

This document describes the **15 December 2026 research snapshot**. Follow [PLAN.md](PLAN.md) for current Person 1 work. Forecasting and visualization proposals are deferred reference material for the wider team. All paths in the tables are relative to the extracted [team ZIP](observations/2026-12/2026-12-15-team.zip) unless stated otherwise. The archive contains 29 entries. It carries processed observations and provenance, with no credentials. The original source files remain separate.

## What is available

The [snapshot audit](AUDIT.md) verifies the saved release and adds [daily coverage](reports/2026-12-15/daily.csv), [station gaps](reports/2026-12-15/station_gaps.csv) and [orbit production times](reports/2026-12-15/orbits.csv). These companion files remain outside the frozen ZIP. No archived aerosol slice met the proposed six-hour age limit. The [corrected hourly overview](reports/2026-12-15/hourly_utc.csv) uses UTC dates for display paths and retains the original ICT readings.

| Dataset | Observed coverage | Important limit |
|---|---|---|
| NASA GIBS display layers | June 15 through December 14, 2026, inclusive. 183 true-color dates and 179 aerosol dates | The four blank aerosol dates were December 4, 5, 8 and 9. The footprint extends beyond Thailand. Display coverage is independent of science availability. |
| NASA MCD19A2.061 | 176 daily source granules, 556 orbit slices for tile h27v07 | Some orbital slices contain no usable pixels over Bangkok. An orbit count is not a count of independent local observations. |
| NASA MYD11A1.061 | 179 daily granules with day and night land-surface temperature | Data are delayed. Cloud filtering can leave most cells empty. |
| Air4Thai hourly stations | 10,258 non-empty PM2.5 values from six stations. Available hours start October 1 ICT and extend through December 15 at 18:00 ICT | Individual start dates and gaps vary. Phra Nakhon Park's first non-empty reading in this extract is October 22. |
| Regional ERA5 wind | 5 × 5 grid with 4,272 complete 10 m wind hours from June 15 through December 9 UTC | File time axis extends through December 14. Missing later values remain masked. |
| Himawari science example | Five nominal scan starts from 00:20 to 02:20 UTC on October 24 at 30-minute intervals | Only this case has quantitative AHI bands in this release. Dashboard IR imagery is a different display product. |
| Station and satellite coincidences | 132 station–orbit pairs over 35 orbital time stamps on 28 UTC dates | There are 108 unique cell–time combinations. The six stations represent five distinct 1 km cells. |

The main workspace also retains four recent WxBunka receiver passes from December 14–15. The historical backfill covers the national daily maps and Bangkok satellite science products. It does not establish six months of receiver coverage.

## Files for Person 2

| File | Primary key | Interpretation |
|---|---|---|
| `stations.csv` | `utc, station` | 26,466 station-hour rows including hours with weather but missing PM. IDs must be read as strings. |
| `data/*-grid-*.nc` | orbit or product day, row, column | Seven NetCDF files containing numerical AOD, quality flags, surface temperature and grid coordinates. NetCDF is a scientific array file with named dimensions and units. |
| `data/*-grid-*.csv` | `orbit_utc, platform, station_id` | Candidate station neighborhoods, including unusable ones. Check the valid-pixel count. |
| `coincidences.csv` | `orbit_utc, platform, station_id` | Retrospective satellite–station pairs with a nonempty PM measurement. |
| `data/2026-12-14-era5.nc` | time, latitude, longitude | Coarse spatial wind components in m/s at 10 m and 100 m above the surface. |
| `data/2026-10-24-ahi-0020-0220.nc` | time, row, column | Calibrated Himawari brightness temperatures on the study grid. |
| `data/*.record.json` | product ID | Source references, hashes and retrieval metadata. Asset paths refer to the collector workspace. Match their basenames to files in the ZIP. |
| `coverage.csv`, `schema.json` | day, or whole release | Display-layer coverage and a short field guide. The imagery paths in this CSV refer to the local workspace. |

### Shared spatial convention

| Property | Value |
|---|---|
| Coordinate reference | WGS 84 / UTM zone 47N, EPSG 32647, meters |
| Shape and bounds | 160 rows × 160 columns. West 611000 m, east 771000 m, south 1439000 m, north 1599000 m |
| Pixel center | `x = 611500 + 1000 × column` and `y = 1598500 − 1000 × row` |
| Index order | Zero-based row first, then column. Row 0 is north. Longitude and latitude arrays have dimensions `(y, x)`. |
| Station placement | Nearest grid center. Points remain individual station measurements. |
| Native resolution | MODIS nominal 1 km, AHI IR nominal 2 km at nadir. The ERA5 sample grid spacing is 0.5°. No interpolation creates new independent measurements. |

The six stations occupy the following cells. Coordinates in the export come from the current Air4Thai inventory. Check station history for moves before interpreting historical spatial differences.

| ID | Short name | Row | Column |
|---|---|---:|---:|
| 61t | Bodindecha School | 76 | 63 |
| bkp117t | Suan Luang Rama IX | 85 | 68 |
| bkp118t | Queen Sirikit Park | 76 | 76 |
| bkp128t | Phra Nakhon Park | 81 | 81 |
| bkp129t | Nong Chok Park | 66 | 89 |
| bkp78t | Lat Krabang Hospital | 81 | 81 |

### Measurement rules

**Aerosol optical depth.** `aod550[orbit,y,x]` is dimensionless, already scaled. The source field is `Optical_Depth_055`. Read the file's fill value, valid range and scale of 0.001. Do not rescale the exported floats. The original unsigned quality word is `aod_qa`. The initial strict screening rule uses the [MAIAC quality definition](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MCD19A2_GRANULES).

```python
clear = (qa & 7) == 1
land = ((qa >> 3) & 3) == 0
normal_neighbors = ((qa >> 5) & 7) == 0
best = ((qa >> 8) & 15) == 0
use = clear & land & normal_neighbors & best
```

A rejected value is NaN. AOD model bits and thermal colors alone are insufficient to identify aerosol type. Dates are distributed across separate orbit and daily axes. The `platform` field uses T for Terra and A for Aqua. Use the orbit stamp as an approximation until scan timing is independently confirmed.

**Surface temperature.** `lst_day` and `lst_night` are land-surface temperature in kelvin. The export applies the 0.02 K scale, excludes fill and out-of-range samples, requires good mandatory quality and data quality, and selects the lowest reported LST error class. The original quality words are `qc_day` and `qc_night`. The `view_day` and `view_night` variables are decimal local solar hours. The `day` coordinate is a daily product label. Never treat local solar time as Bangkok civil time without conversion. See the [MYD11A1 band and quality definitions](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MYD11A1).

**Thermal IR.** `bt11`, `bt13` and `bt15` contain brightness temperatures in kelvin at approximately 8.6, 10.4 and 12.4 µm. The case reader uses the HSD projection, gain, offset and Planck correction terms, then nearest-pixel mapping. Review against an independent reader before making quantitative claims. It uses nominal segment navigation and scan times with no cloud-height parallax correction. Cloud motion can look like aerosol motion. Compare with the [JMA file specification](https://www.data.jma.go.jp/mscweb/en/himawari89/space_segment/hsd_sample/HS_D_users_guide_en_v13.pdf).

**Stations and winds.** `pm25` is the hourly measure in µg/m³. The columns `pm25_t1`, `pm25_t3` and `pm25_t6` contain future measurements from the same station at exact elapsed hours. **Exclude them from every input feature set.** Values in `rh_pct`, `rain_mm` and `boundary_layer_m` represent relative humidity, precipitation and boundary-layer height. The station table repeats a single modeled location near KMITL. Use the separate ERA5 file for spatial context. The source tag `archive` or `forecast` identifies the weather endpoint. It does not establish availability at historical issue time.

For a meteorological wind *from* bearing θ, clockwise from north, and speed s in m/s, compute `u = −s sin(θ)` and `v = −s cos(θ)` after converting degrees to radians. Positive u points east. Positive v points north. A wind from 90° at 2 m/s has u = −2 and v ≈ 0. A one-hour translation is approximately −7.2 columns on this grid. Use the negative of northward displacement for row changes. For longer transport calculations, rotate earth-relative components into projected grid axes or integrate geographically.

### Time pairing and leakage

1. Convert the original station ICT hour to timezone-aware UTC. The source convention for the beginning or end of the averaging window still needs confirmation.
2. At each orbital stamp, collect a centered 3 × 3 patch. Count finite, accepted cells. Return the median only when at least three are valid. A patch summarizes approximately 3 × 3 km of the output grid.
3. For the retrospective pairing table, use the nearest station hour within 30 minutes. Exact ties go to the earlier hour. `offset_minutes = station time − orbit time`. Positive values use later station information.
4. For a prospective experiment, define `issue_utc` and `valid_utc`. Accept a feature only when its measurement time and actual availability are both at or before the issue time. Record the input age. Delayed science products may be usable only for retrospective analysis.
5. Separate issue times into chronological training, validation and held-out test blocks before any fitting or imputation. Remove boundary rows whose targets cross into the next block. Do not randomly split overlapping neighborhoods or the same episode across folds.

### Small Python reading example

This proposed example reads the October case after extracting the ZIP. It assumes Python with NumPy and netCDF4 installed. Execute from the extracted directory. It is a reading example, not a validation result.

```python
from datetime import datetime, timezone
from pathlib import Path
import csv
import netCDF4 as nc
import numpy as np

time = datetime(2026, 10, 24, 1, 20, tzinfo=timezone.utc)
with nc.Dataset(next(Path("data").glob("2026-10-grid-*.nc"))) as ds:
    index = np.flatnonzero(ds["orbit"][:] == int(time.timestamp())).item()
    patch = ds["aod550"][index, 80:83, 80:83]
    print(np.ma.median(patch))  # About 0.343 at cell [81, 81]

with open("coincidences.csv", newline="") as f:
    for row in csv.DictReader(f):
        if row["orbit_utc"] == "2026-10-24T01:20:00Z":
            print(row["station_id"], row["median_aod_550"], row["pm25"])
```

## Proposed outputs from Persons 2 and 3

> **Deferred.** These outputs belong to the [inactive team roadmap](LATER.md). Person 1 delivers the aligned inputs described in [PLAN.md](PLAN.md).

Person 2 should publish one forecast table with these fields.

| Fields | Rule |
|---|---|
| `release_id, model_id, issue_utc, valid_utc, horizon_h, station_id` | Unique forecast key. Valid time equals issue time plus the horizon. |
| `predicted_pm25, observed_pm25, baseline_pm25` | Same unit and target averaging interval. Leave the observation blank until it arrives. |
| `aod_age_h, valid_pixels, wind_level_m, quality_flag` | State what evidence supported the prediction. Distinguish missing satellite inputs from stale ones. |
| `lower_pm25, upper_pm25, interval_level` | Optional. Add these only after checking interval coverage on held-out observations. |

Person 3 should read the release ID, observation and prediction timestamps, units, masks, station IDs and spatial coordinates from the data. For a forecast-only frame, show issue and valid time. For a measurement frame, show the acquisition window. If the model cannot provide a defensible spatial field, show predictions as station markers and distinguish the underlying satellite image from those predictions.
