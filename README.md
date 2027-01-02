# DayAhead India

The highest and lowest temperature at 24 Indian airports for the next three days, how wrong each forecast was, and an open
benchmark for testing your own. **[See the forecast](https://kratos0718.github.io/dayahead-india/)** or read
[how it was tested](https://www.abhinavbuilds.online/writing/correcting-weather-forecasts-india/).

Big weather models often disagree about India. On 10 June 2026 the day-ahead forecasts for Visakhapatnam's high ran
from 35.0 to 41.5 °C. DayAhead looks at eight of them, learns where each one tends to go wrong at each airport and season,
and corrects for it.

## Did it work?

I wrote the [rules of the test](PROTOCOL.md) and picked the model on 2025 data, then ran it once on 2026 (the first run, before any repairs): 24 airports,
about 8,300 forecasts of the high and as many of the low. Average miss in °C:

| | High | Low |
|---|---|---|
| **DayAhead** | **0.79** | **0.80** |
| Average of the models, minus its error over the last 30 days | 0.84 | 0.84 |
| Average of the models | 1.03 | 1.10 |
| Best single model | 1.15 (Met Office, UK) | 1.16 (ICON, Germany) |
| Same as the last known day | 1.50 | 1.35 |

Most of the improvement comes from the simple correction in the second row, which takes ten lines of code. DayAhead's extra
gain over it is small but real: 0.05 °C for the high (95% interval 0.04 to 0.07) and 0.04 °C for the low (0.03 to 0.05).
Its 80% range caught the measurement 84% of the time for the high and 83% for the low, so it is slightly too wide.

It did better in every one of the 24 cities, for the high and the low, even against the weather model that turned out best
in that city. Some weather models have missing days, so I also compared them only on the days when all eight are present:
DayAhead missed by 0.77 °C for both, the best single model by 1.14 °C for the high and 1.13 °C for the low.

**Repairs after the test.** Looking at the worst misses, I found that Kolkata's airport had "measured" 2 °C in July. I added a
rule that drops a reading when it jumps more than 6 °C away from both its neighbours and comes straight back. It never
looks at a forecast, and it changed 16 of the 16,652 values in the 2026 test. I also found two weeks of forecasts near
-57 °C from one model in April 2024, which is training data, and removed them. Run again after both repairs, DayAhead misses by
0.78 °C for the high and 0.77 °C for the low, against 0.84 and 0.81 for the simple correction. The table above is
the first run, as the rules promised.

## Two and three days ahead

Later I asked whether the same model still helps further ahead. The [rules](PROTOCOL.md#two-and-three-days-ahead-rules-written-before-collecting-any-of-it)
were published before I collected the data. The model's settings were not changed, but a training-date bug was fixed while writing this test (see below). Average miss in 2026, in °C:

| Forecast made | High: DayAhead | Simple correction | Best single model | Low: DayAhead | Simple correction | Best single model |
|---|---|---|---|---|---|---|
| 1 day before | **0.78** | 0.84 | 1.15 | **0.77** | 0.81 | 1.14 |
| 2 days before | **0.86** | 0.94 | 1.28 | **0.82** | 0.86 | 1.19 |
| 3 days before | **0.93** | 1.02 | 1.36 | **0.87** | 0.92 | 1.23 |

DayAhead's forecast from three days before is closer than the best single model's from one day before. Most of that is the
airport correction, not the machine learning: the simple correction manages it too. The gain over the simple correction
is 0.07 °C (95% interval 0.05 to 0.10) and 0.09 °C (0.06 to 0.11) for the high two and three days ahead, and 0.04 °C (0.03 to 0.05) and
0.05 °C (0.03 to 0.07) for the low. The 80% range caught 83 to 84% of the measurements.

**Hot days.** When the simple correction said 40 °C or more (231 to 241 airport-days), DayAhead missed by 0.77, 0.89 and
0.95 °C at one, two and three days. That is about the same as on other days, and it ran 0.2 to 0.3 °C too warm. On those days it was
not clearly better than the simple correction: all three intervals include zero.

All three rows use the repaired measurements. While writing this test I noticed that the first one trained on
one day too many: for the 1st of each month it could learn from the day before, which isn't over when the forecast is made.
That is fixed. On the repaired run ([`data/result_cleaned.json`](data/result_cleaned.json)), it moved the averages by 0.001 °C.

## The live record

A test on past data can always hide a mistake. So GitHub is set to run `daily.py` every evening, which adds forecasts for the
next three days to [`data/live.csv`](data/live.csv) before those days start. Whether a scheduled run has added rows is shown on its [run list](https://github.com/kratos0718/dayahead-india/actions/workflows/daily.yml).
The first live rows, for 28 to 30 December, were committed by the author, not by the scheduled run.

The five scheduled runs from 28 December to 1 January started late, between 00:40 and 05:04 instead of 18:00, because GitHub delays
scheduled jobs. At that hour the weather models' runs for the rest of the day don't exist yet, and Open-Meteo fills those
hours with older ones. So these forecasts had less to work with than the ones in the test, and their score isn't a like-for-like check of it. They
stay in the record, and `issued` shows the time of each. From 2 January scheduled runs only forecast between 17:00 and 23:00 in India. The 2 January run was started by hand at 18:26, because GitHub
had skipped the evening one.

A forecast is never changed after it is made (there is
a test for that), and the commit shows when it was published. The page scores it once the airports have reported.

## Beat it

The data, the rules and the scoring are open, so any forecast can be measured the same way: 24 airports, 1 January to
26 December 2026, 16,652 highs and lows.

```bash
python score.py --days days.csv        # the airports and days to forecast
python score.py my_forecast.csv        # columns: station, date, target, forecast
python score.py my_forecast.csv 3      # the same, for forecasts made three days before
```

| Forecast | High | Low | Better than the reference by |
|---|---|---|---|
| **DayAhead, 1 day before** | **0.79** | **0.78** | 0.05 and 0.03 |
| Reference, 1 day before: average of the models, minus its error over the last 30 days | 0.84 | 0.81 | |
| **DayAhead, 2 days before** | **0.86** | **0.82** | 0.07 and 0.04 |
| Reference, 2 days before | 0.94 | 0.86 | |
| **DayAhead, 3 days before** | **0.93** | **0.87** | 0.09 and 0.05 |
| Reference, 3 days before | 1.02 | 0.92 | |

These are scored on the repaired measurements. The one-day rows score the forecasts from the first run.

1. Use only what was known when the forecast is made: model forecasts from 24, 48 or 72 hours before each hour, and
   measurements up to the day before it is made.
2. Choose your version on 2025, not on 2026.
3. Forecast every airport and day. The scorer refuses a file with gaps, because leaving out hard days would lower the error.
4. An improvement counts when its 95% interval, resampled by whole weeks, stays above zero.

To join the table, open an issue with your code and the output of `score.py`. The 2026 answers are public, so a score
without code can't be checked. Forecasts published before the day starts, like the live record above, are stronger proof still.

## How it works

1. `collect.py` gets what each model said 24, 48 and 72 hours ahead ([Open-Meteo](https://open-meteo.com/), February 2024 onwards)
   and what the airports measured ([Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/)).
2. `model.py` starts from the average of the models minus its recent error. Boosted trees, one linear model for all
   airports and one per airport then predict what is still wrong, and their answers are averaged.
3. Measurements from the day the forecast is made are off limits, because that day isn't over yet.

```bash
pip install -r requirements.txt
pytest -q
python model.py choose    # the 2025 comparison
python model.py ahead 3   # the 2026 test, three days ahead
python daily.py           # forecast the next three days
```

## Limits

- Airports only. A dense city centre can be hotter than its airport.
- Airports report whole degrees, so even a perfect forecast would miss by about a quarter of a degree.
- The weather models give one value for a grid square several kilometres wide. Part of their error is the difference between that square
  and the runway, which is exactly the part that is easy to correct.
- In the test, the forecast for 18:00 to midnight could use model runs from up to six hours after the evening
  forecast is made. The high is almost never in those hours. The low sometimes is.
- The typing-mistake rule checks a reading only when there are readings within three hours on both sides. One clear case
  in the 2026 test got through: Kolkata's airport reported a low of 7 °C on 13 July, between 27 and 26 °C days, when the models
  said about 27. It moves the one-day low's average error by about 0.002 °C, and the figures above were not re-run for it.
- The same rule can look at the next day's early readings (00:00 to 02:59) when it checks a reading in the last three hours of a day. Those
  readings are known by the evening before a forecast is made, so nothing is from the future, but this departs from
  [PROTOCOL.md](PROTOCOL.md), which says the day before is off limits. The effect was not measured.
- Temperature only, up to three days ahead. For warnings, follow the [India Meteorological Department](https://mausam.imd.gov.in/).

The [data](data/README.md) is free to use: about 578,000 forecasts matched with what the airports measured. Forecast data
from Open-Meteo.com, CC BY 4.0. Code under the MIT licence.
