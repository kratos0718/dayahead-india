"""Learn the habits of the weather models, and test that honestly. The rules are in PROTOCOL.md.

    python model.py choose     # July to December 2025, for picking a version
    python model.py test       # 2026, run once
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

DATA = Path(__file__).parent / "data"
TARGETS = {"tmax": "highest", "tmin": "lowest"}
WINDOW, MIN_DAYS = 30, 10
PERIODS = {"choose": ("2025-07-01", "2025-12-31"), "test": ("2026-01-01", "2026-12-26")}


def table(target: str) -> tuple[pd.DataFrame, list[str]]:
    """One row per airport and day: what each model said, how wrong it has been lately, and what happened."""
    f = pd.read_csv(DATA / "forecasts.csv", parse_dates=["date"])
    o = pd.read_csv(DATA / "observed.csv", parse_dates=["date"]).set_index(["station", "date"])[target]
    raw = f.pivot(index=["station", "date"], columns="model", values=target)
    models = list(raw.columns)
    places = pd.read_json(DATA / "stations.json", orient="index")
    parts = []
    for station, d in raw.groupby(level="station"):
        d = d.droplevel("station")
        d = d.reindex(pd.date_range(d.index.min(), d.index.max(), name="date"))
        out = pd.DataFrame(index=d.index)
        obs = o[station].reindex(d.index) if station in o.index.get_level_values(0) else pd.Series(index=d.index, dtype=float)
        mean = d.mean(axis=1)
        # shift(2): the evening before day D, the last complete day is D-2.
        def recent(x: pd.Series) -> pd.Series:
            return x.shift(2).rolling(WINDOW, min_periods=MIN_DAYS).mean()
        for m in models:
            out[m] = d[m]
            out[f"{m}_gap"] = d[m] - mean
            out[f"{m}_bias"] = recent(obs - d[m])
        out["average"], out["spread"] = mean, d.std(axis=1)
        out["bias"] = recent(obs - mean)
        out["bias_week"] = (obs - mean).shift(2).rolling(7, min_periods=3).mean()
        out["change"] = mean - obs.shift(2)
        out["last_known"] = obs.shift(2)
        angle = 2 * np.pi * d.index.dayofyear / 365.25
        out["season_sin"], out["season_cos"] = np.sin(angle), np.cos(angle)
        out["lat"], out["lon"] = places.loc[station, "lat"], places.loc[station, "lon"]
        out["station"], out["observed"] = station, obs
        parts.append(out.reset_index())
    t = pd.concat(parts, ignore_index=True).dropna(subset=["average"])
    t["corrected"] = t["average"] + t["bias"].fillna(0)
    features = [c for c in t.columns if c not in (*models, "date", "station", "observed", "corrected", "last_known")]
    return t, features


def fit_predict(train: pd.DataFrame, new: pd.DataFrame, features: list[str]) -> pd.DataFrame:
    """Middle forecast and an 80% range. The model learns what is left after the simple correction."""
    train = train.dropna(subset=["observed"])
    out = {}
    for name, q in (("low", 0.1), ("forecast", 0.5), ("high", 0.9)):
        gb = HistGradientBoostingRegressor(loss="quantile", quantile=q, learning_rate=0.05, max_iter=250,
                                           max_leaf_nodes=15, min_samples_leaf=60, l2_regularization=5.0,
                                           random_state=0)
        gb.fit(train[features], train["observed"] - train["corrected"])
        out[name] = new["corrected"] + gb.predict(new[features])
    return pd.DataFrame(out, index=new.index)


def walk_forward(target: str, start: str, end: str) -> tuple[pd.DataFrame, list[str]]:
    t, features = table(target)
    period = t[t["date"].between(start, end)].dropna(subset=["observed"])
    parts = [fit_predict(t[t["date"] < month.start_time], rows, features)
             for month, rows in period.groupby(period["date"].dt.to_period("M"))]
    return period.join(pd.concat(parts)), [c[:-4] for c in features if c.endswith("_gap")]


def score(r: pd.DataFrame, models: list[str]) -> dict:
    def mae(col: str) -> float:
        return round(float((r[col] - r["observed"]).abs().mean()), 3)
    gain = (r["corrected"] - r["observed"]).abs() - (r["forecast"] - r["observed"]).abs()
    weeks = gain.groupby(r["date"].dt.to_period("W")).agg(["sum", "count"]).to_numpy()
    rng = np.random.default_rng(0)
    draws = weeks[rng.integers(len(weeks), size=(5000, len(weeks)))].sum(axis=1)
    off = lambda col: (r[col] - r["observed"]).abs()
    return {"days": len(r), "airports": int(r["station"].nunique()),
            "error": {"repu": mae("forecast"), "average_corrected": mae("corrected"), "average": mae("average"),
                      "last_known_day": mae("last_known"), **{m: mae(m) for m in models}},
            "gain_over_corrected": [round(float(x), 3) for x in
                                    (gain.mean(), *np.percentile(draws[:, 0] / draws[:, 1], [2.5, 97.5]))],
            "within_2_degrees": {c: round(float((off(c) <= 2).mean()), 3) for c in ("forecast", "corrected", "average")},
            "inside_80_range": round(float(r["observed"].between(r["low"], r["high"]).mean()), 3),
            "range_width": round(float((r["high"] - r["low"]).mean()), 2)}


if __name__ == "__main__":
    which = sys.argv[1]
    result = {}
    for target, word in TARGETS.items():
        r, models = walk_forward(target, *PERIODS[which])
        result[word] = score(r, models)
        if which == "test":
            r[["station", "date", "observed", "low", "forecast", "high", "corrected", "average", *models]].round(2).to_csv(
                DATA / f"test_{target}.csv", index=False)
    print(json.dumps(result, indent=1))
    (DATA / f"result_{which}.json").write_text(json.dumps(result, indent=1) + "\n")
