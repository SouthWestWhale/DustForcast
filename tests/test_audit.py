import json
import unittest
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import audit
from audit.grids import aerosol, nearest_hour, patch_stats, pixel_classes, unique
from audit.stations import SITES, as_utc, gaps, hourly_values


class ClockTests(unittest.TestCase):
    def test_midnight_and_hour_alignment(self):
        self.assertEqual(as_utc("2026-10-01 00:00"), datetime(2026, 9, 30, 17, tzinfo=UTC))
        for bad in ("2026-10-01 00:01", "2026-10-01 00:00:00+07:00"):
            with self.assertRaisesRegex(ValueError, "ICT hour"):
                as_utc(bad)

    def test_half_hour_tie_and_day_rollover(self):
        start = datetime(2026, 12, 31, 23, tzinfo=UTC)
        half = start + timedelta(minutes=30)
        self.assertEqual(nearest_hour(half), start)
        self.assertEqual(nearest_hour(half + timedelta(seconds=1)), datetime(2027, 1, 1, tzinfo=UTC))

    def test_missing_runs_distinguish_explicit_null_and_absent_hour(self):
        hours = [datetime(2026, 10, 1, h, tzinfo=UTC) for h in range(5)]
        pm = {(hours[i], "a"): v for i, v in enumerate([None, 0, None, 21])}
        result = gaps(hours, pm, "a")
        self.assertEqual([g["gap"] for g in result], ["leading", "internal", "trailing"])
        self.assertEqual([g["hours"] for g in result], [1, 1, 1])
        self.assertEqual([g["source_nulls"] for g in result], [1, 1, 0])

    def test_repeated_report_must_agree(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)

            def batch(n, value):
                raw, table = root / f"{n}.json", root / f"{n}.csv"
                samples = [
                    {
                        "stationID": s,
                        "params": ["PM25"],
                        "data": [{"DATETIMEDATA": "2026-10-24 08:00:00", "PM25": value}],
                    }
                    for s in SITES
                ]
                raw.write_text(json.dumps({"stations": samples}))
                timestamp = "2026-10-24T08:00+07:00"
                table.write_bytes(audit.csv_bytes([{"time_ict": timestamp, **dict.fromkeys(SITES, value)}]))
                return {
                    "files": {"json": {"path": str(raw)}, "csv": {"path": str(table)}},
                    "start": timestamp,
                    "end": timestamp,
                    "key": str(n),
                    "retrieved": f"2026-10-24T01:0{n}:00Z",
                }

            first = batch(1, 0)
            values, receipts, repeats = hourly_values({"pm": [batch(2, 0), first]})
            self.assertEqual(repeats, 6)
            self.assertEqual(set(values.values()), {0})
            self.assertEqual(set(receipts.values()), {datetime.fromisoformat(first["retrieved"])})
            with self.assertRaisesRegex(ValueError, "Conflicting PM"):
                hourly_values({"pm": [first, batch(3, 10)]})


class QualityTests(unittest.TestCase):
    def test_flag_partition_and_scaling(self):
        raw = np.array([-12, 0, 123, 100, 120, 100, 20, -28672, 6001, 100])
        flags = np.array([1, 1, 8193, 2, 3, 5, 9, 1, 1, 0])
        attr = {"valid_range": [-100, 6000], "_FillValue": -28672, "scale_factor": 0.001}
        result = aerosol(raw, flags, attr)
        np.testing.assert_allclose(result[:3], [-0.012, 0, 0.123])
        self.assertTrue(np.isnan(result[3:]).all())
        self.assertEqual(
            pixel_classes(flags, result),
            {
                "no_qa": 1,
                "cloud_or_shadow": 3,
                "nonland_remaining": 1,
                "other_rejected": 2,
                "usable_cells": 3,
            },
        )
        for bit in (5, 8):
            self.assertTrue(np.isnan(aerosol(raw, np.full(raw.shape, 1 + (1 << bit)), attr)).all())

    def test_three_cells_required_even_if_one_is_zero(self):
        grid = np.full((3, 3), np.nan)
        grid[0, :2] = [0, 0.1]
        self.assertEqual(patch_stats(grid, 1, 1), (2, None))
        grid[0, 2] = 0.8
        self.assertEqual(patch_stats(grid, 1, 1), (3, 0.1))
        with self.assertRaisesRegex(ValueError, "outside"):
            patch_stats(grid, 0, 0)

    def test_duplicate_station_orbit_keys_fail(self):
        row = {"station_id": "61t", "platform": "T", "orbit_utc": "2026-10-24T01:20:00Z"}
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            unique([row, row])


class IntegrityTests(unittest.TestCase):
    def test_same_length_corruption_and_missing_file(self):
        with TemporaryDirectory() as temp, patch.object(audit, "ROOT", Path(temp)):
            folder = Path(temp) / "observations" / "2026-10"
            folder.mkdir(parents=True)
            image = folder / "case.png"
            image.write_bytes(b"abc")
            record = folder / "case.record.json"
            record.write_text(
                json.dumps(
                    {
                        "kind": "aod",
                        "retrieved": "2026-10-24T01:20:00Z",
                        "files": {
                            "png": {
                                "path": "observations/2026-10/case.png",
                                "bytes": 3,
                                "sha256": sha256(b"abc").hexdigest(),
                            }
                        },
                    }
                )
            )
            digest = sha256(f"{record.name} {sha256(record.read_bytes()).hexdigest()}\n".encode()).hexdigest()
            with patch.object(audit, "INVENTORY", digest):
                self.assertEqual(len(audit.inventory()["aod"]), 1)
                image.write_bytes(b"def")
                with self.assertRaisesRegex(ValueError, "Damaged case.png"):
                    audit.inventory()
                image.unlink()
                with self.assertRaisesRegex(ValueError, "Missing case.png"):
                    audit.inventory()

    def test_check_mode_does_not_rewrite_outputs(self):
        with TemporaryDirectory() as temp, patch.object(audit, "REPORT", Path(temp)):
            original = Path(temp) / "summary.json"
            original.write_bytes(b"stored")
            with self.assertRaisesRegex(ValueError, "changed audit output"):
                audit.output({"summary.json": b"new"}, False)
            self.assertEqual(original.read_bytes(), b"stored")
