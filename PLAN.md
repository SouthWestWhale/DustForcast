# Current plan for Person 1 — Data Pipeline & Satellite Specialist

**Active scope adopted 15 December 2026.** Deliver a quality-controlled dataset that places satellite aerosol and thermal observations, wind vectors and ground PM2.5 measurements on consistent coordinates and times for the Bangkok study area. Person 1 finishes with a reproducible handoff to Persons 2 and 3.

> **Warning for future sessions** — This is the only active plan. The former eight-stage team roadmap in [LATER.md](LATER.md) is inactive. Do not start deferred work unless the user explicitly requests it. A request to continue the project refers to M1–M5 below.

## Where to resume

The [aligned research release](releases/2026-12-18-bangkok-v1.zip) is ready locally. Use [the reader guide](releases/2026-12-18-bangkok-v1/README.md) for the two reference cases and [the producer commands](README.md#reproduce-the-aligned-data) for an offline check. The original December 15 release and audit remain frozen.

**Drive transfer — M5.** The owner requested a one-time private upload. At 07:03 ICT on December 18 the [owner-only release folder](local/drive-links.md) contained only the [verified checksum](releases/2026-12-18-bangkok-v1.zip.sha256). The shared rclone client reached its Google Drive API quota (HTTP 403) when finalizing the ZIP. The transfer stopped. Check for an existing ZIP before retrying with an available connection. Compare the remote size and SHA-256 with the local values in M5 below. The older monitor backup allows anyone with the link to read it as of December 18. Its permissions are unchanged. No teammate or public sharing was requested.

**Next external check — M5.** Once the owner arranges teammate access, record the machine, date, digest, reader output and whether both cases reproduced. For M1, record the team's native-resolution requirement when confirmed. Keep the output grid spacing distinct from the native thermal resolution.

| Milestone | Status on 18 December | Verified result or open item |
|---|---|---|
| M1 · Data acquisition | Coverage verified | 34 new scans. Native-resolution requirement still open |
| M2 · Data preprocessing | Verified | Original counts, temperatures, flags, cloud screening and per-scene coverage |
| M3 · Spatial alignment | Verified | Four wind components on the common grid and six stations in five cells |
| M4 · Temporal alignment | Verified for retrospective use | Signed offsets and availability flags. PM interval and receiver timing remain unconfirmed |
| M5 · Dataset delivery | Verified locally | Independent access and read on a teammate's machine pending |

The [audit](AUDIT.md) and [data contract](DATA_CONTRACT.md) describe the frozen December 15 snapshot. Each “Available” paragraph below describes that starting point. The [new schema](releases/2026-12-18-bangkok-v1/schema.json) applies to the aligned release.

## M1 — Data acquisition

**Available.** The snapshot includes 176 NASA MAIAC aerosol optical depth (AOD) files, 179 Aqua land-surface temperature files, five Himawari thermal infrared (IR) scans from October 24, regional winds and 10,258 hourly PM2.5 measurements from six stations.

- [x] Extend calibrated thermal IR coverage beyond October 24. Record product, band, native resolution, acquisition window, source ID, checksum and first successful receipt for each new input.
- [ ] Clarify whether the assignment requires native 1 km thermal measurements or a 1 km output grid. Himawari IR is nominally 2 km at nadir. Keep land-surface temperature and IR brightness temperature as separate variables.

**Verified on December 18.** The [selection](releases/2026-12-18-bangkok-v1/windows.csv) takes all 35 orbit times with at least one retrospective pair and complete wind coverage, using the [daily table](reports/2026-12-15/daily.csv) and [station gap intervals](reports/2026-12-15/station_gaps.csv). Four early windows have fewer than six reporting stations. All 34 additional scans were acquired. The other five scans are the original October 24 sequence. The [117 segment records](releases/2026-12-18-bangkok-v1/segments.csv) retain band, resolution, timing, source ID, hash, calibration and receipt evidence. The largest difference between the two calibration calculations was under 0.000016 K.

**Open decision.** As of December 18 the assignment requirement remains unconfirmed. The release uses a 1 km output grid with nominal 2 km Himawari IR. Keep the separate Aqua 1 km land-surface temperature product distinct. If native 1 km brightness temperature is required, select a qualifying sensor and issue a new release.

## M2 — Data preprocessing

**Available.** The audit verified AOD scaling and quality flags, thermal calibration, the station values and missing intervals.

- [x] Apply a documented cloud-screening method to the thermal scenes. Preserve original quality flags and temperatures for inspection.
- [x] Distinguish missing source data, clouds, invalid retrievals and usable values for each product. Keep unknown cloud status explicit. Preserve genuine zero readings.

**Verified.** All 39 scans have contemporaneous NOAA cloud masks. The [screening rules and sample pixels](alignment/README.md#screening-and-traceable-samples) explain the five status codes. The [scan counts](releases/2026-12-18-bangkok-v1/thermal_scans.csv) total 671,882 usable cell-times across all three bands. The pipeline also retains 4,093 accepted AOD zeros and the October 14 zero at station bkp129t.

## M3 — Spatial alignment

**Available.** The satellite layers use a 160 × 160 grid with 1 km cells in WGS 84 / UTM zone 47N (EPSG:32647). The [station inventory](reports/2026-12-15/station_coverage.csv) places six sites in five cells. The original regional wind grid has 5 × 5 points.

- [x] Interpolate the eastward and northward wind components separately at each height onto the satellite grid. Retain the original grid, units, level, source spacing and method. Preserve missing hours.
- [x] Check cell centers, north-to-south row order, bounds, units and mask alignment against the [grid convention](DATA_CONTRACT.md#shared-spatial-convention). Keep each PM2.5 reading attached to its station ID and cell. Leave unobserved locations unmeasured.

**Verified.** Bilinear interpolation used the 0.5° sample grid independently for eastward and northward components at 10 m and 100 m. An independent calculation over the full grid agreed within 0.00000048 m/s. A known 2 m/s wind from the east, calm conditions and a gradient passed the [regression tests](tests/test_alignment.py). The [wind index](releases/2026-12-18-bangkok-v1/wind_hours.csv) retains 4,272 complete hours and 120 gaps. All six original IDs remain in five cells.

## M4 — Temporal alignment

**Available.** The [132 retrospective pairs](reports/2026-12-15/pairs.csv) include signed station offsets. The [receiver audit](reports/2026-12-15/receiver.csv) identifies a clock conflict on December 15.

- [x] Align AOD, thermal scans, wind and PM2.5 in UTC. Preserve original labels and distinguish observation time, model issue and valid times, production, publication and local receipt where known. Record signed offsets and data age relative to the selected reference time.
- [x] Document matching windows for thermal and wind data. For the existing retrospective station join, keep the nearest hour within 30 minutes and break ties toward the earlier hour.
- [x] Check the Air4Thai hourly averaging convention and receiver timing against independent records. Exclude unresolved receiver passes from quantitative joins. Leave unknown availability explicit.

**Verified for retrospective use.** The [UTC matching rules](alignment/README.md#selection-and-clocks) accept Band 13 segment midpoints within five minutes of an orbit and hourly wind and PM labels within 30 minutes. Of 556 orbit rows, 517 have no thermal match and two have no wind match. The [station table](releases/2026-12-18-bangkok-v1/station_orbits.csv) reproduces all 132 pairs, including 34 later PM labels. Of these 132 pairs, 124 have a clear thermal pixel at the station center. All archived AOD files exceeded the proposed six-hour age limit at production. A faster source is a conditional follow-up only if live forecasting enters scope.

**Clock limitations.** The [PM comparison](releases/2026-12-18-bangkok-v1/pm_clock_check.csv) supports including the current label in the rolling 24-hour display. The hourly averaging interval remains unconfirmed. The [receiver check](releases/2026-12-18-bangkok-v1/receiver_clocks.csv) found a KMITL archive UTC label and orbital evidence inconsistent with the saved portal offset. All four passes remain excluded. Keep these restrictions until the operators provide authoritative timing evidence.

## M5 — Dataset delivery

**Available.** The [initial team ZIP](observations/2026-12/2026-12-15-team.zip) and [audit evidence](reports/2026-12-15/summary.json) provide the reference release. Preserve them.

- [x] Give the aligned release a new ID. Include the numerical grids, station table, source times, availability, masks, coverage, provenance, checksums and a schema with units and dimensions.
- [x] Provide a short [loading example](releases/2026-12-18-bangkok-v1/load_scene.py) and [standalone verification](releases/2026-12-18-bangkok-v1/verify.py) for both teammates.
- [ ] Confirm teammate access and repeat the checks on another machine.
- [x] Check [source-use restrictions](alignment/README.md#sources-and-use). Keep credentials and private configuration out of the release. Retain the private-use restriction pending confirmation of Air4Thai bulk reuse terms.

**Verified locally.** The 26-entry ZIP was extracted into a fresh directory and tested in an isolated Python 3.13 environment using only its reader requirements. All 25 payload hashes, numerical checks and both examples passed. At 01:20 UTC on October 24 the 3 × 3 neighborhood at [81, 81] has median AOD 0.343. At 01:00 UTC the stations report 12.1 and 25.1 µg/m³. The November 20 02:30 UTC example returns 0.026, with 10.2 and 22.0 µg/m³ at the earlier 02:00 hour.

On December 18, all 22 tests passed. A second offline build reproduced the 1,090,607,669-byte ZIP exactly. Its SHA-256 is `26a293345c6de76fe7f28a1999668b76a0df8a96f5b265aa7471b4cbbe4a9e00`. Keep the producer cache private and use [the rebuild instructions](README.md#reproduce-the-aligned-data) to repeat the comparison.

## Scope boundary

Keep the existing monitor and backup tools available. Model development and evaluation, new dashboards, recurring collection, automated uploads, public alerts, regional expansion, final report production and contest submission belong to the [inactive team roadmap](LATER.md). Completing M5 does not automatically activate that roadmap.
