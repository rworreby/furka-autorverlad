#!/Users/worreby/furka-autorverlad/.venv/bin/python3
"""
Furka Autoverlad — Status Dashboard

Renders a timeline of all recorded status changes per station.

Usage:
    python dashboard.py

Dependencies:
    pip install matplotlib
"""

import csv
import re
import matplotlib.dates as mdates
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("Europe/Zurich")
CSV_FILE = Path(__file__).parent / "wartezeiten.csv"

COLORS = {
    "Keine Wartezeit": "#27ae60",
    "Wartezeit":       "#e74c3c",
    "Info":            "#f39c12",
    "Stündlich":       "#e67e22",  # orange — reduced service (hourly only)
    "30 min":          "#2ecc71",  # green  — normal schedule
}
# Rendered bottom → top; "General" is mapped to the "Takt" row
ALL_ROWS    = ["Realp", "Oberwald", "General"]
ROW_LABELS  = ["Realp", "Oberwald", "Takt"]

# Regular timetable: (days_label, weekday_indices, oberwald_range, realp_range, interval_min)
# weekday_indices: 0=Mon … 6=Sun
SCHEDULE = [
    ("Di – Do", [1, 2, 3], "05:35 – 20:35", "06:05 – 21:05", 60),
    ("Mo",      [0],       "05:35 – 20:35", "06:05 – 21:05", 30),
    ("Fr – So", [4, 5, 6], "05:35 – 21:35", "06:05 – 22:05", 30),
]


def extract_wait_label(status: str, description: str) -> str:
    """Return a concise label for a wait-time bar (e.g. '~1h', 'Keine')."""
    if status == "Keine Wartezeit":
        return "Keine"
    m = re.search(r'zirka\s+(\d+)\s*(Stunde[n]?|Minute[n]?)', description, re.I)
    if m:
        n, unit = m.group(1), m.group(2).lower()
        return f"~{n}h" if "stunde" in unit else f"~{n} min"
    return "Wartezeit"


def classify_general(description: str) -> str:
    """Map a General Info description to its service-frequency key."""
    desc = description.lower()
    if "stündlich" in desc:
        return "Stündlich"
    if "fahrplan" in desc or "wieder" in desc:
        return "30 min"
    return "Info"


def load_events() -> dict:
    events = defaultdict(list)
    with CSV_FILE.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            dt = datetime.fromisoformat(row["updated_at"]).astimezone(LOCAL_TZ)
            events[row["station"]].append({
                "time": dt,
                "status": row["status"],
                "description": row["description"],
            })
    for station in events:
        events[station].sort(key=lambda e: e["time"])
    return events


def build_segments(events: dict, station: str) -> list:
    """Return [(start, end, status, description), ...] for a station."""
    evs = events.get(station, [])
    now = datetime.now(LOCAL_TZ)
    return [
        (
            ev["time"],
            evs[i + 1]["time"] if i + 1 < len(evs) else now,
            ev["status"],
            ev["description"],
        )
        for i, ev in enumerate(evs)
    ]


