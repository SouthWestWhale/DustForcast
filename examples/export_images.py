"""Render the 35 station-matched Bangkok overpasses beside the original release."""

import csv
from zipfile import ZipFile

from compare_scenes import (
    INK, MUTED, RELEASE, ROOT, SITES, load, local, mpl, np, outlines, plot_map, plt, rows,
)
from matplotlib.backends.backend_pdf import PdfPages


BASE = ROOT / "releases" / (RELEASE + "-images")
TEAL = "#00655f"
AOD = mpl.colors.LinearSegmentedColormap.from_list(
    "aod", ["#fff9dd", "#ffcb64", "#f48138", "#b82942", "#681636"]
)
IR = mpl.colors.LinearSegmentedColormap.from_list(
    "bt", ["#23275e", "#225ea8", "#13999d", "#78ceac", "#f6e68f"]
)


def scene(window, scan, stations, borders):
    orbit, x, y, aod, bt, _, _, pairs = load(window["orbit_utc"], window["platform"])
    assert orbit["thermal_index"] == scan["thermal_index"]
    assert len(pairs) == int(window["paired_sites"])
    label = local(orbit["orbit_utc"])
    hour = local(window["station_hour_utc"])
    sat = {"T": "Terra", "A": "Aqua"}[orbit["platform"]]
    start, end = (local(scan[f"band13_{part}_utc"]) for part in ("start", "end"))
    fig = plt.figure(figsize=(14, 7.8))
    fig.text(.035, .92, f"Bangkok     /     {label:%d %B %Y}", size=24, weight="bold")
    fig.text(.965, .92, f"Orbit {orbit['orbit_index']}     •     {sat}     •     {label:%H:%M} ICT",
             size=16, color=TEAL, ha="right", weight="bold")
    fig.text(.035, .864, "Bangkok time (UTC+7)     /     160 × 160 km     /     North up     /     "
             "Numbers link the maps to the stations. Two stations share marker 5.", size=12, color=MUTED)

    positions = {key: (int(stations[key]["row"]), int(stations[key]["column"])) for key in SITES}
    cells = {cell: i for i, cell in enumerate(dict.fromkeys(positions.values()), start=1)}
    assert len(cells) == 5
    for left, title, time, data, colors, low, high in (
        (.035, "Aerosol optical depth", f"{sat}   •   {label:%H:%M}   •   550 nm", aod, AOD, 0, .5),
        (.36, "Infrared brightness temperature", f"Himawari-9   •   {start:%H:%M:%S}–{end:%H:%M:%S}", bt, IR, 284, 302),
    ):
        fig.text(left, .782, title, size=13.5, weight="bold")
        fig.text(left, .746, time, size=11, color=MUTED)
        ax = fig.add_axes([left, .193, .296, .532])
        im = plot_map(ax, data, colors, low, high, borders)
        for (r, c), number in cells.items():
            ax.text(x[c]/1000, y[r]/1000, str(number), fontsize=7, weight="bold", color="white",
                    ha="center", va="center", bbox=dict(boxstyle="circle,pad=.19", fc=INK, ec="white", lw=.9))
        bar = fig.colorbar(im, cax=fig.add_axes([left, .16, .296, .012]), orientation="horizontal",
                           extend="max" if data is aod else "neither", ticks=np.linspace(low, high, 6 if data is aod else 7))
        bar.outline.set_visible(False)
        bar.ax.tick_params(labelsize=9, length=2, colors=MUTED)
        unit = "Unitless" if data is aod else "Kelvin"
        fig.text(left, .085, f"{unit}    /    {np.isfinite(data).mean():.1%} of grid usable", size=11, color=MUTED)

    fig.text(.684, .782, "Ground stations", size=13.5, weight="bold")
    fig.text(.684, .746, f"Air4Thai   •   {hour:%H:%M}   •   PM2.5 in µg/m³", size=11, color=MUTED)
    for x0, text, align in ((.684,"Station","left"), (.899,"AOD","right"), (.965,"PM2.5","right")):
        fig.text(x0, .686, text, ha=align, weight="bold", size=11, color=TEAL)
    for i, (key, name) in enumerate(SITES.items()):
        s = stations[key]
        h = .622 - .082*i
        assert not s["pm25"] or local(s["station_utc"]) == hour
        fig.text(.684, h, str(cells[positions[key]]), size=10, color=TEAL, weight="bold")
        fig.text(.701, h, name, size=11, weight="bold")
        fig.text(.701, h-.027, key, size=9, color=MUTED)
        for x0, value, precision in ((.899, s["aod550"], 3), (.965, s["pm25"], 1)):
            display = f"{float(value):.{precision}f}" if value else "—"
            fig.text(x0, h-.009, display, size=12, ha="right")
    fig.text(.684, .125, f"{len(pairs)} of 6 stations matched", size=12, color=TEAL, weight="bold")
    fig.text(.684, .085, "Station AOD uses a 3 × 3 neighborhood.", size=10, color=MUTED)
    fig.text(.035, .026, "Gray or — = unavailable or screened     •     NASA MAIAC     /     "
             "JMA Himawari-9 Band 13 (2 km at nadir)     /     NOAA cloud mask     /     "
             "PCD Air4Thai     /     Natural Earth     •     Private research", size=9, color=MUTED)
    return fig, f"{orbit['orbit_index']}_{label:%Y-%m-%d_%H%M}_ICT_{sat}.png"


def main():
    mpl.rcParams.update({"font.family": ["Segoe UI", "DejaVu Sans"], "text.color": INK, "pdf.fonttype": 42})
    windows = list(rows("windows.csv"))
    scans = {r["thermal_index"]: r for r in rows("thermal_scans.csv")}
    sites = {}
    for s in rows("station_orbits.csv"):
        sites.setdefault(s["orbit_index"], {})[s["station_id"]] = s
    assert len(windows) == 35 and sum(int(w["paired_sites"]) for w in windows) == 132
    borders = list(outlines())
    BASE.mkdir(exist_ok=True)
    pages = []
    with PdfPages(BASE.with_suffix(".pdf"), metadata={"Title": "Bangkok satellite and station observations"}) as pdf:
        for page, w in enumerate(windows, 1):
            fig, filename = scene(w, scans[w["thermal_index"]], sites[w["orbit_index"]], borders)
            fig.savefig(BASE / filename, dpi=135)
            pdf.savefig(fig, dpi=135)
            plt.close(fig)
            pages.append(dict(page=page, image=filename, orbit_index=w["orbit_index"],
                              orbit_utc=w["orbit_utc"], platform=w["platform"],
                              thermal_index=w["thermal_index"], wind_index=w["wind_index"],
                              station_hour_utc=w["station_hour_utc"], paired_sites=w["paired_sites"]))
    with (BASE / "index.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=pages[0].keys())
        writer.writeheader()
        writer.writerows(pages)
    with ZipFile(BASE.with_suffix(".zip"), "w") as archive:
        for filename in ["index.csv", *(p["image"] for p in pages)]:
            archive.write(BASE / filename, filename)
    print(f"Wrote {len(pages)} scenes to {BASE}, PDF and ZIP")


if __name__ == "__main__":
    main()
