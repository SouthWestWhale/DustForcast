# DustForcast data audit for 15 December 2026

**Snapshot evidence for [Person 1's active plan](PLAN.md).** Use the [frozen release](observations/2026-12/2026-12-15-team.zip) for retrospective station comparisons and satellite case studies. This release cannot establish real-time forecast skill. Modeling proposals are deferred.

The proposed maximum age for aerosol optical depth (AOD) is six hours. **None of the 556 orbit slices met that limit.** NASA produced the earliest archived file 29 h 55 min 17 s after the corresponding orbit stamp. Among orbits with a station match, the shortest delay was 31 h 9 min 13 s. Publication and download can add further delay. The same files would also fail a 12-hour limit.

This audit covers the local observation records through 11:32:26 UTC on December 15, the seven Bangkok grid files, the original NASA files and the team's 29-entry ZIP. [Machine-readable results](reports/2026-12-15/summary.json) and [record checksums and times](reports/2026-12-15/receipts.csv) identify the exact inputs. All 397 manifests, 441 referenced assets and 355 cached NASA files passed the integrity checks. These checks establish agreement between the saved sources and the derived data. They cannot establish instrument accuracy, the completeness of a provider's archive or the state of a remote backup.

## Which times are usable?

| Evidence | Finding | Consequence |
|---|---|---|
| [Orbit and production times](reports/2026-12-15/orbits.csv) | Every NASA production time in the HDF metadata agrees with the source filename. Production delays range from about 30 to 238 hours for these AOD files. | Use the exact archived versions only after their production and confirmed availability. The orbit stamp approximates acquisition. It does not date an individual scan line. |
| [Station and satellite pairs](reports/2026-12-15/pairs.csv) | Of 132 matches, 89 station hours precede the orbit, nine coincide and **34 follow it**. The signed offset is station time minus orbit time. Ties at 30 minutes go to the earlier hour. | Use the table for retrospective comparisons. A positive offset would introduce a later measurement into a forecast at the orbit time. Even earlier labels need receipt evidence. |
| Air4Thai and point weather | The local records were committed on December 15. No nonblank PM value or exported point weather hour has a retained receipt by its own timestamp. | Historical receipt time at the provider remains unknown. The saved times document this backfill. They cannot measure normal provider latency. |
| Weather model | The point series has 4,392 archive hours and 19 forecast-endpoint hours at one returned model location, 13.743409° N, 100.7438° E. Each hour repeats across all six sites. The responses lack a run identifier and issue time. | Use the series as historical context. An endpoint name cannot show which forecast existed at an earlier issue time. |
| Receiver | One portal timestamp conflicts with the dataset. Three passes have no retained portal timestamp. | Treat all four as visual evidence pending independent time and navigation checks. |

The [receipt index](reports/2026-12-15/receipts.csv) records the local manifest commit time from `retrieved`. For each key, open `observations/YYYY-MM/<key>.record.json` using the first seven key characters for the month. A derived grid's commit time belongs to the grid. The raw HDF download time and provider publication time are separate and were not retained.

### Correction to hourly image links

The original `hourly.csv` used the Bangkok calendar day to select UTC daily mosaics. For example, 06:00 ICT on October 24 falls on October 23 at 23:00 UTC. The correct image day changes at **07:00 ICT**. The [corrected hourly CSV](reports/2026-12-15/hourly_utc.csv) retains the ICT timestamps and all measurements. Only the two display paths change, across 1,288 of 4,411 rows. This includes 1,274 aerosol links and 1,288 true-color links, counting transitions to or from a blank.

The original file and team ZIP remain unchanged. Both monitor download links use the corrected copy for this build. Future exports apply the UTC conversion in [monitor.py](monitor.py). Resolve image paths relative to the project root. A daily mosaic may include imagery captured later in the day. Keep both path fields out of forecast inputs.

## Ground observations and targets

The [station coverage table](reports/2026-12-15/station_coverage.csv) uses a common 1,819-hour window from October 1 at 00:00 through December 15 at 18:00 ICT. There are **10,258 measurements out of 10,914 possible station-hours**. Another 15,552 rows in `stations.csv` belong to the earlier weather-only period. Counting them as outages would misstate station coverage.

| Station ID | First reading in ICT | Measurements | Leading blanks | Later gaps |
|---|---|---:|---:|---:|
| 61t | Oct 1, 00:00 | 1,819 | 0 | 0 |
| bkp117t | Oct 1, 00:00 | 1,819 | 0 | 0 |
| bkp118t | Oct 6, 17:00 | 1,676 | 137 | 6 |
| bkp128t | Oct 22, 09:00 | 1,306 | 513 | 0 |
| bkp129t | Oct 1, 00:00 | 1,819 | 0 | 0 |
| bkp78t | Oct 1, 00:00 | 1,819 | 0 | 0 |

All [four missing intervals](reports/2026-12-15/station_gaps.csv) correspond to explicit nulls in the saved responses. Queen Sirikit Park (`bkp118t`) has internal gaps on October 16 from 08:00 through 12:00 and December 6 at 17:00 ICT. The other 650 blanks precede the first readings at two sites. No station start date or cause of a gap can be inferred from this alone. The 144 repeated station-hours from overlapping December 14 pulls agree. One zero at Nong Chok Park on October 14 at 16:00 ICT is present in the source and retained for review.

All 26,466 station-hour keys are unique. Coordinates agree with the one saved Air4Thai inventory and independently project into five distinct cells. Historical moves, calibration records, per-reading quality flags and the start or end convention for the hourly average remain unconfirmed. The audit interprets timezone-free station labels as ICT, consistent with the collector.

| Exact future PM2.5 target | Rows with both current and future measurements |
|---|---:|
| +1 h | 10,250 |
| +3 h | 10,236 |
| +6 h | 10,216 |
| All three horizons | 10,213 |

Every future target, including blanks, matched the same station at the exact elapsed time. These are candidate counts before time splits and availability checks. Never include `pm25_t1`, `pm25_t3` or `pm25_t6` in the input features.

## Satellite and wind coverage

The [daily table](reports/2026-12-15/daily.csv) covers 183 UTC dates from June 15 through December 14. Blank science counts mean the source file is absent. Zero means a file exists but no grid cells met the selection rule. Counts use the union of valid cells across a day's orbits, so a cell counts at most once per day.

| Product | File coverage | Coverage after checks |
|---|---:|---|
| Daily display | 183 true-color and 179 aerosol images | Aerosol missing on Dec 4, 5, 8 and 9. The display fraction covers the full regional rectangle. |
| MCD19A2 aerosol | 176 files | 137 days have at least one usable Bangkok cell. On 39 days the file has none. Dec 6 and 9 have only fill quality words over the grid. |
| MYD11A1 land-surface temperature | 179 files | At least one usable daytime cell on 56 days and nighttime cell on 40 days. The two sets can overlap. View times are local solar hours. |
| ERA5 regional winds | 4,392 hourly slots | All four wind components are complete across the 5 × 5 grid for 4,272 hours. All 120 hours from Dec 10 through 14 UTC are masked. |
| Himawari | 9 December 15 display mosaics and 5 quantitative October 24 scans | The display series runs from 07:40 to 11:20 UTC with uneven spacing. Only the October case has verified temperatures. |

AOD source files are absent on December 4, 5, 8 and 11–14. Temperature files are absent on December 11–14. Those last four dates still have both display images. A blank cannot establish why a file is missing or whether a provider later published it.

Of 556 orbit slices, 217 have at least one usable cell. The [orbit table](reports/2026-12-15/orbits.csv) classifies all 14,233,600 cell observations once. It checks for a missing quality word first, then cloud, possible cloud or shadow, then remaining nonland, then the other rejection criteria. The strict mask retains 587,483 cells (4.13% of all grid cells across all slices). This denominator includes water and areas outside the observed swath. The daily `fraction_of_flagged_land` instead divides by cells with at least one nonzero quality word identifying land that day. It stays blank when there are none. This denominator varies with coverage.

The audit recomputed nearest source indices from the HDF projection, read fill values and valid ranges from each file, reapplied the [data contract](DATA_CONTRACT.md) and compared all values and flags with the NetCDF exports. Of 3,336 station neighborhoods, 188 had at least three valid cells and 132 also had a PM observation. Those 132 rows represent only **35 orbit times, 28 dates and 108 distinct cell–time combinations**.

### Reproduce the October 24 comparison

1. Find Terra at 01:20 UTC in the [orbit table](reports/2026-12-15/orbits.csv). The [October grid record](observations/2026-10/2026-10-grid-7c427ed9ed.record.json) identifies the source `MCD19A2.A2026297.h27v07.061.2026299170054.hdf` and its checksum. NASA produced it on October 26 at 17:00:54 UTC.
2. Inspect the [nine source pixels](reports/2026-12-15/october_pixel.csv). Grid cell [81, 81] maps to HDF [753, 948]. Its quality word is 1. The center value is 338 × 0.001 = 0.338. All nine cells pass screening and their median is **0.343**.
3. At the nearest station hour, 08:00 ICT, Phra Nakhon Park reported 12.1 µg/m³ and Lat Krabang Hospital reported 25.1 µg/m³. Both use that same neighborhood and an offset of −20 minutes. Keep these two sites together in spatial validation.
4. The nominal 01:20 UTC Himawari Band 13 [segment](reports/2026-12-15/ahi_segments.csv) ran from 01:22:38 to 01:24:04 UTC. All 15 original source checksums matched. A separate calculation reproduced the 384,000 brightness temperature samples to within 0.000016 K. That difference measures numerical agreement only. Nominal navigation and uncorrected cloud parallax still limit alignment.

### Receiver clock conflict

The [December 15 09:09 record](observations/2026-12/2026-12-15-meteor-0909.record.json) gives `09:09+07:00`, or 02:09 UTC. The dataset epoch converts to 09:15:35.264 UTC, **7 h 6 min 35 s later**. Valid channel stamps span 09:15:26.646–09:16:22.047 UTC across the three channels. They agree internally with the dataset. They share the same processing chain, so an independent receiver log is still needed. Do not silently shift the times by seven hours.

The [preview](observations/2026-12/2026-12-15-meteor-0909.preview.jpg) shows horizontal gaps. Of 376 primary image rows, 160 have every grayscale pixel below 6 on the 0–255 scale. The three channels have 49 missing timestamps combined. [Receiver evidence](reports/2026-12-15/receiver.csv) lists each channel, the raw frame and product hashes, composite dimensions and timing gaps. Treat negative timestamp sentinels as missing. A dark pixel alone does not establish corruption.

## Modeling handoff

> **Deferred guidance for Person 2.** The [team roadmap](LATER.md) is inactive. For current data and timing tasks, use [PLAN.md](PLAN.md).

1. **Start with retrospective persistence.** For a station with both measurements, use PM at the labeled hour as the prediction for +1, +3 or +6 hours. Mark the assumption that the current reading was immediately available. Split chronologically and remove rows whose targets cross a split. Report each horizon on identical eligible rows across models.
2. **Keep the satellite cases separate.** Use the 132 pairs to describe associations and missingness. For a live experiment, require observation time and first confirmed receipt at or before issue time. Require an archived model run issued by that time for weather forecasts. Apply the age limit after those checks. With the archived aerosol files, the eligible count is zero.
3. **Resolve remaining evidence gaps.** Confirm the PM averaging interval, station change history and quality codes with the operator. Compare the receiver label against a timestamped KMITL log. For any candidate faster aerosol product, measure actual first receipt and valid station coverage before selecting it. Record provider publication time separately when available.

## Source use and attribution

This review covers the retained inputs and the planned contest report. It does not establish blanket permission to publish the entire archive.

| Source | What to retain or confirm |
|---|---|
| NASA Earthdata and GIBS | Cite [MCD19A2.061](https://doi.org/10.5067/MODIS/MCD19A2.061) and [MYD11A1.061](https://doi.org/10.5067/MODIS/MYD11A1.061). The [aerosol](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MCD19A2_GRANULES) and [temperature](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MYD11A1) catalogs describe the quality fields and open use of LP DAAC MODIS data. Use the bounds in each source file. For example, the October AOD file caps raw values at 6,000, while the catalog lists 8,000. Credit [NASA GIBS and EOSDIS](https://gis.earthdata.nasa.gov/portal/home/item.html?id=780c03ffe3dc42e8bb03ca3b07bb283e) for display imagery. |
| WxBunka and KMITL | The [contest guidelines](https://www.wxbunka.com/cms/wp-content/uploads/2025/07/Doc.B_SatelliteObservationDataUtilizationContest_2nd_Overview_2607.pdf) describe access and analysis. Public redistribution terms for the original receiver frames and telemetry remain unconfirmed. Keep them private pending confirmation. |
| PCD Air4Thai | The [PCD explanation](https://epo08.pcd.go.th/th/news/detail/180206) distinguishes hourly PM from the 24-hour display. The [service manual](https://www.pcd.go.th/wp-content/uploads/2024/04/pcdnew-2024-04-26_02-01-12_124272.pdf) describes the data request process. Confirm reuse terms for bulk hourly records before public release. |
| Himawari | Credit JMA and NOAA for the [source segments](https://registry.opendata.aws/noaa-himawari/). Identify the calibration and reprojection as team processing using the [HSD specification](https://www.data.jma.go.jp/mscweb/en/himawari89/space_segment/hsd_sample/HS_D_users_guide_en_v13.pdf). Label edits to [JMA website imagery](https://www.jma.go.jp/jma/en/copyright.html), including the four-tile mosaics. |
| Open-Meteo | Apply the [API data license](https://open-meteo.com/en/licence) with a [CC BY 4.0 link](https://creativecommons.org/licenses/by/4.0/) and identify changes such as wind component conversion. Credit C3S/ECMWF ERA5 for the regional grid. The point archive used the [default selection](https://open-meteo.com/en/docs/historical-weather-api), so an exact underlying model per hour is unconfirmed. |
| Boundaries | Credit [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/) for its public-domain boundaries. |

## Reproduce the checks

Run from the project root with Python 3.13. The current workspace has the dependencies in the Python environment and `.packages`. A clean environment can use [requirements-audit.txt](requirements-audit.txt). The full audit requires the original observation directories and local HDF cache. The team ZIP alone supports the [smaller reading example](DATA_CONTRACT.md#small-python-reading-example).

```powershell
py -B -m unittest discover -s tests -v
py -B -m audit
```

The first command runs the regression tests. The second rechecks the frozen input set, verifies the saved Himawari evidence table and compares ten regenerated outputs byte for byte. It is offline and read-only. Later committed observations are excluded by the release cutoff. A missing, damaged or inconsistent input fails the check. Investigate the named discrepancy before regenerating reports.

To independently recheck the 15 original segments against NOAA, run `py -B -m audit.ahi`. This optional command reads the public files into memory and compares the recalculated evidence with `ahi_segments.csv`. It requires network access. To rebuild a missing report directory from the original inputs, run `py -B -m audit.ahi --write` first, then `py -B -m audit --write`. Both write only under `reports/2026-12-15/`. Neither starts a collector, schedules a task or uploads data.
