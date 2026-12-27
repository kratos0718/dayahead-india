"""The promises that matter: no peeking at the future, no rewritten forecasts, and only typing mistakes removed."""

import json
from datetime import datetime, timedelta

import pandas as pd
import pytest

import collect
import daily
import model
import score


@pytest.mark.parametrize("ahead", [1, 2, 3])
def test_features_ignore_measurements_that_do_not_exist_yet(tmp_path, monkeypatch, ahead):
    days = pd.date_range("2025-01-01", periods=60)
    f = pd.DataFrame([{"station": "VOVZ", "date": d, "model": m, "tmax": 30 + i % 5 + k, "tmin": 20.0}
                      for i, d in enumerate(days) for k, m in enumerate(["a", "b"])])
    o = pd.DataFrame({"station": "VOVZ", "date": days, "tmax": [31.0 + i % 7 for i in range(60)], "tmin": 21.0})
    (tmp_path / "stations.json").write_text((model.DATA / "stations.json").read_text())
    monkeypatch.setattr(model, "DATA", tmp_path)
    f.to_csv(tmp_path / collect.FORECASTS[ahead], index=False)

    def row(changed_from):
        x = o.copy()
        x.loc[x["date"] >= changed_from, "tmax"] = 99.0
        x.to_csv(tmp_path / "observed.csv", index=False)
        t, features = model.table("tmax", ahead)
        return t.set_index("date").loc[days[50], [*features, "corrected", "last_known"]].astype(float)

    clean = row(pd.Timestamp("2030-01-01"))
    pd.testing.assert_series_equal(clean, row(days[50 - ahead]))   # the day it is made, and later: must not matter
    assert not clean.equals(row(days[50 - ahead - 1]))             # the last complete day: allowed, so it does


def test_a_published_forecast_is_never_changed(tmp_path, monkeypatch):
    monkeypatch.setattr(daily, "LIVE", tmp_path / "live.csv")
    def made(value):
        return pd.DataFrame({"station": ["VOVZ"], "date": pd.to_datetime(["2026-12-28"]), "target": ["tmax"], "ahead": [1], "forecast": [value]})
    daily.add_once(made(29.0))
    assert daily.add_once(made(35.0))["forecast"].tolist() == [29.0]


def test_a_typo_is_dropped_but_a_storm_stays():
    def kept(*temperatures):
        start = datetime(2026, 7, 4)
        return [t for _, t in collect.without_typos([(start + timedelta(minutes=30 * i), t) for i, t in enumerate(temperatures)])]
    assert kept(27, 26, 2, 26, 26) == [27, 26, 26, 26]
    assert kept(37, 37, 25, 24, 25) == [37, 37, 25, 24, 25]


def test_the_further_table_uses_the_repaired_run_for_one_day(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "DATA", tmp_path)
    def result(value):
        return {t: {"error": {"dayahead": value}, "gain_over_corrected": [0.0, 0.0, 0.0]} for t in ("highest", "lowest")}
    for name, value in [("result_test.json", 0.79), ("result_cleaned.json", 0.78), ("result_day2.json", 0.86), ("result_day3.json", 0.93)]:
        (tmp_path / name).write_text(json.dumps(result(value)))
    assert [daily.further()[a]["highest"]["error"]["dayahead"] for a in ("1", "2", "3")] == [0.78, 0.86, 0.93]


def test_the_benchmark_refuses_a_forecast_that_skips_days():
    days = score.benchmark()
    perfect = days.rename(columns={"observed": "forecast"})
    assert score.score(perfect, days)["tmax"]["miss"] == 0
    with pytest.raises(ValueError, match="1 of"):
        score.score(perfect.iloc[1:], days)
