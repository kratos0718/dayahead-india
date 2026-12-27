# Test rules, written before looking at any 2026 result

**Question.** Can a small model that learns the habits of eight weather models forecast tomorrow's highest and
lowest temperature at 24 Indian airports better than those models do, and better than a simple correction?

**What the forecast may use.** The forecast for day D is made on the evening of day D-1. It may use what the
weather models said 24 hours before each hour of day D, and airport measurements up to and including day D-2.
Day D-1 is not over yet, so its measurements are off limits.

**Data split, by time.**

- February 2024 to June 2025: training only.
- July to December 2025: for choosing between versions. I may look at this as often as I like.
- January to December 2026: the test. Run once, after the version is chosen.

In both later periods the model is refitted at the start of each month on everything measured before that month,
because that is how the live version works.

**Which days count.** Small airports close at night. A day's high counts if the airport reported in at least 6 of the
8 hours from 10:00 to 17:59, its low if it reported in at least 4 of the 6 hours from 03:00 to 08:59. Pune, Jodhpur
and Srinagar were on my first list and were replaced, before any result, because they reported almost nothing in the month I sampled.

**Compared with.**

1. Each of the eight weather models as it is.
2. The plain average of the available models.
3. The average, corrected by its mean error at that airport over the last 30 usable days. This is the one to beat,
   because anyone could build it in ten lines.
4. "Same as the last known day" (day D-2).

**Score.** Mean absolute error in °C over all airports and days, for the highest and the lowest temperature
separately. The gap to number 3 gets a 95% interval by resampling whole weeks, because neighbouring days and
airports are not independent. The 80% range is judged by how often the measurement falls inside it.

**What counts as success.** The interval for the gap to number 3 must exclude zero. If it doesn't, the README says
so in the first paragraph.

## The version I chose, on 2025 only

Boosted trees, one linear model for all airports and one linear model per airport, averaged. I tried six versions on
July to December 2025 (trees, trees with more inputs, each linear model, and two blends) on the nine airports
collected by then, and this blend had the smallest error for both the high and the low. The range asks the trees for
the 7% and 93% points instead of 10% and 90%, because the plain setting caught too few days in 2025.

# Two and three days ahead: rules written before collecting any of it

**Question.** Does the same model still help two and three days ahead?

**What the forecast may use.** The forecast made on the evening of day D-2 for day D may use what the weather models
said 48 hours before each hour of day D, and measurements up to day D-3. Three days ahead, that is 72 hours and
day D-4. Everything else is as above.

**The model.** Exactly the version chosen for one day ahead, with the same settings and the same 80% range. I choose
nothing new. If I want to change something after seeing the result, that needs a new test on days that haven't happened yet.

**Test.** January to 26 December 2026, run once, refitted every month, on the repaired measurements. The comparison to
beat is the same: the average of the models minus its error over the last 30 usable days, at the same distance.

**Success.** Judged separately for two and three days and for the high and the low. An interval that includes zero is
reported as "not clearly better".

**Hot days.** One day ahead, I already know of a hot day it missed badly. So for one, two and three days ahead I also
report the days when the comparison forecast says 40 °C or more: the average miss, and whether forecasts run too cool. The
days are picked by the forecast, not by what was measured, because picking days that turned out hot would make every
forecast look too cool.
