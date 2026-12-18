# Bangkok aligned observations · 2026-12-18-bangkok-v1

Use this local research release to compare aerosol optical depth (AOD), brightness temperature, winds and measured PM2.5 at a satellite orbit time. It covers the frozen June 15 to December 14, 2026 science calendar with 39 selected Himawari scans and stations through December 15. The pairs are retrospective. All 556 AOD slices were produced more than six hours after their orbit labels.

## Read the ZIP independently

Compare the ZIP's SHA-256 with the separate `.zip.sha256` file before extraction. Extract into an empty directory with at least 1.2 GB free. From that directory, use Python 3.13 and a separate environment. These PowerShell commands leave the extracted files unchanged.

```powershell
py -3.13 -m venv ..\bangkok-reader
..\bangkok-reader\Scripts\python.exe -m pip install -r requirements.txt
..\bangkok-reader\Scripts\python.exe -I -B verify.py
..\bangkok-reader\Scripts\python.exe -I -B load_scene.py
```

`verify.py` checks every entry against `SHA256SUMS`, reprojects the grid and stations, recalculates masks and temperatures, checks station patches and signed offsets, and checks every wind cell against the included coarse file. It fails on missing, altered or extra top-level files. `load_scene.py` reads one slice at a time without the collector or the original HDF files.

- **Person 2** can filter `station_orbits.csv` to `paired=1` for the 132 station comparisons. Use `thermal_clear=1` as an additional filter for the 124 with all three bands usable at the station center. Preserve the station ID in every key. Missing data and later observations remain explicit.
- **Person 3** can use the same loader's x and y centers, screened AOD, screened Band 13, masks and two wind levels. Plot the station points at their inventory coordinates. Two points share a grid cell. Use the actual segment interval when labeling the infrared layer.

| Reference in UTC | Indices in order of orbit, thermal, wind | Median AOD at [81, 81] | Station hour | PM2.5 for bkp128t and bkp78t in µg/m³ |
|---|---|---:|---|---|
| 2026-10-24 01:20 Terra | 418, 9, 3145 | 0.343 | 01:00 | 12.1 and 25.1 |
| 2026-11-20 02:30 Terra | 507, 29, 3794 | 0.026 | 02:00 | 10.2 and 22.0 |

## Files and coordinates

`schema.json` lists the dimensions, variables, types, units and CSV columns. All indices start at zero. A blank CSV time or value is unknown or unmatched. An empty PM2.5 value has an explicit reason. A floating-point NaN is missing or screened. Preserve zero readings. Read flags as integers, including zero. For unmodified integer words in netCDF4 use `ds.set_auto_mask(False)`.

| File | Shape or key | Content |
|---|---|---|
| `modis.nc` | 556 orbits or 183 days × 160 × 160 | Screened `aod550`, original counts and QA, day and night `lst_*` in K, LST counts, QC, local solar view hours and status. `aod_present` and `lst_present` distinguish absent daily sources. |
| `thermal.nc` | 39 scans × 160 × 160 | Unscreened `bt11`, `bt13`, `bt15` in K, source counts, per-band status, NOAA mask and quality, zero-based native full-disk indices. |
| `wind.nc` | 4,392 hours × 160 × 160 | `u10`, `v10`, `u100`, `v100` in m/s, with one common status. Positive u points east and positive v points north. Heights are meters above the surface. |
| `era5_source.nc` | 4,392 hours × 5 × 5 | Original Earth-relative wind components on increasing latitude and longitude. |
| `station_hours.csv` | station_id, station_utc | 10,258 readings and 656 explicit nulls within the 1,819-hour station window. No future targets or interpolated PM. |
| `station_orbits.csv` | orbit_index, station_id | 3,336 candidates. `valid_cells` counts usable AOD pixels in a centered 3 × 3 patch. `aod550` is its median when at least three pass. `paired` additionally requires a reported station value. |
| `orbits.csv` | orbit_index | Reference time, raw source stamp, platform, per-class counts, thermal and wind keys, signed offsets, ages, availability and station target hour. T means Terra and A means Aqua. |
| `thermal_scans.csv`, `segments.csv` | thermal_index, then band | Nominal labels, observation intervals, processing and receipt clocks, calibration coefficients, all four HSD flag bytes in hexadecimal, source IDs, hashes and coverage. |
| `daily.csv`, `lst_coverage.csv`, `wind_hours.csv` | UTC date, date and phase, or valid hour | Source presence and usable cells. AOD daily coverage is a union. The two display fractions are historical context. No display images are included. |
| `station_coverage.csv`, `station_gaps.csv` | station, then gap interval | Locations, row and column, coverage, and inclusive gaps. Horizon counts are inherited audit statistics. |
| `windows.csv` | orbit_utc, platform | Selection, missing sites, requested nominal slot, actual indices, time offset and usable cells. |
| `pm_clock_check.csv`, `receiver_clocks.csv` | station or pass | Independent clock checks and unresolved evidence. |
| `modis_sources.csv`, `cloud_sources.json`, `provenance.json` | input ID | Source checksums, URLs, bounds, sensor metadata, parent ZIP identity and clock references. |

