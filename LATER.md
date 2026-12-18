# Later work for the full team

> **WARNING FOR FUTURE SESSIONS — INACTIVE. Do not use this roadmap as the current plan.**
> Follow [PLAN.md](PLAN.md) for the five active Person 1 milestones. The user set this scope on 15 December 2026. A general request to continue refers to that plan. Resume a deferred item only when the user explicitly requests it.

The dates, role assignments, suggestions and instructions below describe the former team roadmap. They do not create current tasks, deadlines or permission to run collection, upload files or submit anything. If a data task appears in both documents, follow the scope and completion criteria in [the active plan](PLAN.md).

## Deferred work

- Person 2 owns the persistence baseline, forecasting models, transport experiments and model evaluation.
- Person 3 owns dashboard extensions and forecast visualization. The team shares the final report, review and submission.
- Recurring collection, unattended backups, restore drills, a live forecasting service and expansion to another region are deferred. Existing tools and saved research files remain available.

## Historical reference

The following table came from the previous README. The original eight-stage team plan follows it.

## Current prototype versus proposed work

| Area | Present in the retained prototype | Planned or unresolved |
|---|---|---|
| Local data | Daily national display images, selected receiver passes, limited IR frames, station and weather snapshots | Routine acquisition, reliable catch-up across long gaps, independent clock and sensor checks |
| Science | Audited Bangkok 1 km arrays, coarse winds, a thermal case and quality-screened station matches | Faster aerosol inputs, evidence of live receipt, daily incremental science releases and calibrated motion estimates |
| Monitoring | Local file interface, map timeline, PM chart, wind, pass review and station list | Synchronized historical panels, complete per-source status and mobile acceptance review |
| Storage | One-time private backup of observation files and derived data with checksum receipts | Resource profiling, optional Windows scheduling, periodic remote integrity checks and a restore drill |
| Forecasting | Proposed data and evaluation rules | Model training, evaluation against persistence, validation of any public-facing alert thresholds |

---

# Thailand aerosol transport project — design and implementation plan

**Prepared 15 December 2026 · Person 1, satellite data and preprocessing**

**Audit update, 15 December 2026.** The [snapshot audit](AUDIT.md) reproduced the October case, checked station targets and mapped missing coverage. None of the archived AOD files could meet the proposed six-hour age limit. Keep the station baseline retrospective until receipt times and provider conventions are verified. For live satellite inputs, evaluate a faster source against the same age and quality criteria.

## Purpose and scope

The team wants to know whether satellite aerosol observations and winds improve short-term predictions of surface PM2.5 around Lat Krabang. Person 1 should deliver a traceable set of measurements, their locations and times, and an explicit account of when a forecast could have used them. Person 2 can then compare forecasts against measured station values. Person 3 can show the same evidence on a map, including missing areas and uncertainty.

**Recommended scope for the contest** — show the national aerosol context, then evaluate a 160 × 160 km Bangkok study area centered near KMITL. Use a 1 km grid for comparison. Treat a nationwide 1 km forecast as an expansion that needs more stations, tiles and validation. The first result worth presenting is a time-aligned image sequence and a comparison against a simple baseline, even if satellite features add little skill.

