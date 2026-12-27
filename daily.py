"""Forecast the next three days for every airport, and score the forecasts made earlier.

    python daily.py

A forecast is added to data/live.csv once and never changed. The GitHub commit shows when it was made.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

import collect
import model

LIVE = model.DATA / "live.csv"
PAGE = Path(__file__).parent / "docs" / "data.json"
IST = timezone(timedelta(hours=5, minutes=30))
KEEP = ["low", "forecast", "high", "corrected", "average"]


def forecast(today: pd.Timestamp, issued: str) -> pd.DataFrame:
    parts = []
    for ahead in collect.FORECASTS:
        day = today + pd.Timedelta(days=ahead)
        for target in model.TARGETS:
            t, features = model.table(target, ahead)
            new = t[t["date"] == day]
            r = new.join(model.fit_predict(t[t["date"] < day], new, features))
            parts.append(r[["station", "date", *KEEP]].assign(target=target, issued=issued, ahead=ahead))
    return pd.concat(parts).round(2)


def add_once(new: pd.DataFrame) -> pd.DataFrame:
    """Append forecasts. One that was already made for the same airport, day and distance stays as it was."""
    new = new.assign(date=new["date"].dt.strftime("%Y-%m-%d"))
    old = pd.read_csv(LIVE) if LIVE.exists() else new.iloc[:0]
    live = pd.concat([old, new]).drop_duplicates(["station", "date", "target", "ahead"], keep="first")
    live.to_csv(LIVE, index=False)
    return live


def page_data(live: pd.DataFrame, today: pd.Timestamp) -> dict:
    obs = pd.read_csv(model.DATA / "observed.csv").melt(["station", "date"], ["tmax", "tmin"], "target", "observed").dropna()
    past = live.merge(obs, on=["station", "date", "target"])
    record = {}
    for (ahead, target), rows in past.groupby(["ahead", "target"]):
        error = {c: round(float((rows[c] - rows["observed"]).abs().mean()), 2) for c in ("forecast", "corrected", "average")}
        record.setdefault(str(ahead), {})[target] = {
            "forecasts": len(rows), "days": int(rows["date"].nunique()), "error": error,
            "inside_range": round(float(rows["observed"].between(rows["low"], rows["high"]).mean()), 2)}
    test = json.loads((model.DATA / "result_test.json").read_text())
    return {"issued": live["issued"].iloc[-1], "live_since": live["date"].min(), "verdict": verdict(test), "test": test,
            "further": further(),
            "days": [one_day(live, today, a) for a in collect.FORECASTS], "record": record}


def further() -> dict:
    """Repaired results at each distance, so the table compares like with like. One day ahead is the repaired re-run."""
    files = {a: "result_cleaned.json" if a == 1 else f"result_day{a}.json" for a in collect.FORECASTS}
    return {str(a): {t: {"error": r["error"], "gain": r["gain_over_corrected"]}
                     for t, r in json.loads((model.DATA / name).read_text()).items()} for a, name in files.items()}


def one_day(live: pd.DataFrame, today: pd.Timestamp, ahead: int) -> dict:
    day = str((today + pd.Timedelta(days=ahead)).date())
    live = live[(live["date"] == day) & (live["ahead"] == ahead)]
    raw = pd.read_csv(model.DATA / collect.FORECASTS[ahead])
    raw = raw[raw["date"] == day]
    cities = {t: city_scores(t, ahead) for t in model.TARGETS}
    places = []
    for station, s in collect.STATIONS.items():
        now, said = live[live["station"] == station].set_index("target"), raw[raw["station"] == station]
        if len(now) == 2:
            places.append({"id": station, **s, **{t: {k: float(now.loc[t, k]) for k in KEEP} | {
                "models": dict(zip(said["model"], said[t])), "test": cities[t][station]} for t in model.TARGETS}})
    return {"day": day, "ahead": ahead, "places": places}


def city_scores(target: str, ahead: int) -> dict:
    """Average miss at each airport in the 2026 test: DayAhead, and the weather model that did best there."""
    r = pd.read_csv(model.DATA / (f"test_{target}.csv" if ahead == 1 else f"test_{target}_day{ahead}.csv"))
    miss = r[["forecast", *collect.MODELS]].sub(r["observed"], axis=0).abs().groupby(r["station"]).mean()
    best = miss[collect.MODELS]
    return {s: {"dayahead": round(miss.loc[s, "forecast"], 2), "best": round(best.loc[s].min(), 2),
                "best_model": best.loc[s].idxmin()} for s in miss.index}


def verdict(test: dict) -> str:
    """One sentence about the 2026 test. It has to work for a bad result too."""
    error, (gain, low, high) = test["highest"]["error"], test["highest"]["gain_over_corrected"]
    single = min(v for k, v in error.items() if k in collect.MODELS)
    text = (f"For the day’s high, DayAhead missed by {error['dayahead']:.2f}° on average. "
            f"The best single weather model missed by {single:.2f}°. ")
    if low > 0:
        return text + f"The simplest fix, the models’ average minus its recent error, was {gain:.2f}° worse than DayAhead (95% interval {low:.2f}° to {high:.2f}°)."
    return text + "It was not clearly better than the simplest fix, the models’ average minus its recent error."


if __name__ == "__main__":
    now = datetime.now(IST)
    today = now.date()
    # Five days back, because airport reports sometimes arrive late.
    collect.collect(list(collect.STATIONS), today - timedelta(days=5), today + timedelta(days=1), today - timedelta(days=1))
    live = add_once(forecast(pd.Timestamp(today), now.strftime("%Y-%m-%d %H:%M IST")))
    PAGE.parent.mkdir(exist_ok=True)
    PAGE.write_text(json.dumps(page_data(live, pd.Timestamp(today)), indent=1) + "\n")
    print(live.tail(4).to_string())