The study grid is EPSG:32647, WGS 84 / UTM zone 47N. West, south, east and north edges are 611000, 1439000, 771000 and 1599000 m. Centers are `x = 611500 + 1000 × column` and `y = 1598500 − 1000 × row`. Row zero is north. Two-dimensional lon and lat are in degrees. Station cells use the current Air4Thai inventory. Historical moves remain unverified.

MODIS samples are nominally 1 km. Himawari infrared and cloud data are nominally 2 km at nadir. Nearest-pixel mapping repeats some observations on the 1 km output grid. The team's native-resolution requirement remains unconfirmed. The ERA5 input is sampled every 0.5°. Bilinear interpolation uses the four surrounding latitude and longitude nodes separately for each signed component and height. The vectors remain Earth-relative. Resampling adds no independent measurements. All 120 wind hours on December 10–14 remain missing.

## Selection and clocks

Every archived orbit with at least one usable AOD neighborhood and reported PM was selected. Daily coverage, the four station gap intervals and the hourly wind grid were checked. All 35 selected times on 28 dates had complete winds. Four sites reported at the October 5 window, five at three more early October windows and all six at the remaining 31. This selection favors places and times with usable aerosol retrievals. It does not measure overall cloud frequency.

Acquisition used the nearest ten-minute nominal Himawari start, earlier on a tie. There are 34 new scans and five October 24 reference scans, including four surrounding times. The actual join tests every orbit against the closest **Band 13 segment midpoint** within five minutes inclusive. This approximates acquisition over the region. Keep the band-specific segment bounds for uncertainty. No line-time or cloud-parallax correction was applied. The 35 selected scans also lie within five minutes of four adjacent orbit stamps, yielding 39 matches to 35 distinct scans and 517 unmatched orbit rows. The four surrounding October scans remain available for inspection.

Station and wind joins use the nearest UTC hour within 30 minutes inclusive, earlier on ties. A missing value stays unmatched. The two December 10 orbit stamps have no wind. Station labels are converted from ICT (UTC+7). Each signed offset is matched time minus orbit time in seconds. Age is the negative of the offset. A negative age means later data. There are 34 later station labels among 132 pairs. Keep observation, nominal start, production, publication, model issue, valid time, source receipt and derived record times separate. S3 last modification does not establish initial publication. Unknowns remain blank or explicitly marked. The ERA5 issue time was not retained. `record_utc` is a saved manifest time. First receipt for the original 15 HSD segments is unknown. Their cache times refer to the recheck.

