"""Learn the habits of the weather models, and test that honestly. The rules are in PROTOCOL.md.

    python model.py choose     # July to December 2025, for picking a version
    python model.py test       # 2026, run once
    python model.py cleaned    # 2026 again, after typing mistakes in the airport reports were removed
    python model.py ahead 2    # 2026, two days ahead (or 3), run once
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import collect

DATA = Path(__file__).parent / "data"
TARGETS = {"tmax": "highest", "tmin": "lowest"}
WINDOW, MIN_DAYS = 30, 10
RANGE = (0.07, 0.93)
HOT = 40  # °C
PERIODS = {"choose": ("2025-07-01", "2025-12-31"), "test": ("2026-01-01", "2026-12-26"),
           "cleaned": ("2026-01-01", "2026-12-26")}


def table(target: str, ahead: int = 1) -> tuple[pd.DataFrame, list[str]]:
    """One row per airport and day: what each model said, how wrong it has been lately, and what happened."""
    f = pd.read_csv(DATA / collect.FORECASTS[ahead], parse_dates=["date"])
    known = ahead + 1  # the evening before day D, the last complete day is D-2; two evenings before, D-3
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
        def recent(x: pd.Series) -> pd.Series:
            return x.shift(known).rolling(WINDOW, min_periods=MIN_DAYS).mean()
        for m in models:
            out[m] = d[m]
            out[f"{m}_gap"] = d[m] - mean
            out[f"{m}_bias"] = recent(obs - d[m])
        out["average"], out["spread"] = mean, d.std(axis=1)
        out["bias"] = recent(obs - mean)
        out["bias_week"] = (obs - mean).shift(known).rolling(7, min_periods=3).mean()
        out["change"] = mean - obs.shift(known)
        out["last_known"] = obs.shift(known)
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
    """Middle forecast and an 80% range. Everything learns what is left after the simple correction."""
    train = train.dropna(subset=["observed"])
    y = train["observed"] - train["corrected"]

    def trees(q: float) -> np.ndarray:
        gb = HistGradientBoostingRegressor(loss="quantile", quantile=q, learning_rate=0.05, max_iter=250,
                                           max_leaf_nodes=15, min_samples_leaf=60, l2_regularization=5.0,
                                           random_state=0)
        return gb.fit(train[features], y).predict(new[features])

    def straight(t: pd.DataFrame) -> pd.DataFrame:
        """Each model after removing its own recent error, for the linear fits. A missing model counts as average."""
        models = [c[:-4] for c in features if c.endswith("_gap")]
        x = pd.DataFrame({m: t[m] + t[f"{m}_bias"] - t["corrected"] for m in models})
        return x.join(t[["bias", "bias_week", "change", "spread", "season_sin", "season_cos"]]).fillna(0)

    def line(rows: pd.Index, at: pd.Index) -> np.ndarray:
        ridge = make_pipeline(StandardScaler(), RidgeCV(np.logspace(0, 4, 9)))
        return ridge.fit(x_train.loc[rows], y[rows]).predict(x_new.loc[at])

    x_train, x_new = straight(train), straight(new)
    everywhere, own = line(train.index, new.index), pd.Series(0.0, index=new.index)
    for station, rows in new.groupby("station"):
        own[rows.index] = line(train.index[train["station"] == station], rows.index)
    middle = (trees(0.5) + everywhere + own) / 3
    # Trees make the range too narrow on new data, so they are asked for a wider one (picked on 2025).
    low, high = trees(RANGE[0]), trees(RANGE[1])
    out = pd.DataFrame({"low": np.minimum(low, middle), "forecast": middle, "high": np.maximum(high, middle)}, index=new.index)
    return out.add(new["corrected"], axis=0)


def walk_forward(target: str, start: str, end: str, ahead: int = 1) -> tuple[pd.DataFrame, list[str]]:
    t, features = table(target, ahead)
    period = t[t["date"].between(start, end)].dropna(subset=["observed"])
    parts = [fit_predict(t[t["date"] < month.start_time - pd.Timedelta(days=ahead)], rows, features)
             for month, rows in period.groupby(period["date"].dt.to_period("M"))]
    return period.join(pd.concat(parts)), [c[:-4] for c in features if c.endswith("_gap")]


def with_interval(gain: pd.Series, dates: pd.Series) -> list[float]:
    """Average gain and its 95% interval, resampling whole weeks."""
    weeks = gain.groupby(dates.dt.to_period("W")).agg(["sum", "count"]).to_numpy()
    rng = np.random.default_rng(0)
    draws = weeks[rng.integers(len(weeks), size=(5000, len(weeks)))].sum(axis=1)
    return [round(float(x), 3) for x in (gain.mean(), *np.percentile(draws[:, 0] / draws[:, 1], [2.5, 97.5]))]


def score(r: pd.DataFrame, models: list[str]) -> dict:
    def mae(col: str) -> float:
        return round(float((r[col] - r["observed"]).abs().mean()), 3)
    gain = (r["corrected"] - r["observed"]).abs() - (r["forecast"] - r["observed"]).abs()
    off = lambda col: (r[col] - r["observed"]).abs()
    return {"days": len(r), "airports": int(r["station"].nunique()),
            "error": {"dayahead": mae("forecast"), "average_corrected": mae("corrected"), "average": mae("average"),
                      "last_known_day": mae("last_known"), **{m: mae(m) for m in models}},
            "gain_over_corrected": with_interval(gain, r["date"]),
            "within_2_degrees": {c: round(float((off(c) <= 2).mean()), 3) for c in ("forecast", "corrected", "average")},
            "inside_80_range": round(float(r["observed"].between(r["low"], r["high"]).mean()), 3),
            "range_width": round(float((r["high"] - r["low"]).mean()), 2),
            "days_40_or_more": hot_days(r[r["corrected"] >= HOT])}


def hot_days(r: pd.DataFrame) -> dict:
    """Days picked by the forecast, not by what was measured: picking days that turned out hot makes every forecast look too cool."""
    miss = {c: r[c] - r["observed"] for c in ("forecast", "corrected")}
    return {"days": len(r)} if r.empty else {
        "days": len(r), "error": {c: round(float(m.abs().mean()), 3) for c, m in miss.items()},
        "too_warm_by": {c: round(float(m.mean()), 3) for c, m in miss.items()},
        "gain_over_corrected": with_interval(miss["corrected"].abs() - miss["forecast"].abs(), r["date"])}


if __name__ == "__main__":
    which = sys.argv[1]
    ahead = int(sys.argv[2]) if which == "ahead" else 1
    name = f"day{ahead}" if which == "ahead" else which
    result = {}
    for target, word in TARGETS.items():
        r, models = walk_forward(target, *PERIODS["cleaned" if which == "ahead" else which], ahead)
        result[word] = score(r, models)
        if which in ("test", "ahead"):
            r[["station", "date", "observed", "low", "forecast", "high", "corrected", "average", *models]].round(2).to_csv(
                DATA / (f"test_{target}.csv" if ahead == 1 else f"test_{target}_day{ahead}.csv"), index=False)
    print(json.dumps(result, indent=1))
    (DATA / f"result_{name}.json").write_text(json.dumps(result, indent=1) + "\n")
