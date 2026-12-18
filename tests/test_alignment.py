"""Offline regression checks for the aligned release. No live provider calls."""

import bz2
from datetime import UTC, datetime, timedelta
from hashlib import md5, sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from alignment import ORIGINAL, REFERENCE, nominal, scans, segment_key, windows
from alignment import acquire, clouds, release
from alignment.grid import CLOUD, INVALID, MISSING, UNKNOWN, USABLE, aerosol_status, surface_status, thermal_status
from alignment.timeline import THERMAL_WINDOW, nearest, timing
from alignment.verify import checksums
from alignment.wind import interpolate, weights


class SelectionTests(unittest.TestCase):
    def test_windows_and_prior_context(self):
        selected = windows()
        self.assertEqual(sum(r["selection"] == "additional" for r in selected), 34)
        self.assertEqual(sum(r["paired_sites"] for r in selected), 132)
        self.assertEqual(selected[0]["gap_sites"], "bkp118t bkp128t")
        self.assertEqual(len(scans()), 39)
        self.assertTrue(set(ORIGINAL) <= set(scans()))

    def test_ten_minute_slot_and_rollover(self):
        tie = datetime(2026, 10, 31, 23, 55, tzinfo=UTC)
        self.assertEqual(nominal(tie), tie - timedelta(minutes=5))
        self.assertEqual(nominal(tie + timedelta(microseconds=1)), datetime(2026, 11, 1, tzinfo=UTC))

    def test_segment_boundary_tie_and_later_data(self):
        before, after = REFERENCE - THERMAL_WINDOW, REFERENCE + THERMAL_WINDOW
        self.assertEqual(nearest(REFERENCE, [after, before], THERMAL_WINDOW), before)
        self.assertEqual(nearest(REFERENCE, [after], THERMAL_WINDOW), after)
        self.assertIsNone(nearest(REFERENCE, [after + timedelta(microseconds=1)], THERMAL_WINDOW))
        self.assertIsNone(nearest(REFERENCE, [], THERMAL_WINDOW))
        self.assertTrue(all(v == "" for v in timing("x", REFERENCE, None).values()))
        later = timing("x", REFERENCE, after)
        self.assertEqual((later["x_offset_s"], later["x_age_s"], later["x_later"]), (300, -300, 1))


class QualityTests(unittest.TestCase):
    def test_thermal_classes_preserve_original_counts_and_clear_temperature(self):
        counts = np.array([200, 200, 200, 200, 65534, 65535, 200, 200], dtype="u2")
        temp = np.where(counts < 65534, 290.0, np.nan)
        mask = np.array([0, 1, 2, 3, 0, 3, -128, 0])
        quality = np.array([0, 0, 0, 0, 0, 0, -128, 1])
        result = thermal_status(counts, temp, mask, quality)
        np.testing.assert_array_equal(result, [USABLE, UNKNOWN, CLOUD, CLOUD, MISSING, INVALID, UNKNOWN, UNKNOWN])
        self.assertEqual(temp[3], 290.0)
        self.assertEqual(thermal_status(counts, temp, mask, quality, operational=1)[0], INVALID)
        self.assertEqual(thermal_status(counts, temp, mask, quality, degraded=1)[0], UNKNOWN)

    def test_aerosol_zero_and_invalid_quality(self):
        qa = np.array([0, 8193, 2, 3, 5, 9, 1280, 1])
        values = np.array([np.nan, 0, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan])
        np.testing.assert_array_equal(aerosol_status(qa, values),
                                      [MISSING, USABLE, CLOUD, CLOUD, CLOUD, INVALID, UNKNOWN, INVALID])

    def test_surface_zero_qc_is_ambiguous_without_raw_count(self):
        status = surface_status(np.array([0, 0, 2, 3, 64]), np.array([0, 15000, 0, 0, 14321]), 0,
                                np.array([np.nan, 300, np.nan, np.nan, np.nan]))
        np.testing.assert_array_equal(status, [MISSING, USABLE, CLOUD, INVALID, INVALID])


