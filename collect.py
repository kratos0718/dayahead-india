"""Collect day-ahead forecasts and airport measurements.

    python collect.py 2024-02-01 2026-12-26      # fills data/forecasts.csv and data/observed.csv

Forecasts: Open-Meteo Previous Runs API. "previous_day1" is what a model said 24 hours before each hour, so
nothing here was known only afterwards. Measurements: airport weather reports (METAR) from the Iowa
Environmental Mesonet. Airports report whole degrees, usually every 30 minutes.
Days are Indian days (midnight to midnight, UTC+5:30).
"""

from __future__ import annotations

import csv
import io
import json
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

DATA = Path(__file__).parent / "data"
MODELS = ["ecmwf_ifs025", "gfs_seamless", "icon_seamless", "jma_seamless", "gem_seamless",
          "meteofrance_seamless", "ukmo_seamless", "cma_grapes_global"]
STATIONS = json.loads((DATA / "stations.json").read_text())  # id -> name, lat, lon
IST = timedelta(hours=5, minutes=30)
MIN_HOURS = 20  # a day counts only if the airport reported in at least this many different hours


def get(url: str, params: dict, tries: int = 5) -> str:
    url += "?" + urllib.parse.urlencode(params, doseq=True)
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=90) as response:
                return response.read().decode()
        except OSError as error:
            if attempt == tries - 1:
                raise
            print(f"  retrying: {error}", file=sys.stderr)
            time.sleep(15 * (attempt + 1))
    raise AssertionError


def forecasts(station: str, start: date, end: date) -> list[dict]:
    """Highest and lowest temperature each model predicted for each day, one day ahead."""
    s = STATIONS[station]
    hourly = json.loads(get("https://previous-runs-api.open-meteo.com/v1/forecast", {
        "latitude": s["lat"], "longitude": s["lon"], "hourly": "temperature_2m_previous_day1",
        "models": ",".join(MODELS), "start_date": start, "end_date": end, "timezone": "Asia/Kolkata"}))["hourly"]
    rows = []
    for model in MODELS:
        days = defaultdict(list)
        for t, value in zip(hourly["time"], hourly[f"temperature_2m_previous_day1_{model}"]):
            days[t[:10]].append(value)
        rows += [{"station": station, "date": day, "model": model, "tmax": max(v), "tmin": min(v)}
                 for day, v in days.items() if None not in v]
    return rows


def observed(station: str, start: date, end: date) -> list[dict]:
    """Highest and lowest temperature the airport reported on each day."""
    first, last = start - timedelta(days=1), end + timedelta(days=1)
    text = get("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py", {
        "station": station, "data": "tmpc", "tz": "Etc/UTC", "format": "onlycomma", "missing": "M",
        "report_type": [3, 4], "year1": first.year, "month1": first.month, "day1": first.day,
        "year2": last.year, "month2": last.month, "day2": last.day})
    days = defaultdict(list)
    for row in csv.DictReader(io.StringIO(text)):
        if row["tmpc"] != "M":
            local = datetime.fromisoformat(row["valid"]) + IST
            days[local.date()].append((local.hour, float(row["tmpc"])))
    return [{"station": station, "date": day.isoformat(), "tmax": max(t for _, t in v), "tmin": min(t for _, t in v),
             "hours": len({h for h, _ in v})}
            for day, v in sorted(days.items()) if start <= day <= end and len({h for h, _ in v}) >= MIN_HOURS]


def save(name: str, rows: list[dict], key: tuple[str, ...]) -> None:
    """Add rows to a CSV file. A row with the same key replaces the old one."""
    path = DATA / name
    old = list(csv.DictReader(path.open())) if path.exists() else []
    merged = {tuple(str(r[k]) for k in key): r for r in old + rows}
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(merged[k] for k in sorted(merged))


if __name__ == "__main__":
    start, end = map(date.fromisoformat, sys.argv[1:3])
    for station in sys.argv[3:] or STATIONS:
        f, o = forecasts(station, start, end), observed(station, start, end)
        if f:
            save("forecasts.csv", f, ("station", "date", "model"))
        if o:
            save("observed.csv", o, ("station", "date"))
        print(station, STATIONS[station]["name"], len(f), "forecasts,", len(o), "measured days", flush=True)
        time.sleep(8)  # both services are free, so go slowly
