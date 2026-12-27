"""Collect forecasts made one, two and three days ahead, and airport measurements.

    python collect.py 2024-02-01 2026-12-26      # fills data/forecasts*.csv and data/observed.csv

Forecasts: Open-Meteo Previous Runs API. "previous_day2" is what a model said 48 hours before each hour. For the last
hours of a day, the model run used can be initialised up to six hours after the forecast is made (see the README).
Measurements: airport weather reports (METAR) from the Iowa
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
FORECASTS = {1: "forecasts.csv", 2: "forecasts_day2.csv", 3: "forecasts_day3.csv"}  # days ahead -> file
IST = timedelta(hours=5, minutes=30)
# Small airports close at night. A day's high counts if the airport reported in at least 6 of the 8 hours from
# 10:00 to 17:59, and its low if it reported in at least 4 of the 6 hours from 03:00 to 08:59.
JUMP = 6  # degrees
POSSIBLE = (-15, 55)  # °C at these airports. The archive has CMA values near -57 for two weeks in April 2024.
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


def forecasts(stations: list[str], start: date, tomorrow: date) -> dict[int, list[dict]]:
    """Highest and lowest temperature each model predicted for each day, by how many days ahead it was made."""
    end = {ahead: tomorrow + timedelta(days=ahead - 1) for ahead in FORECASTS}
    answer = json.loads(get("https://previous-runs-api.open-meteo.com/v1/forecast", {
        "latitude": ",".join(str(STATIONS[s]["lat"]) for s in stations),
        "longitude": ",".join(str(STATIONS[s]["lon"]) for s in stations),
        "hourly": ",".join(f"temperature_2m_previous_day{ahead}" for ahead in FORECASTS), "models": ",".join(MODELS),
        "start_date": start, "end_date": max(end.values()), "timezone": "Asia/Kolkata"}))
    rows = {ahead: [] for ahead in FORECASTS}
    # One airport comes back as an object, several as a list in the same order.
    for station, place in zip(stations, answer if isinstance(answer, list) else [answer], strict=True):
        hourly = place["hourly"]
        for ahead in FORECASTS:
            for model in MODELS:
                days = defaultdict(list)
                for t, value in zip(hourly["time"], hourly[f"temperature_2m_previous_day{ahead}_{model}"]):
                    days[t[:10]].append(value)
                rows[ahead] += [{"station": station, "date": day, "model": model, "tmax": max(v), "tmin": min(v)}
                                for day, v in days.items() if day <= end[ahead].isoformat() and None not in v
                                and POSSIBLE[0] < min(v) and max(v) < POSSIBLE[1]]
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


def observed(stations: list[str], start: date, end: date) -> list[dict]:
    """Highest and lowest temperature each airport reported on each day."""
    first, last = start - timedelta(days=1), end + timedelta(days=1)
    text = get("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py", {
        "station": stations, "data": "tmpc", "tz": "Etc/UTC", "format": "onlycomma", "missing": "M",
        "report_type": [3, 4], "year1": first.year, "month1": first.month, "day1": first.day,
        "year2": last.year, "month2": last.month, "day2": last.day})
    reports = defaultdict(list)
    for row in csv.DictReader(io.StringIO(text)):
        if row["tmpc"] != "M":
            reports[row["station"]].append((datetime.fromisoformat(row["valid"]) + IST, float(row["tmpc"])))
    rows = []
    for station in stations:
        days = defaultdict(list)
        for local, temperature in without_typos(sorted(reports[station])):
            days[local.date()].append((local.hour, temperature))
        for day, seen in sorted(days.items()):
            hours, temperatures = {h for h, _ in seen}, [t for _, t in seen]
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


def collect(stations: list[str], start: date, tomorrow: date, last_measured: date) -> None:
    f, o = forecasts(stations, start, tomorrow), observed(stations, start, last_measured)
    for ahead, rows in f.items():
        if rows:
            save(FORECASTS[ahead], rows, ("station", "date", "model"))
    if o:
        save("observed.csv", o, ("station", "date"))
    print(len(stations), "airports:", sum(map(len, f.values())), "forecasts,", len(o), "measured days", flush=True)


if __name__ == "__main__":
    first, last = map(date.fromisoformat, sys.argv[1:3])
    for station in sys.argv[3:] or STATIONS:  # years of data, so one airport at a time
        collect([station], first, last, last)
        time.sleep(6)  # both services are free, so go slowly
