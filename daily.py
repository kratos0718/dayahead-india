"""Forecast tomorrow for every airport, and score the forecasts made earlier.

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


def forecast(tomorrow: pd.Timestamp, issued: str) -> pd.DataFrame:
    parts = []
    for target in model.TARGETS:
        t, features = model.table(target)
        new = t[t["date"] == tomorrow]
        r = new.join(model.fit_predict(t[t["date"] < tomorrow], new, features))
        parts.append(r[["station", "date", *KEEP]].assign(target=target, issued=issued))
    return pd.concat(parts).round(2)


def add_once(new: pd.DataFrame) -> pd.DataFrame:
    """Append forecasts. One that was already made for the same airport and day stays as it was."""
    new = new.assign(date=new["date"].dt.strftime("%Y-%m-%d"))
    old = pd.read_csv(LIVE) if LIVE.exists() else new.iloc[:0]
    live = pd.concat([old, new]).drop_duplicates(["station", "date", "target"], keep="first")
    live.to_csv(LIVE, index=False)
    return live


def page_data(live: pd.DataFrame, day: str) -> dict:
    obs = pd.read_csv(model.DATA / "observed.csv").melt(["station", "date"], ["tmax", "tmin"], "target", "observed").dropna()
    raw = pd.read_csv(model.DATA / "forecasts.csv")
    past = live.merge(obs, on=["station", "date", "target"])
    record = {}
    for target, rows in past.groupby("target"):
        error = {c: round(float((rows[c] - rows["observed"]).abs().mean()), 2) for c in ("forecast", "corrected", "average")}
        record[target] = {"forecasts": len(rows), "days": int(rows["date"].nunique()), "error": error,
                          "inside_range": round(float(rows["observed"].between(rows["low"], rows["high"]).mean()), 2)}
    cities = {t: city_scores(t) for t in model.TARGETS}
    places = []
    for station, s in collect.STATIONS.items():
        now = live[(live["station"] == station) & (live["date"] == day)].set_index("target")
        if len(now) < 2:
            continue
        said = raw[(raw["station"] == station) & (raw["date"] == day)]
        places.append({"id": station, **s,
                       **{t: {k: float(now.loc[t, k]) for k in KEEP} | {"models": dict(zip(said["model"], said[t])),
                                                                 "test": cities[t][station]}
                          for t in model.TARGETS}})
    test = json.loads((model.DATA / "result_test.json").read_text())
    return {"day": day, "issued": live.loc[live["date"] == day, "issued"].iloc[0], "live_since": live["date"].min(),
            "verdict": verdict(test), "test": test, "places": places, "record": record}


def city_scores(target: str) -> dict:
    """Average miss at each airport in the 2026 test: DayAhead, and the weather model that did best there."""
    r = pd.read_csv(model.DATA / f"test_{target}.csv")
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
    tomorrow = pd.Timestamp(now.date() + timedelta(days=1))
    live = add_once(forecast(tomorrow, now.strftime("%Y-%m-%d %H:%M IST")))
    PAGE.parent.mkdir(exist_ok=True)
    PAGE.write_text(json.dumps(page_data(live, str(tomorrow.date())), indent=1) + "\n")
    print(live.tail(4).to_string())
