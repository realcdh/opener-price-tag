# Analysis design

Written on 2026-12-28, before the hypothesis tests were run. This is the English version of the analysis part of the Korean design file. It leaves out local file paths, notes on this project's own planning, instructions for building the page, and the note listing names of related work, which is in `README.md`. The Korean original isn't in the repository. Its hash is in `산출물/freeze.json`, and `README.md` explains the file name used there.

Rule for gaps: when a choice comes up that this design doesn't cover, take the simpler option and record what, why, and whether it was before or after the results. Hypotheses, sample and thresholds don't change after the results are seen.

## 0. Overview

- Question: at what opener, as a percent of the lifter's earlier best, does the risk of missing all three attempts (and so losing the total) outgrow the kilograms gained?
- User and decision: the opening weight for each lift that a powerlifter or coach hands in before the meet.
- Data: OpenPowerlifting IPF edition 2026-12-26 (a3d94123). Training 2012-01-01 to 2024-12-31, hold-out 2025-01-01 to 2026-12-20.
- Two main comparisons: prediction in the hold-out period (H1) and the three lifts of the same lifter on the same day (H2).
- Output: the risk (how many in 1,000), what is gained (change in final best), and one line or "no line".

Seen when the design was written: column names, missing values, duplicates, which lifters have history, the training-period distribution of the ratio and total event counts, the number of hold-out rows, and, from the survey stage, the three-miss rate pooled over all years and success rates by attempt number.

Not seen: three-miss rates by ratio band (training or hold-out), and the number of three-miss events in the hold-out period alone.

## 1. Setup

- Python 3.13, pandas 2.3.3, numpy 2.3.5, scipy 1.16.3, scikit-learn 1.7.2, statsmodels 0.14.5, pytest 8.4.2. One random seed, 20261228, split with `numpy.random.default_rng`.
- Steps: 00 download, 01 build, 02 train, 03 within-day comparison, 04 freeze, 05 hold-out, 06 sensitivity, 07 export.
- The download step checks the zip and CSV checksums, the row count (1,558,702), the column count (42) and the last meet date (2026-12-20). The address always serves the newest export, so on a mismatch it stops. `--allow-newer` cuts the export at 2026-12-20 and records `pinned: false`.

## 2. Sample (step 01)

Unit: one row per lift (squat, bench, deadlift) of one entry (lifter × meet), called a lift-row. Filters run in this order, and the count left after each goes to `flow.json`.

1. `Sanctioned == Yes`, equipment Raw or Single-ply, sex M or F, place not NS or DD. DQ and G stay in, because dropping DQ would drop the events.
2. Exact duplicates removed: same name, date, meet, federation, equipment, event, nine attempts and three bests. The same result is listed once per division.
3. History, built from all event types, within the same name and equipment:
   - `pb` = the largest successful best for that lift in the 730 days before the meet date. Same-day results are not used.
   - `pb_age` = days since that best; `gap` = days since the previous entry; `n_prior` = entries in the 730 days.
   - `last_open_missed` = whether the opener was missed the last time one was recorded for that lift (0 with a missing flag if there is no record).
   - `prior_bomb` = any lift missed three times in the 730 days.
4. Analysis entries: full three-lift meets from 2012-01-01 with at least one attempt recorded. Entries are not limited to those with all three openers on record, because after three missed squats the bench is often blank. That limit would cut raw training events from 10,139 to 8,852 and Single-ply events from 4,646 to 3,335.
5. Entries with the same name, date, meet, federation and equipment but different attempts are all removed.
6. A lift-row is valid when the opener is recorded, `pb` exists and 0.5 ≤ r ≤ 1.5.

Variables:

- Exposure `r` = opener weight / `pb`. "5 points" means r rises by 0.05.
- Event `bomb` = attempts one to three all missed. Rows with three misses and a total on record contradict themselves (238 in training) and are removed.
- Gain `g` = heaviest successful attempt / `pb`, missing when there was none.

Expected counts to check the build, after steps 2 and 4 and before steps 5 and 6 (stop if off by more than 0.5%):

| Period | Entries | Valid squat, bench, deadlift | Events squat, bench, deadlift |
|---|---|---|---|
| Training, Raw | 377,705 | 220,885 · 226,372 · 222,154 | 2,069 · 1,850 · 1,098 |
| Training, Single-ply | 69,858 | 44,824 · 46,619 · 44,472 | 1,609 · 1,333 · 292 |
| Hold-out, Raw (rows only) | 115,941 | 77,426 · 78,707 · 77,531 | not printed before step 05 |

