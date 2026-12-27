# The data

What eight weather models said one, two and three days ahead, and what 24 Indian airports then measured. February 2024 to now, one row
per airport and day, updated each evening by the daily run (see the main README for how far that has been checked).

| File | Rows | Columns |
|---|---|---|
| `forecasts.csv` | about 192,000 | `station`, `date`, `model`, `tmax`, `tmin`: highest and lowest temperature (°C) the model predicted for that day, 24 hours before each hour |
| `forecasts_day2.csv`, `forecasts_day3.csv` | about 194,000 and 192,000 | the same, 48 and 72 hours before |
| `observed.csv` | about 24,700 | `station`, `date`, `tmax`, `tmin`: highest and lowest temperature the airport reported. Empty if it reported too few hours |
| `stations.json` | 24 | airport code, city, latitude, longitude |
| `live.csv` | grows daily | DayAhead's own forecasts, with the time each was made (`issued`) and how many days ahead (`ahead`) |
| `test_tmax.csv`, `test_tmin.csv` | about 8,300 each | every forecast in the 2026 test, next to the measurement. `_day2` and `_day3` for two and three days ahead |
| `result_test.json`, `result_cleaned.json` | | scores of the first run, and of the run after the repairs below. `result_day2.json` and `result_day3.json` for further ahead |

A day runs from midnight to midnight in India (UTC+5:30).

```python
import pandas as pd
url = "https://raw.githubusercontent.com/kratos0718/dayahead-india/main/data/"
forecasts, observed = pd.read_csv(url + "forecasts.csv"), pd.read_csv(url + "observed.csv")
both = forecasts.merge(observed, on=["station", "date"], suffixes=("_forecast", "_measured"))
print((both["tmax_forecast"] - both["tmax_measured"]).abs().groupby(both["model"]).mean())
```

## Things to know before using it

- **Broken forecasts, removed.** The archive holds values near -57 °C from the CMA model for all airports from 17 April to
  2 May 2024. Those 384 rows are left out.
- **Typing mistakes, removed.** Single airport readings that jump more than 6 °C away from both neighbours and come
  straight back are dropped before the day's high and low are taken.
- **Small airports close at night.** A high needs reports in 6 of the 8 hours from 10:00 to 17:59, a low in 4 of the 6 hours
  from 03:00 to 08:59.
- **Whole degrees.** Airports round to 1 °C.
- **Models change.** The UK model starts in August 2024, and all of them are upgraded from time to time.
- `test_tmax.csv` and `test_tmin.csv` hold the measurements as they were in the first run, before the typing mistakes were removed.

## Sources

Forecasts: [Open-Meteo](https://open-meteo.com/) Previous Runs API, CC BY 4.0, from the national weather services of the USA, Germany,
Japan, Canada, France, the UK and China, and from ECMWF. Reduced here to daily highs and lows. Measurements: airport
reports collected by the [Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/). The files in this folder are shared under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
