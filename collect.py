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
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

DATA = Path(__file__).parent / "data"
MODELS = ["ecmwf_ifs025", "gfs_seamless", "icon_seamless", "jma_seamless", "gem_seamless",
          "meteofrance_seamless", "ukmo_seamless", "cma_grapes_global"]
STATIONS = json.loads((DATA / "stations.json").read_text())  # id -> name, lat, lon
IST = timedelta(hours=5, minutes=30)
# Small airports close at night. A day's high counts if the airport reported in at least 6 of the 8 hours from
# 10:00 to 17:59, and its low if it reported in at least 4 of the 6 hours from 03:00 to 08:59.
JUMP = 6  # degrees
ENOUGH = {"tmax": (range(10, 18), 6), "tmin": (range(3, 9), 4)}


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


def without_typos(reports: list[tuple[datetime, float]]) -> list[tuple[datetime, float]]:
    """Drop a reading that jumps away from both its neighbours and comes straight back, like 26, 2, 26.
    A storm can cool the air this fast, but it doesn't warm up again by the next report."""
    kept = []
    for i, (when, t) in enumerate(reports):
        near = [u for w, u in reports[max(i - 1, 0):i] + reports[i + 1:i + 2] if abs(w - when) <= timedelta(hours=3)]
        if len(near) == 2 and (min(near) - t > JUMP or t - max(near) > JUMP):
            continue
        kept.append((when, t))
    return kept


def observed(station: str, start: date, end: date) -> list[dict]:
    """Highest and lowest temperature the airport reported on each day."""
    first, last = start - timedelta(days=1), end + timedelta(days=1)
    text = get("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py", {
        "station": station, "data": "tmpc", "tz": "Etc/UTC", "format": "onlycomma", "missing": "M",
        "report_type": [3, 4], "year1": first.year, "month1": first.month, "day1": first.day,
        "year2": last.year, "month2": last.month, "day2": last.day})
    reports = sorted((datetime.fromisoformat(row["valid"]) + IST, float(row["tmpc"]))
                     for row in csv.DictReader(io.StringIO(text)) if row["tmpc"] != "M")
    days = defaultdict(list)
    for local, temperature in without_typos(reports):
        days[local.date()].append((local.hour, temperature))
    rows = []
    for day, reports in sorted(days.items()):
        hours, temperatures = {h for h, _ in reports}, [t for _, t in reports]
        ok = {k: len(hours & set(window)) >= need for k, (window, need) in ENOUGH.items()}
        if start <= day <= end and any(ok.values()):
            rows.append({"station": station, "date": day.isoformat(), "tmax": max(temperatures) if ok["tmax"] else "",
                         "tmin": min(temperatures) if ok["tmin"] else ""})
    return rows


def save(name: str, rows: list[dict], key: tuple[str, ...]) -> None:
    """Add rows to a CSV file. A row with the same key replaces the old one."""
    path = DATA / name
    old = list(csv.DictReader(path.open())) if path.exists() else []
    merged = {tuple(str(r[k]) for k in key): r for r in old + rows}
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(merged[k] for k in sorted(merged))


def collect(fetch, name: str, key: tuple[str, ...], stations: list[str], start: date, end: date, pause: float) -> None:
    for station in stations:
        rows = fetch(station, start, end)
        if rows:
            save(name, rows, key)
        print(name, station, STATIONS[station]["name"], len(rows), flush=True)
        time.sleep(pause)


def collect_all(start: date, last_forecast: date, last_measured: date, stations=None, pause: float = 1) -> None:
    """One request at a time to each of the two free services."""
    stations = list(stations or STATIONS)
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(collect, forecasts, "forecasts.csv", ("station", "date", "model"), stations, start, last_forecast, pause),
                pool.submit(collect, observed, "observed.csv", ("station", "date"), stations, start, last_measured, pause)]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    first, last = map(date.fromisoformat, sys.argv[1:3])
    collect_all(first, last, last, sys.argv[3:], pause=6)