Raw is the main analysis. Single-ply runs through the same code as a secondary one. Entries without history get no ratio and no answer. Their three-miss rate is reported next to that of entries with history (training period).

## 3. Prediction models and baselines (step 02, H1)

One logistic regression on the stacked lift-rows of the three lifts.

| Name | Inputs |
|---|---|
| B0 | Mean rate by lift × sex |
| B1 | B0 + history: log(1+n_prior), log(1+gap), log(1+pb_age), last_open_missed, prior_bomb, age (spline with 3 degrees of freedom + missing flag), log body weight (median if missing + flag) |
| B2 | B1 + the common rule of thumb: whether r > 0.91 |
| M | B1 + spline of r × lift. Restricted cubic spline, knots 0.80, 0.90, 0.97, 1.08 |
| C (reference) | HistGradientBoostingClassifier on B1 inputs + r, default settings, early stopping. Shows how much a flexible model could add. Not used in the page |

- No penalty (if the fit fails to converge: standardize and use L2 with C=100). No class weights or oversampling, because they distort probabilities. No year variable, because it would be extrapolated into the hold-out period.
- Within training: log loss from 5-fold cross-validation by lifter. Reported, not used to pick a model.
- Metrics: log loss per 1,000 lift-rows, Brier skill against B0, AUC, observed/expected ratio, calibration slope, and calibration by tenths of predicted risk.

## 4. Comparisons that address who chooses heavy openers (step 03, H2 and H3)

The risk of bias: lifters who open heavy differ to begin with (improving, confident, reckless, having a good day, facing a strict judge).

### 4-1. Main comparison: same lifter, same day, different lift (H2)

- Only entries with at least two valid lifts, some but not all of them missed three times, carry information (4,386 raw training entries). Lifter, form on the day, meet and judges cancel out.
- Conditional logit: η = β·(r/0.05) + two lift intercepts + γ1·last_open_missed + γ2·log(1+pb_age).
  - One lift missed: likelihood exp(η_k)/Σ exp(η_j), k being the missed lift.
  - Two of three missed: likelihood exp(−η_k)/Σ exp(−η_j), k being the lift that was not missed.
- Shape version: the spline f(r) from section 3 in place of β·r. One shared by all lifts is the main version, one per lift the secondary.
- Bias that remains: training that favored one lift, and entries where the bench is blank after a missed squat.

### 4-2. Second comparison: same lifter, last meet against this meet

- Lift-rows where the lift was not missed three times at the previous entry and both entries have r. D = r now − r then.
- Logistic: bomb ~ D/0.05 + lift × sex. The intercept takes up the career trend.
- No lifter fixed-effects logit: lifters open lower after a three-miss meet, which would inflate the risk.

### 4-3. Gain (H3)

- Within-day regression of g: g minus its entry mean on the r spline, lift intercepts and the two γ variables, least squares. Rows missed three times have no g and drop out.
- When the opener is the only success, g = r by construction. The share of lifts whose opener was the final best is reported by ratio band.

### 4-4. Drawing the line

For each lift and sex, a grid of r from 0.80 to 1.10 in steps of 0.01. A cell has `support: false` when fewer than 500 training lift-rows fall within r ± 0.01 or fewer than 10 events within r ± 0.05.

- Reference r0 = 0.95. p0 = mean risk from M at r0, averaged over that group's training covariates.
- p(r) = expit(logit p0 + f(r) − f(r0)), G(r) = h(r) − h(r0), with f and h the splines of 4-1 and 4-3.
- Share w = group median of the lift's pb over the sum of the three pbs.
- Expected total V(r) = (1 − p(r))·(1 + w·G(r)). Three misses mean a total of zero, as in the rules.
- Safe zone = the r values within 0.0025 of the highest V and connected to the maximum. The line U is the upper end. 0.25% is 1.25 kg on a 500 kg total, half of the smallest 2.5 kg step.
- A line is drawn only if U < 1.10, the 95% range of U is no wider than 0.10, and the cell has support. Otherwise `line: null`, and only the prices are shown.
- Price: extra three-miss lifts per 1,000 and the change in final best (%) when r goes from 0.95 to 1.00. Reported with or without a line.

### 4-5. After a missed opener (secondary)

- Sample: Raw, opener missed, second attempt taken. The weight can't go down, so the choice is same weight or heavier.
- Outcome: attempts two and three also missed. Logistic: heavier or not + B1 variables + r spline × lift, then the standardized risk difference (everyone given one choice, then the other).
- Described only as what happened to lifters who went heavier.

## 5. Uncertainty

