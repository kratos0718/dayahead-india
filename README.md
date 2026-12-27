# Repu

*Repu* (రేపు) is Telugu for tomorrow. It forecasts tomorrow's highest and lowest temperature at 24 Indian airports,
and publishes how wrong it was. **[See tomorrow's forecast](https://kratos0718.github.io/repu/)**

Big weather models often disagree about India. On 10 June 2026 the day-ahead forecasts for Visakhapatnam's high ran
from 35.0 to 41.5 °C. Repu looks at eight of them, learns where each one tends to go wrong at each airport and season,
and corrects for it.

## Did it work?

I wrote the [rules of the test](PROTOCOL.md) and picked the model on 2025 data, then ran it once on 2026: 24 airports,
about 8,300 forecasts of the high and as many of the low. Average miss in °C:

| | High | Low |
|---|---|---|
| **Repu** | **0.79** | **0.80** |
| Average of the models, minus its error over the last 30 days | 0.84 | 0.84 |
| Average of the models | 1.03 | 1.10 |
| Best single model | 1.15 (Met Office, UK) | 1.16 (ICON, Germany) |
| Same as the last known day | 1.50 | 1.35 |

Most of the improvement comes from the simple correction in the second row, which takes ten lines of code. Repu's extra
gain over it is small but real: 0.05 °C for the high (95% interval 0.04 to 0.07) and 0.04 °C for the low (0.03 to 0.05).
Its 80% range caught the measurement 84% of the time for the high and 83% for the low, so it is slightly too wide.

It did better in every one of the 24 cities, for the high and the low, even against the weather model that turned out best
in that city.

**Repairs after the test.** Looking at the worst misses, I found that Kolkata's airport had "measured" 2 °C in July. I added a
rule that drops a reading when it jumps more than 6 °C away from both its neighbours and comes straight back. It never
looks at a forecast, and it changed 16 of the 16,652 values in the 2026 test. I also found two weeks of forecasts near
-57 °C from one model in April 2024, which is training data, and removed them. Run again after both repairs, Repu misses by
0.78 °C for the high and 0.77 °C for the low, against 0.84 and 0.81 for the simple correction. The table above is
the first run, as the rules promised.

## The live record

A test on past data can always hide a mistake. So every evening GitHub runs `daily.py`, which adds a forecast for the
next day to [`data/live.csv`](data/live.csv) before that day starts. A forecast is never changed after it is made (there is
a test for that), and the commit shows when it was published. The page scores it once the airports have reported.

## How it works

1. `collect.py` gets what each model said 24 hours ahead ([Open-Meteo](https://open-meteo.com/), February 2024 onwards)
   and what the airports measured ([Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/)).
2. `model.py` starts from the average of the models minus its recent error. Boosted trees, one linear model for all
   airports and one per airport then predict what is still wrong, and their answers are averaged.
3. Measurements from the evening before are off limits, because that day isn't over when the forecast is made.

```bash
pip install -r requirements.txt
pytest -q
python model.py choose    # the 2025 comparison
python daily.py           # forecast tomorrow
```

## Limits

- Airports only. A dense city centre can be hotter than its airport.
- Airports report whole degrees, so even a perfect forecast would miss by about a quarter of a degree.
- The weather models give one value for a grid square several kilometres wide. Part of their error is the difference between that square
  and the runway, which is exactly the part that is easy to correct.
- In the test, the forecast for 18:00 to midnight could use model runs from up to a few hours after the evening
  forecast is made. The high is almost never in those hours. The low sometimes is.
- Temperature only, one day ahead. For warnings, follow the [India Meteorological Department](https://mausam.imd.gov.in/).

The [data](data/README.md) is free to use: about 192,000 forecasts matched with what the airports measured. Forecast data
from Open-Meteo.com, CC BY 4.0. Code under the MIT licence.