def main() -> None:
    events = load_events()
    now = datetime.now(LOCAL_TZ)

    fig, (ax, ax_sched) = plt.subplots(
        2, 1,
        figsize=(14, len(ALL_ROWS) * 1.4 + 4.5),
        gridspec_kw={"height_ratios": [len(ALL_ROWS) * 1.4 + 1.5, 2.5]},
    )
    fig.patch.set_facecolor("#1a1a2e")
    ax.set_facecolor("#16213e")

    # --- All rows (station wait-times + General/Takt) ---
    for i, station in enumerate(ALL_ROWS):
        for start, end, status, desc in build_segments(events, station):
            s = mdates.date2num(start)
            e = mdates.date2num(end)

            if station == "General":
                key   = classify_general(desc)
                color = COLORS.get(key, COLORS["Info"])
                label = key
            else:
                color = COLORS.get(status, "#7f8c8d")
                label = extract_wait_label(status, desc)

            ax.broken_barh([(s, e - s)], (i - 0.35, 0.7),
                           facecolors=color, edgecolors="#1a1a2e", linewidth=1)

            # Label if the bar is wide enough (> 20 min)
            if (e - s) * 24 * 60 > 20:
                ax.text((s + e) / 2, i, label,
                        ha="center", va="center",
                        fontsize=8, color="white", fontweight="bold", clip_on=True)

    # --- "Now" marker ---
    ax.axvline(mdates.date2num(now), color="white", linestyle=":", alpha=0.4, linewidth=1)

    # --- X axis ---
    ax.xaxis_date()
    ax.xaxis.set_major_locator(mdates.AutoDateLocator())
    ax.xaxis.set_major_formatter(
        mdates.ConciseDateFormatter(mdates.AutoDateLocator(), tz=LOCAL_TZ)
    )
    ax.tick_params(axis="x", colors="#aaa", labelsize=8)

    # --- Y axis ---
    ax.set_yticks(range(len(ALL_ROWS)))
    ax.set_yticklabels(ROW_LABELS, color="white", fontsize=11, fontweight="bold")
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(-0.6, len(ALL_ROWS) - 0.4)

    # --- Grid & spines ---
    ax.xaxis.grid(True, color="#ffffff18", linewidth=0.5)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_edgecolor("#333")

    # --- Title & labels ---
    ax.set_title("Autoverlad Furka — Wartezeiten", color="white",
                 fontsize=14, fontweight="bold", pad=14)
    ax.set_xlabel(f"Stand: {now.strftime('%d.%m.%Y %H:%M')}",
                  color="#888", fontsize=9)

    # --- Legend ---
    legend_handles = [
        mpatches.Patch(color=COLORS["Keine Wartezeit"], label="Keine Wartezeit"),
        mpatches.Patch(color=COLORS["Wartezeit"],       label="Wartezeit"),
        mpatches.Patch(color=COLORS["Stündlich"],       label="Stündlicher Takt (reduziert)"),
        mpatches.Patch(color=COLORS["30 min"],          label="30-min-Takt (normal)"),
    ]
    ax.legend(handles=legend_handles, loc="upper left",
              facecolor="#0f3460", edgecolor="#444",
              labelcolor="white", fontsize=9, framealpha=0.8)

    # --- Schedule table ---
    ax_sched.set_facecolor("#16213e")
    ax_sched.axis("off")
    ax_sched.set_title("Regulärer Fahrplan", color="#aaa", fontsize=9,
                        loc="left", pad=6)

    today_wd = now.weekday()
    table_data = []
    for days, _, ob, re, iv in SCHEDULE:
        table_data.append([days, f"{ob}   ·   alle {iv} min", f"{re}   ·   alle {iv} min"])

    tbl = ax_sched.table(
        cellText=table_data,
        colLabels=["", "Oberwald (VS)", "Realp (UR)"],
        cellLoc="center",
        loc="center",
    )
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(9)
    tbl.scale(1, 1.6)

    for (row, col), cell in tbl.get_celld().items():
        cell.set_edgecolor("#333")
        if row == 0:
            cell.set_facecolor("#0f3460")
            cell.set_text_props(color="white", fontweight="bold")
        else:
            _, weekdays, _, _, iv = SCHEDULE[row - 1]
            is_today = today_wd in weekdays
            base_bg = "#1e3a5f" if iv == 30 else "#3d2b0e"
            hi_bg   = "#2563a8" if iv == 30 else "#b45309"
            cell.set_facecolor(hi_bg if is_today else base_bg)
            cell.set_text_props(color="white",
                                fontweight="bold" if is_today else "normal")

    plt.tight_layout()

    out = Path(__file__).parent / "dashboard.png"
    plt.savefig(out, dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
    print(f"Saved → {out}")
    plt.show()


if __name__ == "__main__":
    main()