- Cluster bootstrap by lifter with Poisson(1) weights: 1,000 draws for the within-day comparison, gain and U; 200 refits of M; 2,000 draws for hold-out metric differences with the models fixed.
- The same by meet (date + federation + meet name). The wider of the two is reported.
- 95% percentile ranges. If more than 20% of bootstrap samples give no line, `line: null`.
- H1 and H2 on Raw are the two main tests. Everything else gets a range only.

## 6. Negative controls

| Name | What it does | Pass | If it fails |
|---|---|---|---|
| N1 earlier lift | Among entries that made a squat, predict three missed benches (deadlifts) from M's inputs + the squat's r | Absolute log odds ratio of the squat's r per 5 points is at most 1/3 of the lift's own r | M's curve is described only as results of lifters who chose that way, and the line comes from 4-1 alone |
| N2 last meet | Add the last meet's r to 4-1 | Its absolute coefficient is at most 1/3 of the current r's | State that habits by lift remain and lower the 4-1 conclusion to an association |
| N3 shuffle | Shuffle r, centered by lift, within entries, 200 times | Absolute mean β < 0.02 | Code defect; stop until fixed |
| N4 planted effect | Plant an odds ratio of 1.20 on the real r and run 4-1 | Estimate between 1.15 and 1.25 | Same as N3 |

## 7. Pass and reject rules, written in advance

| Hypothesis | Pass (all needed) | Otherwise |
|---|---|---|
| H1: the ratio picks out three-miss lifts in the next period beyond history and the rule of thumb | Hold-out Raw: M's log loss below B2's with a 95% range of the difference that excludes 0; observed/expected 0.80 to 1.25; calibration slope 0.7 to 1.3 | Difference includes 0: rejected. Difference passes and only calibration fails: partial, and the page shows observed rates by band. No recalibration on the hold-out |
| H2: on the same day, the lift opened heavier is the one missed | Training Raw odds ratio per 5 points ≥ 1.10 with a lower 95% bound > 1.00; hold-out point estimate > 1.00; same sign in 4-2 | Rejected, and no advice about a line |
| H3: heavier openers raise the final best (no direction predicted) | The range is reported as it is | If it includes 0, the finding is that a heavier opener bought nothing |

If both H1 and H2 were rejected, the topic would be dropped. If the range of U held 0.91 and the H3 gain held 0, the conclusion would be that the rule of thumb is right. Thresholds are not changed to make a result look new.

## 8. Freeze and hold-out

1. Steps 01 to 03 use the training period only. No log prints hold-out event counts or rates.
2. Step 04 writes the sha256 of the training outputs, the code and the design, with a UTC time, to `산출물/freeze.json`, and stops if the file exists.
3. Step 05 stops if any file differs from the freeze. Each run adds a line to `holdout_log.jsonl`, and a second run needs a written reason. The history of a hold-out entry includes earlier hold-out meets, since that is known before the meet.
4. The page uses the model fitted through 2024. It is not refitted with the hold-out.
5. Reported on the hold-out: all metrics of section 3, the 4-1 and 4-2 estimates, and three-miss rates and mean g by band.

Sensitivity (step 06, training period; odds ratio per 5 points and U): best from 365 days, from any time, no older than 180 days; event widened to "no successful attempt"; bench and deadlift only; 2022–2024 only; without USAPL; Single-ply; and only entries with all three openers recorded.

## 9. Outputs

`산출물/app/` holds six JSON files: `meta`, `curves`, `holdout`, `rescue`, `sensitivity` and `flow`. No rows, lifter names or meet names. Values for cells with fewer than 200 lift-rows are null. In `curves.json`, `p` is the group's mean risk from M; `line`, `price_95_to_100`, `gain` and `v` come from the same-day comparison.

## 10. Run time

Limits: 45 minutes for the whole run, 15 minutes per step.

---

# Choices the design didn't cover

English version of `산출물/deviations.md`. "Rehearsal" is the run on every eighth lifter of 2012–2024 with the stand-in split 2012–2022 / 2023–2024.

## Before the real results