class WindTests(unittest.TestCase):
    def setUp(self):
        self.axis = np.array([0.0, 1.0])
        self.y, self.x = np.array([[0.75], [0.25]]), np.array([[0.25], [0.75]])
        self.stencil = weights(self.axis, self.axis, self.y, self.x)

    def test_east_wind_and_calm(self):
        u = interpolate(np.stack((np.full((2, 2), -2), np.zeros((2, 2)))), self.stencil)
        v = interpolate(np.zeros((2, 2, 2)), self.stencil)
        np.testing.assert_allclose(np.hypot(u[0], v[0]), 2)
        np.testing.assert_allclose(np.degrees(np.arctan2(-u[0], -v[0])) % 360, 90)
        np.testing.assert_array_equal(np.hypot(u[1], v[1]), 0)

    def test_bilinear_gradient_north_first_and_missing_hour(self):
        nodes = np.array([[0, 2], [4, 9]])
        values = interpolate(np.stack((nodes, np.full_like(nodes, np.nan, dtype=float))), self.stencil)
        np.testing.assert_allclose(values[0], 2 * self.x + 4 * self.y + 3 * self.x * self.y)
        self.assertGreater(values[0, 0, 0], values[0, 1, 0])
        self.assertTrue(np.isnan(values[1]).all())

    def test_missing_neighbor_with_zero_weight_and_outside_bounds(self):
        corner = weights(self.axis, self.axis, np.array([0.0, 1.0]), np.array([0.0, 1.0]))
        nodes = np.array([[1.0, np.nan], [1.0, 2.0]])
        np.testing.assert_array_equal(interpolate(nodes, corner), [1, 2])
        self.assertTrue(np.isnan(interpolate(nodes, self.stencil)).all())
        with self.assertRaisesRegex(ValueError, "enclose"):
            weights(self.axis, self.axis, self.y, self.x + 1)


class IntegrityTests(unittest.TestCase):
    def test_hsd_filename_receipt_reuse_and_damage(self):
        name = Path(segment_key(REFERENCE, 13)).name
        payload = bytearray(282)
        payload[114:114+len(Path(name).stem)] = Path(name).stem.encode()
        raw = bz2.compress(payload)
        headers = {"ETag": md5(raw, usedforsecurity=False).hexdigest(),
                   "Last-Modified": "Sat, 24 Oct 2026 01:32:12 GMT"}
        response = raw, headers, "2026-12-17T21:54:00Z"
        with TemporaryDirectory() as tmp, patch.object(acquire, "CACHE", Path(tmp)), \
                patch.object(acquire, "get", return_value=response) as fetch:
            acquire.segment(REFERENCE, 13)
            acquire.segment(REFERENCE, 13)
            self.assertEqual(fetch.call_count, 1)
            with self.assertRaisesRegex(ValueError, "identity"):
                acquire.segment(REFERENCE, 15)
            (Path(tmp) / name).write_bytes(raw[:-1])
            with self.assertRaisesRegex(ValueError, "Changed input"):
                acquire.segment(REFERENCE, 13)

    def test_cloud_ranges_cannot_mix_versions(self):
        stream = clouds.RemoteFile("AHI-CMSK", 4, '"same"')
        stream.block_size = 2
        def download(key, limit, headers):
            return b"ab", {"ETag": '"same"', "Content-Range": "bytes 0-1/4"}, "2026-12-17T22:00:00Z"

        with patch.object(clouds, "get", side_effect=download) as read:
            self.assertEqual(stream.read(2), b"ab")
            stream.seek(1)
            self.assertEqual(stream.read(1), b"b")
            self.assertEqual(read.call_count, 1)
            with self.assertRaisesRegex(ValueError, "range mismatch"):
                stream.read(2)
        stream = clouds.RemoteFile("AHI-CMSK", 2, '"old"')
        with patch.object(clouds, "get", side_effect=download), self.assertRaisesRegex(ValueError, "range mismatch"):
            stream.read(2)

    def test_handoff_integrity_and_refuse_overwrite(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "sample").write_bytes(b"abc")
            checksum = sha256(b"abc").hexdigest()
            (d / "SHA256SUMS").write_text(checksum + "  sample\n", encoding="ascii")
            self.assertEqual(checksums(d), 1)
            (d / "sample").write_bytes(b"xyz")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                checksums(d)
            with patch.object(release, "DEST", d), self.assertRaisesRegex(ValueError, "Release ID exists"):
                release.build()
            self.assertEqual((d / "sample").read_bytes(), b"xyz")
