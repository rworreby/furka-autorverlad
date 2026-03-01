#!/usr/bin/env python3
"""
Furka Autoverlad wait time scraper.

Fetches the official RSS feed from Matterhorn Gotthard Bahn and reports
the current waiting situation at the Oberwald and Realp loading stations.

Usage:
    python scraper.py

Dependencies:
    pip install requests
"""

import csv
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests

RSS_URL = (
    "https://mgb-prod.oevfahrplan.ch/incident-manager-api"
    "/incidentmanager/rss?publicId=av_furka&lang=de"
)
HEADERS = {"User-Agent": "furka-scraper/1.0"}
DC_NS = "http://purl.org/dc/elements/1.1/"
CSV_FILE = Path(__file__).parent / "wartezeiten.csv"
CSV_COLUMNS = ["scraped_at", "station", "status", "description", "updated_at"]


@dataclass
class StationInfo:
    station: str      # "Oberwald" or "Realp"
    title: str        # RSS item title
    description: str  # RSS item description
    updated: datetime # timezone-aware UTC datetime


def fetch_rss() -> str:
    resp = requests.get(RSS_URL, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    return resp.content.decode("utf-8")


def parse_rss(xml_text: str) -> list[StationInfo]:
    root = ET.fromstring(xml_text)
    channel = root.find("channel")
    results = []

    for item in channel.findall("item"):
        title = item.findtext("title", "").strip()
        description = item.findtext("description", "").strip()

        # Prefer dc:date (ISO 8601), fall back to pubDate (RFC 2822)
        dc_date = item.findtext(f"{{{DC_NS}}}date", "").strip()
        if dc_date:
            dt = datetime.fromisoformat(dc_date.replace("Z", "+00:00"))
        else:
            pub_date = item.findtext("pubDate", "").strip()
            dt = parsedate_to_datetime(pub_date)

        has_oberwald = "Oberwald" in title
        has_realp = "Realp" in title
        if has_oberwald and has_realp:
            station = "General"
        elif has_oberwald:
            station = "Oberwald"
        elif has_realp:
            station = "Realp"
        else:
            station = "General"
        results.append(StationInfo(station=station, title=title, description=description, updated=dt))

    return results


def classify_status(station: str, title: str) -> str:
    if station == "General":
        return "Info"
    return "Keine Wartezeit" if "keine wartezeit" in title.lower() else "Wartezeit"


def load_last_updated() -> dict[str, str]:
    """Return {station: updated_at ISO string} for the most recent row per station."""
    if not CSV_FILE.exists():
        return {}
    last: dict[str, str] = {}
    with CSV_FILE.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            last[row["station"]] = row["updated_at"]
    return last


def append_to_csv(stations: list[StationInfo], scraped_at: str) -> list[str]:
    """Append rows whose updated_at is newer than what's already in the CSV.
    Returns a list of station names that were written."""
    last_updated = load_last_updated()
    new_stations = []

    write_header = not CSV_FILE.exists()
    with CSV_FILE.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        if write_header:
            writer.writeheader()
        for s in stations:
            updated_iso = s.updated.isoformat()
            if last_updated.get(s.station) == updated_iso:
                continue
            writer.writerow({
                "scraped_at": scraped_at,
                "station": s.station,
                "status": classify_status(s.station, s.title),
                "description": s.description,
                "updated_at": updated_iso,
            })
            new_stations.append(s.station)

    return new_stations


def main() -> None:
    print(f"Fetching {RSS_URL} ...")

    try:
        xml_text = fetch_rss()
    except requests.RequestException as exc:
        print(f"Fehler beim Abrufen: {exc}", file=sys.stderr)
        sys.exit(1)

    stations = parse_rss(xml_text)
    if not stations:
        print("Keine Daten gefunden.", file=sys.stderr)
        sys.exit(1)

    scraped_at = datetime.now().astimezone().isoformat(timespec="seconds")

    print()
    print("=== Autoverlad Furka — Aktuelle Wartezeiten ===")
    print(f"Abgefragt: {datetime.now().strftime('%d.%m.%Y %H:%M')}")
    print()

    for s in stations:
        status = classify_status(s.station, s.title)
        updated_local = s.updated.astimezone().strftime("%d.%m.%Y %H:%M")
        print(f"  {s.station:10s}  [{status}]")
        print(f"             {s.description}")
        print(f"             (aktualisiert: {updated_local})")
        print()

    written = append_to_csv(stations, scraped_at)
    if written:
        print(f"CSV updated: new data for {', '.join(written)}  →  {CSV_FILE}")
    else:
        print(f"CSV unchanged (no new timestamps)  →  {CSV_FILE}")


def poll(interval_seconds: int) -> None:
    print(f"Polling every {interval_seconds}s — press Ctrl+C to stop.\n")
    while True:
        main()
        print(f"Next check in {interval_seconds}s ...\n")
        time.sleep(interval_seconds)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Furka Autoverlad wait time scraper")
    parser.add_argument(
        "--interval", type=int, default=0, metavar="SECONDS",
        help="Poll continuously every N seconds (0 = run once and exit)",
    )
    args = parser.parse_args()

    if args.interval > 0:
        poll(args.interval)
    else:
        main()
