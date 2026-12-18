"""Plot the reference cases, a same-day comparison and the matched station table."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "2026-12-18-bangkok-v1"
sys.path[:0] = [str(ROOT / ".packages"), str(ROOT / "releases" / RELEASE)]
from load_scene import load, rows
from pyproj import Proj

ICT = timezone(timedelta(hours=7))
GRID = Proj("EPSG:32647")
INK = "#142f3f"
MUTED = "#456172"
MISSING = "#e1e7ea"
SITES = {
    "61t": "Bodindecha School",
    "bkp117t": "Suan Luang Rama IX",
    "bkp118t": "Queen Sirikit Park",
    "bkp129t": "Nong Chok Park",
    "bkp128t": "Phra Nakhon Park",
    "bkp78t": "Lat Krabang Hospital",
}


def local(stamp):
    return datetime.fromisoformat(stamp).astimezone(ICT)


def outlines():
    # Reuse the monitor's Natural Earth coordinates without running JavaScript.
    text = (ROOT / "web/borders.js").read_text(encoding="utf-8")
    for line in json.loads(text.strip().removeprefix("const borders=").removesuffix(";")):
        east, north = GRID(*np.asarray(line).T)
        if east.min() <= 771000 and east.max() >= 611000 and north.min() <= 1599000 and north.max() >= 1439000:
            yield east / 1000, north / 1000


def plot_map(ax, field, palette, low, high, borders):
    image = ax.imshow(field, cmap=palette.with_extremes(bad=MISSING), vmin=low, vmax=high,
                      extent=(611, 771, 1439, 1599), origin="upper", interpolation="nearest")
    for east, north in borders:
        ax.plot(east, north, color=INK, linewidth=.55, alpha=.65)
    ax.set(xlim=(611, 771), ylim=(1439, 1599))
    ax.set_axis_off()
    return image


def draw_row(fig, top, stamp, platform, borders, scans):
    orbit, x, y, aod, bt, status, wind, paired = load(stamp, platform)
    stations = {s["station_id"]: s for s in rows("station_orbits.csv")
                if s["orbit_index"] == orbit["orbit_index"] and s["pm25"] != ""}
    assert set(stations) == set(SITES)
    hour = local(orbit["wind_valid_utc"])
    assert all(local(s["station_utc"]) == hour for s in stations.values())
    scan = scans[orbit["thermal_index"]]
    start, end = (local(scan[f"band13_{part}_utc"]) for part in ("start", "end"))
    fig.text(.044, top, local(stamp).strftime("%d %B %Y"), size=17, weight="bold")
    satellite = {"T": "Terra", "A": "Aqua"}[platform]
    fig.text(.269, top, f"{satellite}  {local(stamp):%H:%M}     /     Himawari  {start:%H:%M:%S}–{end:%H:%M:%S}"
             f"     /     Wind and stations  {hour:%H:%M} ICT", size=12, color=MUTED)
    left, middle = [fig.add_axes([pos, top-.307, .232, .286]) for pos in (.041, .308)]
    aerosol = mpl.colors.LinearSegmentedColormap.from_list("aod", ["#fff9dd","#ffcb64","#f48138","#b82942","#681636"])
    thermal = mpl.colors.LinearSegmentedColormap.from_list("bt", ["#23275e","#225ea8","#13999d","#78ceac","#f6e68f"])
    images = [plot_map(left, aod, aerosol, 0, .5, borders), plot_map(middle, bt, thermal, 288, 302, borders)]

    # Rotate east/north winds to grid axes at each arrow location.
    sl = np.s_[8::16, 8::16]
    xx, yy = np.meshgrid(x[8::16], y[8::16])
    lon, lat = GRID(xx, yy, inverse=True)
    angle = np.radians(GRID.get_factors(lon, lat).meridian_convergence)
    u, v = wind["u10"][sl], wind["v10"][sl]
    arrows = left.quiver(xx/1000, yy/1000, u*np.cos(angle)-v*np.sin(angle), v*np.cos(angle)+u*np.sin(angle),
                         scale=56, width=.0046, color=INK, angles="xy", pivot="middle")
    left.quiverkey(arrows, .79, .055, 3, "3 m/s", labelpos="E", labelsep=.06, fontproperties={"size":9})
    left.add_patch(mpl.patches.Rectangle((.72, .009), .27, .095, transform=left.transAxes, facecolor="white", alpha=.94))
    for ax in (left, middle):
        ax.scatter([692.5], [1517.5], s=84, facecolors="none", edgecolors="white", linewidths=3)
        ax.scatter([692.5], [1517.5], s=84, facecolors="none", edgecolors=INK, linewidths=1.4)
    labels = [f"AOD available on {np.isfinite(aod).mean():.1%} of grid", f"Clear on {(status == 4).mean():.1%} of grid"]
    for ax, image, desc in zip((left, middle), images, labels):
        bounds = ax.get_position()
        fig.text(bounds.x0, top-.329, desc, size=10.5, color=MUTED)
        bar = fig.colorbar(image, cax=fig.add_axes([bounds.x0, top-.35, bounds.width, .009]),
                           orientation="horizontal", extend="max" if ax is left else "neither")
        bar.ax.tick_params(labelsize=9, length=2, colors=MUTED)
        bar.outline.set_visible(False)

    # Plot actual station observations separately, including both in cell [81, 81].
    for i, (key, label) in enumerate(SITES.items()):
        item = stations[key]
        value = float(item["pm25"])
        center = top - .054 - .052*i
        color = "#00655f" if item["row"] == item["column"] == "81" else "#476b89"
        fig.text(.584, center, label, fontsize=11.5, va="center", color=color, weight="bold")
        label_id = key if item["paired"] == "1" else f"{key}   •   No AOD match"
        fig.text(.584, center-.018, label_id, fontsize=9, va="center", color=MUTED)
        for amount, fill in [(45, "#e9eef0"), (value, color)]:
            fig.add_artist(mpl.patches.Rectangle((.755, center-.012), .151*amount/45, .015,
                           transform=fig.transFigure, facecolor=fill))
        fig.text(.953, center-.005, f"{value:.1f}", ha="right", va="center", size=12, weight="bold")
    median = float(stations["bkp128t"]["aod550"])
    assert np.isclose(median, np.nanmedian(aod[80:83,80:83]))
    fig.text(.584, top-.361, f"Ring marks the two green sites    •    3 × 3 median AOD {median:.3f}", size=10.4, color="#00655f")
    print(stamp, "AOD cells", np.isfinite(aod).sum(), "clear Band 13", (status == 4).sum(), "paired", len(paired))
    return aod, np.array([float(stations[k]["pm25"]) for k in SITES])


def paired_table():
    """Keep the observation times and the station labels visible for every match."""
    records = {(row["orbit_index"], row["station_id"]): row
               for row in rows("station_orbits.csv") if row["paired"] == "1"}
    windows = list(rows("windows.csv"))
    assert len(records) == 132 and len(windows) == 35
    fig = plt.figure(figsize=(14, 13.6))
    fig.text(.033, .957, "Bangkok   /   35 satellite passes with station matches", size=22, weight="bold")
    fig.text(.033, .926, "132 matched readings in 2026   •   All times in Bangkok   •   Gray means no pair   •   * Thermal check failed or unavailable", size=12, color=MUTED)
    for left, title in ((.034,"Orbit"), (.093,"Satellite time"), (.237,"PM hour")):
        fig.text(left, .86, title, size=11, color=INK, weight="bold")
    axes = [fig.add_axes([left, .089, .318, .755]) for left in (.313, .65)]
    fields = [("aod550", "Median AOD at 550 nm", ".3f", .45, "YlOrRd"),
              ("pm25", "Station PM2.5 (µg/m³)", ".1f", 55, "BuGn")]
    for ax, (field, title, fmt, limit, cmap) in zip(axes, fields):
        fig.text(ax.get_position().x0, .888, title, size=13, weight="bold")
        data = np.full((len(windows), len(SITES)), np.nan)
        for i, row in enumerate(windows):
            index = row["orbit_index"]
            if ax is axes[0]:
                y = .844 - (i+.5)*.755/len(windows)
                stamp = local(row["orbit_utc"])
                hour = local(row["station_hour_utc"])
                for x, s in ((.034, index), (.093, f"{stamp:%d %b  %H:%M}  {row['platform']}"), (.237, f"{hour:%H:%M}")):
                    fig.text(x, y, s, size=10.4, va="center", weight="bold" if index in ("418","507","520","521") else "normal")
            for j, key in enumerate(SITES):
                item = records.get((index, key))
                if item:
                    assert item["station_utc"] == row["station_hour_utc"]
                    data[i, j] = v = float(item[field])
                    flag = "" if item["thermal_clear"] == "1" else "*"
                    ax.text(j, i, f"{v:{fmt}}{flag}", ha="center", va="center", size=9.6,
                            color="white" if v/limit > .585 else INK)
        assert np.isfinite(data).sum() == len(records)
        ax.imshow(data, aspect="auto", interpolation="nearest", vmin=0, vmax=limit,
                  cmap=mpl.colormaps[cmap].with_extremes(bad="#edf1f3"))
        ax.set_xticks(range(len(SITES)), SITES, fontsize=9.5)
        ax.xaxis.tick_top()
        ax.set_yticks([])
        ax.set_xticks(np.arange(.5, len(SITES)), minor=True)
        ax.set_yticks(np.arange(.5, len(windows)), minor=True)
        ax.grid(which="minor", color="white", lw=1.3)
        ax.tick_params(which="both", length=0, pad=6, colors=MUTED)
        ax.spines[:].set_visible(False)
    fig.text(.033, .055, "T = Terra    /    A = Aqua     •     Bold dates appear in the maps. The two rightmost sites share one satellite cell.", size=11)
    fig.text(.033, .028, "Private research   •   NASA LP DAAC MCD19A2.061   /   PCD Air4Thai   /   JMA Himawari-9 and NOAA cloud mask   •   " + RELEASE, size=10, color=MUTED)
    fig.savefig(ROOT / "examples" / "bangkok-matches.png", dpi=135)
    plt.close(fig)


def comparison(filename, passes, title):
    fig = plt.figure(figsize=(14, 10.7))
    fig.text(.044, .95, title, size=24, weight="bold")
    fig.text(.044, .921, "160 km × 160 km   /   North up   /   Gray cells have missing or screened data   /   All times in Bangkok", size=11, color=MUTED)
    for x, title in zip((.047,.314,.584), ("Aerosol optical depth + wind", "Band 13 brightness temp. (K)", "Measured PM2.5 (µg/m³)")):
        fig.text(x, .855, title, size=13, weight="bold", color="#00655f")
    borders = list(outlines())
    scans = {s["thermal_index"]: s for s in rows("thermal_scans.csv")}
    data = [draw_row(fig, top, stamp, platform, borders, scans)
            for top, (stamp, platform) in zip((.824, .412), passes, strict=True)]
    # Restrict the two AOD medians to the exact same locations. PM uses all six sites.
    common = np.isfinite(data[0][0]) & np.isfinite(data[1][0])
    first, second = [np.median(aod[common]) for aod, pm in data]
    before, after = [np.median(pm) for aod, pm in data]
    fig.text(.044, .891, f"Median AOD across {common.sum():,} cells observed twice    {first:.3f} → {second:.3f}"
             f"       /       Median PM2.5 at six stations    {before:.2f} → {after:.2f} µg/m³", size=12, weight="bold")
    fig.text(.044, .012, "Private research   •   NASA MAIAC 550 nm   /   JMA Himawari-9 (2 km at nadir)   /   NOAA cloud mask   /   Modified C3S ERA5 10 m wind via Open-Meteo   /   PCD Air4Thai   /   Natural Earth", size=9, color=MUTED)
    fig.savefig(ROOT / "examples" / filename, dpi=150)
    plt.close(fig)


def main():
    mpl.rcParams.update({"text.color": INK, "font.family": ["Segoe UI", "DejaVu Sans"]})
    comparison("bangkok-scenes.png", [("2026-10-24T01:20:00Z", "T"), ("2026-11-20T02:30:00Z", "T")],
               "Bangkok air quality from space and the ground")
    comparison("bangkok-nov24.png", [("2026-11-24T01:45:00Z", "T"), ("2026-11-24T09:05:00Z", "A")],
               "Bangkok   /   Morning and afternoon observations")
    paired_table()


if __name__ == "__main__":
    main()