The [PCD explanation](https://epo08.pcd.go.th/th/news/detail/180206) distinguishes hourly readings from the 24-hour display. At 18:00 ICT on December 15, the separately saved display matches all six means of the latest 24 hour labels including 18:00 to one decimal place. Excluding 18:00 matches two. The original reporting interval's start or end convention remains unconfirmed. No hour was shifted.

The [KMITL archive](https://thailand.wxbunka.com/archive.html) gives December 15 at 09:09 UTC and 16:09 ICT. The saved portal string gives 09:09 ICT. The dataset epoch is 09:15:35.264 UTC. For an independent plausibility check, [SatNOGS orbital elements for METEOR M2-4](https://db.satnogs.org/satellite/VSVI-4798-5613-4587-2414/) were propagated with [SGP4](https://pypi.org/project/sgp4/) at the approximate KMITL study point. Elevation is −52.47° at the portal instant and +10.85° at the dataset epoch. This cannot determine the exact start or validate navigation. All four passes are excluded.

## Screening and traceable samples

Only status **4** is accepted. Status 0 is missing, 1 cloud-affected, 2 invalid or rejected, and 3 uncertain cloud status. Check the original flags for the specific reason. For wind only 0 and 4 occur.

- **AOD** uses the HDF bounds and 0.001 scale. QA zero means missing. Low three bits 2, 3 or 5 mean possible cloud, cloud or shadow. Other undefined cloud codes with low bits zero are uncertain. Accept only a valid count with low 12 QA bits equal to 1. Remaining rejections include water and adjacency flags. See the [MAIAC quality fields](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MCD19A2_GRANULES).
- **Land-surface temperature** retains both day and night counts. Multiply valid counts from 7500 to 65535 by 0.02 K. Require `(qc & 207) == 0` for use. Low two bits 2 mean cloud. A fill count with zero QC is missing. Other rejections are invalid. Missing daily files have zero counts and zero QC placeholders. Solar hours are separate from the UTC date label. See the [Aqua LST quality fields](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MYD11A1).
- **Infrared** uses the [JMA HSD specification](https://www.data.jma.go.jp/mscweb/en/himawari89/space_segment/hsd_sample/HS_D_users_guide_en_v13.pdf), radiance gain and intercept, inverse Planck function and sensor polynomial. Count 65534 means outside. Error counts, nonpositive radiance, invalid depth and nonzero operational flags are rejected. Original temperatures are retained wherever calibration is possible.
- **Clouds** use the contemporaneous NOAA [Enterprise Cloud Mask](https://www.ospo.noaa.gov/Products/Suites/files/atbd/Cloud_Mask_Enterprise_ATBD_v1.1_2016.pdf) and the codes stored in each AHI-CMSK file. Only CloudMask 0 with zero pixel and granule quality flags qualifies. Codes 2 and 3 indicate probable and confident cloud. Code 1, absent flags (−128) or failed quality checks are uncertain. Every source subset was checked against the HSD projection to within 0.00001° in both axes. The cloud index records SHA-256 per downloaded HTTP range and for the saved subset. Its S3 ETag identifies the full object.

| Sample in zero-based indices | Original evidence | Result |
|---|---|---|
| Band 13, scan 9, [81, 81] | Count 1711, cloud 0, quality 0 | 292.933 K, usable |
| Band 13, scan 9, [82, 75] | Cloud 3, quality 0 | 293.562 K retained, rejected for cloud |
| Band 13, scan 9, [87, 92] | Cloud 1, quality 0 | 292.643 K retained, uncertain |
| AOD orbit 418, [77, 84] | Count 372, QA 865 | Invalid under strict QA |
| AOD orbit 0, [81, 81] | Fill −28672, QA 0 | Missing and NaN |

## Sources and use

Credit NASA LP DAAC [MCD19A2.061](https://doi.org/10.5067/MODIS/MCD19A2.061) and [MYD11A1.061](https://doi.org/10.5067/MODIS/MYD11A1.061). Credit JMA Himawari-9 and NOAA NESDIS, accessed on December 17 UTC via the [NOAA open archive](https://registry.opendata.aws/noaa-himawari/). Calibration, filtering, subsetting, resampling and timing joins are team processing. No provider endorsement is implied.

Contains modified Copernicus Climate Change Service / ECMWF ERA5 information obtained through [Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api). Speed and meteorological from-bearing were converted to signed components and interpolated. Keep the [data terms](https://open-meteo.com/en/licence) and [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) attribution.

Credit Thailand's Pollution Control Department, Air4Thai. Keep this package private pending confirmation of bulk hourly reuse terms. See the [PCD data service manual](https://www.pcd.go.th/wp-content/uploads/2024/04/pcdnew-2024-04-26_02-01-12_124272.pdf). The ZIP omits original receiver frames, HDF files, full-disk cloud files, raw station responses and credentials.