The team application (Document A, page 2) proposes 1 km imagery, aerosol optical depth (AOD), thermal infrared (IR), wind and ground data. Document B (`wxbun.pdf`, pages 1–2) allows combinations of the contest data center, receiver and open sources. The judges expect an interpretation of satellite imagery. Include original observations, processing decisions and a physical interpretation in the report. The [organizer's schedule](https://www.wxbunka.com/en/eisei/) lists **31 March 2027** as the report deadline. Dates and thresholds below are proposed team decisions unless identified as observed.

## Decisions to make first

| Question | Recommendation | Evidence or tradeoff |
|---|---|---|
| What are we estimating? | Predict station PM2.5 at +1, +3 and +6 hours in µg/m³. Separately track candidate aerosol features. | AOD measures the whole atmospheric column. Surface humidity, mixing and local emissions change the relationship to outdoor concentrations. |
| What qualifies as dust? | Use “aerosol” or “haze” by default. Require independent evidence before naming mineral dust or smoke. | Color, thermal contrast or a high PM reading alone cannot identify particle composition. |
| What should run frequently? | Collect small observation updates every 30 minutes if later authorized. Refresh delayed science data daily. Start with one manual run. | A satellite overpass, an image publication and a station report each have a different clock. |
| Which dataset should Person 2 start with? | Establish an hourly station and weather baseline. Then test what recent, available AOD or IR adds on the same held-out hours. | The initial pairing table has 132 rows across just 35 orbit stamps and 28 dates. Nearby sites share pixels. These are limited independent examples for deep learning. |
| How should the team share files? | Keep raw observations and derived products separate. Give teammates a dated release with a schema and checksums. | A private Drive upload alone does not give teammates access. Sharing remains the owner's decision. |

## Proposed division of work

| Owner | Inputs | Deliverable and completion test |
|---|---|---|
| **Person 1 — data and satellite** | WxBunka, NASA, JMA, PCD and weather data | Publish dated, quality-controlled arrays, station observations, model winds, masks, provenance and a coverage report. Reproduce one pixel and one station match from the original files. |
| **Person 2 — modeling** | Versioned data from Person 1 | Return one row per issue time, horizon, station and model with prediction, outcome, uncertainty if estimated, and data availability flags. Supply predictions for identical baseline comparison rows. |
| **Person 3 — visualization and report** | Observations and masks from Person 1, held-out predictions and metrics from Person 2 | Produce an annotated case sequence, a comparison chart and a limitations table. Each panel identifies source, valid time, units, measured or modeled status and missing coverage. |

**Handoff rule** — freeze field names and coordinate conventions together before training. A change to grid, time alignment, units, masks or station membership gets a new release ID. Keep the previous version available for reproducing reported figures.

## System design

```text
WxBunka receiver ──► original pass, telemetry and review image ──► case evidence
NASA science data ─► scale, mask, locate, resample ─────────────► 1 km science grid
Himawari HSD ──────► calibrate thermal bands, project ──────────► timed IR grids
Air4Thai ──────────► normalize station IDs, time and units ─────► station table
Weather ───────────► convert wind to u and v, preserve levels ─► wind fields
                                    │
                    shared times, coordinates and provenance
                                    │
                   ┌────────────────┴─────────────────┐
              local monitor                   dated private archive
                                                      │
                                      modeling and report products
```

### Select sources by what each can establish

| Source | Person 1 should retain | Recommended use and limits |
|---|---|---|
| [WxBunka station feed](https://contest.wxbunka.com/data.json) and [KMITL archive](https://thailand.wxbunka.com/archive.html) | Pass ID, dataset and telemetry JSON, product metadata, available corrected composites and raw CADU transmission frames | Show how the receiver observed the scene. Check striping, partial passes and acquisition clocks. Establish navigation and calibration independently before pairing individual pixels. |
| [NASA MAIAC MCD19A2.061](https://doi.org/10.5067/MODIS/MCD19A2.061) | Per-orbit 550 nm AOD, quality flags and time stamp, ideally uncertainty too | Primary quantitative aerosol field over land at nominal 1 km. Daily files can contain several orbits and extensive cloud gaps. |
| [NASA Aqua MYD11A1.061](https://doi.org/10.5067/MODIS/MYD11A1.061) | Day and night land-surface temperature, quality and local solar view time | Thermal-derived surface context. A daily date does not establish the time of a plume. |
| [Himawari-9 AHI](https://registry.opendata.aws/noaa-himawari/) | Calibrated brightness temperature in bands 11, 13 and 15 with the nominal scan start, source segment and resolution | Frequent weather context and motion. IR samples have a nominal 2 km footprint at nadir and a larger footprint over Thailand. Resampling preserves that limitation. |
| [Air4Thai hourly archive](https://air4thai.pcd.go.th/webV3/#/History) | Station ID, coordinates, time, hourly PM2.5 and quality status | Training and evaluation targets. Keep the [AQI summary feed](https://air4thai.pcd.go.th/services/getNewAQI_JSON.php) separate. Confirm how PCD assigns each averaging interval before final validation. |
| [Open-Meteo historical weather](https://open-meteo.com/en/docs/historical-weather-api) and [forecast API](https://open-meteo.com/en/docs) | Eastward and northward wind, height, humidity, rain, mixing-layer height, model name, run and valid times | Use retrospective weather for physical analysis. For forecasting, select an archived model run that existed at issue time. Attribute Open-Meteo and its underlying models. |
| [NASA GIBS](https://nasa-gibs.github.io/gibs-api-docs/access-basics/) and [JMA satellite viewer](https://www.jma.go.jp/bosai/map.html#contents=himawari) | Dated true-color, aerosol and thermal display images | Browse and select cases quickly. Retrieve numerical fields from science files for statistics. |

### Processing sequence for Person 1

1. **Discover and inventory.** Query a recent window, record provider, product version, granule ID, station or geographic footprint, source time and first successful receipt. Download to a temporary file, validate its signature and shape, compute SHA-256, then commit a manifest. Skip identical content. Keep revisions distinct.
2. **Reconcile clocks.** Store observation, model issue, valid, provider publication when known, and first local availability in UTC. Display ICT as UTC+7. Retain the original time string. A portal label and archive time for the December 15 receiver pass differed by seven hours. Quarantine such matches until the dataset time and receiver logs agree. A granule stamp can differ from an individual scan line.
3. **Clean and scale.** Apply provider fill values, valid ranges and quality flags before resampling. Preserve raw flags. Keep missing data as NaN or empty cells. Reject invalid station sentinels, preserve real zero values, and log station moves or repeated timestamps. Keep physically possible small negative AOD within the stated product range for review.
4. **Prepare the common grid.** Use WGS 84 / UTM zone 47N, EPSG 32647. Map cell centers to the source projection. Use nearest-neighbor sampling for discrete flags and the initial paired science values to preserve their relationship. Project station points without spreading their readings over unmonitored cells. Interpolate coarse wind components to the target grid only when an algorithm needs it. Record source spacing and height.
5. **Control cloud and retrieval gaps.** Create separate indicators for missing source, cloud, invalid retrieval and usable measurement. Summarize valid area for the study polygon and each station neighborhood. Never interpret a cloud gap as low AOD. Test sensitivity to the quality mask and neighborhood size on development dates.
6. **Produce two joins.** For retrospective comparison, pair an orbit with a station hour within 30 minutes and save the signed offset. For forecasting, use the last observation available by issue time, save its age, and mask stale inputs. Avoid carrying an AOD value across hours without an age flag. Set an initial six-hour maximum AOD age and compare 3, 6 and 12 hours on validation data.
7. **Release and verify.** Publish the science grids, stations, weather, coverage and a machine-readable release manifest. Have Person 2 read one complete case on another machine. Check the same row, cell, time, masks and units in both implementations.

See [the data contract](DATA_CONTRACT.md) for exact coordinates, fields, equations, examples and current coverage.

## Monitoring interface and storage plan

| Screen | What the user should see and do | Failure behavior |
|---|---|---|
| Satellite monitor | Default to Bangkok/KMITL. Select Thailand or Chiang Mai, change layers, play dates or IR frames, zoom and open originals. | Keep the last valid scene with its time. Mark unavailable dates. A missing overlay must never look like a low value. |
| Ground and wind | Select a station, inspect hourly PM2.5 and the previous 24 hours, read wind speed, origin and downwind direction. | Label the most recent station and wind times independently of the selected map date. A future synchronized mode should show only matched data. |
| Receiver passes | Compare images, band availability, dimensions, dark-pixel fraction, telemetry and timestamp conflicts. | Flag short or corrupted scenes. Dark content can occur naturally at night. Require visual review. |
| Data health and export | Show last success per feed, oldest pending backup, verified file count, missing dates, valid land fraction and release download. | Mark stale sources independently. Separate incomplete download, invalid data, missing publication and failed backup. |

**Proposed storage policy.** Keep compact processed grids and the catalog locally for the contest. Keep raw originals until the team has reproduced the key results and verified a second copy. Use the private `DustForcast` Drive folder with dated, immutable releases. Upload only public observations and project-derived products. Exclude application forms, authentication files, access tokens and temporary downloads. Use checksum verification, retry failures on the next run and avoid delete propagation. Review storage monthly before deciding whether to remove anything.

**Proposed low-resource schedule.** Use a finite Windows task every 30 minutes while signed in and awake, with overlap prevention and no forced wake. Query only new passes and frames. Check station and wind updates hourly. Revisit delayed products over the previous 14 days once daily. Download large raw thermal sequences only for chosen case windows. Resume missed intervals after downtime. A PC that sleeps cannot guarantee continuous ingestion. Move to an always-on host only if overnight completeness becomes necessary.

**Decision before enabling.** Measure an unchanged poll, a normal new frame and a larger pass separately. Record elapsed time, peak memory, CPU time, network use and bytes written. Suggested targets for routine polls are under 1 minute, under 200 MB peak memory and no overlap. Review a 24-hour trial before leaving it unattended. Keep one-off history downloads outside these measurements. The current prototype is unscheduled.

## Worked case for the report

**24 October 2026, 08:20 ICT (01:20 UTC)** is a useful alignment example. At the Terra orbit stamp, all six station neighborhoods had a usable median under the initial selection rule. Inspect the Himawari sequence from 07:20 to 09:20 ICT at 30-minute spacing. Compare cloud evolution with the AOD retrieval mask before drawing a plume boundary.

At Phra Nakhon Park and Lat Krabang Hospital, the same 1 km cell yielded a 3 × 3 median AOD of 0.343. The two stations reported **12.1 and 25.1 µg/m³**, respectively, at 08:00 ICT. This is direct evidence that a single satellite value can coincide with different local concentrations. Investigate site surroundings, humidity, timestamp conventions and sensor quality. The observation alone cannot establish the cause.

Proposed figure sequence for Person 3.

1. Show regional true color, MAIAC AOD and the quality mask with both station IDs.
2. Compare the five thermal frames, annotated with times and wind direction. Use the [JMA Dust RGB guide](https://www.data.jma.go.jp/mscweb/ja/prod/rgb_dst.html) for band interpretation. Treat moving cloud edges as a competing explanation.
3. Plot the six station series with an overpass marker. Report sample counts and signed offsets. Include a low-aerosol comparison day and a cloudy failure case selected by documented rules.
4. Show held-out errors for persistence, weather-only and satellite-assisted models on the same timestamps. Separate this exploratory case from final test dates.

## Modeling and warning handoff

**Person 2.** Begin with persistence, where the prediction equals the latest available PM2.5. Compare a regularized station-and-weather model, then add available aerosol, age and quality indicators. For transport, use a wind-driven displacement estimate as the first comparison. For example, a constant eastward component of 2 m/s moves a passive feature 7.2 km in one hour. Check sign and travel distance against independent imagery. Wind shear, deposition, local emissions, vertical mixing and cloud evolution can invalidate this simplification.

Use chronological splits and a gap at least as long as the maximum forecast horizon. Hold out entire episodes together. For spatial validation, keep stations in the same grid cell in one fold. Report MAE, RMSE, mean bias, sample count, missingness and improvement over persistence at each horizon. Add R² only for targets with nonzero variance. Show results both across all eligible hours and on a common clear-sky subset. If the satellite model loses to persistence, report that finding and the circumstances.

**Person 3.** Show observations, predictions and uncertainty with distinct legends and issue times. Publish a station-level experimental outlook first. Draw a continuous concentration heatmap only after spatial validation. Before assigning any health-warning class, verify the current Thai official standard, pollutant, unit and averaging window with the responsible authority. Suppress experimental alerts when data are stale, coverage is poor or validation is inadequate. No public alerting is proposed for the initial release.

## Ordered delivery plan

| Proposed dates | Lead and dependency | Observable exit criterion |
|---|---|---|
| Dec 15–20 | Person 1 and team agree on domains, units, horizons, timestamps and folder access | Person 2 reads the initial release and reproduces the October 24 example. Person 3 can label each layer. |
| Dec 21–31 | Person 1 audits clocks, raw data rights, cloud flags, missing days and station metadata | Coverage report separates available files from valid pixels. One receiver pass and one science pixel have auditable provenance. |
| Jan 1–15 | Person 1 pilots incremental collection after approval. Person 2 starts the baseline | A repeated run creates no duplicates. A deliberate offline test recovers pending files. Baseline forecast rows include issue and valid times. |
| Jan 16–31 | Persons 1 and 2 align wind, thermal frames and aerosol observations | Three documented cases include a clean comparison and a cloudy failure. The pipeline rejects inputs unavailable at issue time. |
| Feb 1–20 | Person 2 evaluates models. Person 3 drafts synchronized views | Baseline and candidate metrics use identical held-out rows. Missing overlays and forecast uncertainty are visible. |
| Feb 21–Mar 10 | All three freeze analysis, figures and caveats | Rebuild the principal figures and tables from a release ID. Independently verify units, attribution and timestamps. |
| Mar 11–24 | Person 3 coordinates supervisor review and revisions | Final draft includes interpretation, limitations, methods and a source list. Team verifies the current submission instructions. |
| Mar 25–31 | Team lead prepares the submission with a buffer | Submit through the organizer's stated channel before the March 31 deadline and retain a copy and receipt. |

## Open decisions for the team

- Confirm whether the receiving kit contributes separate logs or raw channels beyond the public KMITL archive.
- Confirm the station time convention and whether older hourly records can be obtained directly from PCD. The queried public service returned a shorter record than the satellite sources.
- Agree on a source with documented publication times for a genuinely operational forecast. In the meantime, label historical experiments as retrospective.
- Decide whether the Bangkok evidence is strong enough to add a second region. A separate northern Thailand grid needs new station coverage, source tiles and validation.
