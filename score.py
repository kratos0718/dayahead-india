"""Score any forecast on the 2026 benchmark.

    python score.py my_forecast.csv        # made one day ahead
    python score.py my_forecast.csv 3      # made three days ahead

The file needs the columns station, date, target (tmax or tmin) and forecast, with one row for every airport and day
in the benchmark. `python score.py --days days.csv` writes the list to fill in.
"""

from __future__ import annotations

import sys

import pandas as pd

import model

KEY = ["station", "date", "target"]


def benchmark(ahead: int = 1) -> pd.DataFrame:
    """Every airport and day of 2026 with a measurement, and the reference: the models' average minus its recent error."""
    parts = []
    for target in model.TARGETS:
        t = model.table(target, ahead)[0]
        t = t[t["date"].between(*model.PERIODS["cleaned"])].dropna(subset=["observed"])
        parts.append(t[["station", "date", "observed", "corrected"]].assign(target=target))
    return pd.concat(parts, ignore_index=True)


def score(submission: pd.DataFrame, days: pd.DataFrame) -> dict:
    s = submission.assign(date=pd.to_datetime(submission["date"]))[[*KEY, "forecast"]]
    if s.duplicated(KEY).any():
        raise ValueError("Some airport-days appear twice.")
    r = days.merge(s, on=KEY, how="left")
    missing = r["forecast"].isna().sum()
    if missing:  # otherwise the hard days could be left out
        raise ValueError(f"{missing} of {len(r)} airport-days have no forecast.")
    out = {}
    for target, d in r.groupby("target"):
        miss, reference = (d["forecast"] - d["observed"]).abs(), (d["corrected"] - d["observed"]).abs()
        gain, low, high = model.with_interval(reference - miss, d["date"])
        out[target] = {"airport_days": len(d), "miss": round(float(miss.mean()), 3), "reference": round(float(reference.mean()), 3),
                       "better_than_reference_by": gain, "interval": [low, high]}
    return out


if __name__ == "__main__":
    if sys.argv[1] == "--days":
        benchmark()[KEY].to_csv(sys.argv[2], index=False)
    else:
        try:
            result = score(pd.read_csv(sys.argv[1]), benchmark(int(sys.argv[2]) if len(sys.argv) > 2 else 1))
        except ValueError as error:
            sys.exit(str(error))
        for target, r in result.items():
            print(f"{model.TARGETS[target]:8} missed by {r['miss']:.3f}°, reference {r['reference']:.3f}°, "
                  f"better by {r['better_than_reference_by']:+.3f}° (95% interval {r['interval'][0]:+.3f} to {r['interval'][1]:+.3f}), "
                  f"{r['airport_days']} airport-days")