| What | Why | When |
|---|---|---|
| `pb_age`: ties in the best go to the latest date. `gap` and `n_prior` are computed after grouping by day, window 0 < days ≤ 730 | No tie rule in the design | Before results |
| `last_open_missed` uses the latest record with no 730-day limit. In the same-day comparison, missing counts as 0 with no missing flag | Wording of the design and the variable list in 4-1 | Before results |
| Step 5 of section 2: rows with identical attempts keep one copy (5 cases) | Avoids counting one entry twice | Before results |
| Age spline knots at the 5th, 35th, 65th and 95th training percentiles; median body weight from training | The design sets only the degrees of freedom | Before results |
| Logistic and conditional logit fitted with a numpy Newton method (backtracking line search, 200 iterations) | Bootstrap weights and speed. A test checks it against statsmodels | Iteration limit and line search added during the rehearsal |
| L2 with C=100 (lift × sex intercepts excluded) only when the fit fails to converge, with a warning | The fallback in section 3 | Used in the rehearsal's 2022–2024 sensitivity subsample |
| Corrected the share of lifts whose opener was the final best (it compared with grid values; now heaviest success = opener weight) | Code defect | During the rehearsal |
| N1 uses linear terms for both the lift's own r and the squat's r, fits bench and deadlift separately, and both must be at most 1/3 | Same scale for the per-5-point comparison | Before results |
| "Previous entry" in 4-2 = last analysis entry on an earlier date, same lifter and equipment; dropped if that lift has no r. N2 keeps rows where the previous lift was missed | Not defined in the design | Before results |
| H2's "same sign in 4-2" requires an odds ratio above 1 in both training and hold-out | The stricter reading | Before results |
| Line: `edge` (no line) when the zone stops at a cell without support, `flat` when it reaches 1.10, `wide` when the range exceeds 0.10 or more than 20% of samples give no line | Keeps the end of the data from being read as a line | Before results |
| The bootstrap of the line cycles through the 200 refits of M for p0 and holds w at its point estimate | M is refitted 200 times | Before results |
| 1,000 draws for the 4-2 range, 200 for the analysis after a missed opener | Not given in the design | Before results |
| In step 06 the line is a point estimate without the range condition. The 365-day and any-time versions change only pb, pb_age and r | Not in the design | Before results |
| `bands` in `holdout.json` are 0.05 wide, with `line_split` separate where a line exists. Counts in `meta` are Raw | Follows the example schema | Before results |
| No PNG files | None in the list of outputs, and no plotting package among the fixed ones | Before results |

## After the results (no change to code, models or thresholds)

| What | Why |
|---|---|
| Step 02 took 1,002 seconds, over the 15-minute step limit. The whole run, about 33 minutes, was within 45. The 200 refits stayed | Other jobs were running on the same machine. The step had finished, so it was not rerun |
| After a missed opener: 25,707 same weight and 16,970 heavier, against 25,905 and 17,056 noted in the design (under 1% apart). None went lighter | The design didn't state the filter behind its numbers. The analysis uses valid lift-rows |
| Same-day comparison, Raw training: 4,302 entries, against 4,386 in the design | Same valid lift-row conditions |
| Four checks added, all on the published aggregates in `checks/check_results.py`: the line when only part of the gain is real; the full-model curve against the same-day curve on the 2025–26 bands; single-ply bench press by band, model against 2025–26; the kilogram column against 2025–26 band means | They show how far the line depends on the gain, which curve sits closer, and where the counts run low |
| The page's table of nearby weights now shows `gain` as kilograms against the planned opener, from half to all of it. The earlier page showed only the risk | A lifter weighing the risk needs to see what came with it. The page still gives no recommended weight |
| The page now prints the 2025–26 rate and range for the opener's 5-point band under the model's number, next to the model's own average for that band | A model value for one weight and a rate for a band are different things. Both are shown so the gap can be seen, such as 9.6 against 8.2 per 1,000 for men's raw squats at 95–100% |
| The page now takes the most risk a lifter would accept and returns the heaviest 2.5 kg step from 80% to 110% of best at or under it | The lifter sets the limit. The page turns it into a weight and has no limit of its own to recommend |
| For raw lifts the page now shows the line if all, half or none of the gain is real | The planned line assumes all of it, and the raw answer changes with that share |
| Lifters with no result in the previous two years now get the 2012–2024 group rate, from `flow.json` | They are outside the model, and raw lifters without a recent best missed three times more often (12.1 against 7.4 per 1,000) |
| The page's main count now has one decimal place. The dots are still whole lifters | The table and the main count showed the same value as 10.5 and 10 |
| The line with none of the gain is now shown as the line for a lifter who only needs a total. The half and full cases are shown as the lines for a lifter who needs the kilograms | With no gain the expected total falls only through the risk of losing it. The arithmetic is the same as before, and the reading was added after the results |
| Lines are now written as a percentage of best everywhere. A weight next to a line is the heaviest 2.5 kg step at or under it, such as 182.5 kg for 92% of 200 kg | The page used to show that weight's own share (91.3%) as if it were the line. The calculation is the same |
| The page's check section now opens with three checks and folds the rest under a line that states the weaker link between meets (1.08) | The section was long, and the weaker result has to stay visible |
