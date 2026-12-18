import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import monitor


class MonitorDateTest(unittest.TestCase):
    def test_hourly_display_links_roll_over_at_seven_ict(self):
        # Both the first and last hours here fall outside the single saved UTC day.
        days = [{"date": "2026-10-24", "assets": {"png": "a.png"}, "drawn": 0.5}]
        data = {
            "aod": days,
            "color": [],
            "stations": [],
            "pm": [],
            "reanalysis": [],
            "wind": [],
            "meteor": [],
            "b13": [],
        }
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "weather.csv"
            hours = ["2026-10-24T06:00", "2026-10-24T07:00", "2026-10-25T06:00", "2026-10-25T07:00"]
            path.write_text("time\n" + "".join(t + ",1,90,50,0,400\n" for t in hours))
            data["reanalysis"].append({"assets": {"csv": path.name}})
            with (
                patch.object(monitor, "ROOT", root),
                patch.object(monitor, "records", return_value=data),
                patch.object(monitor.backup, "inventory", return_value={}),
                patch.object(monitor.backup, "receipt", return_value={"verified": {}}),
            ):
                monitor.build({}, None)
            with (root / "hourly.csv").open(newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r["daily_aod_display"] for r in rows], ["", "a.png", "a.png", ""])
            self.assertEqual([r["time_ICT"] for r in rows], [h + "+07:00" for h in hours])
