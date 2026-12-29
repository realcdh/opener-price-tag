# Opener Price Tag

In a powerlifting meet you get three tries at each lift. Miss all three on one lift and the whole meet total is gone. Before the meet, every lifter has to name an opening weight. This tool shows what that choice cost past lifters: pick a sex, equipment, lift, recent best and planned opener, and it shows how many lifters out of 1,000 the model expects to miss all three attempts, what happened in that band in 2025–26, and how the final lift tended to change at nearby weights. Type the most risk you would accept and it returns the heaviest opener at or under it.

- App: https://realcdh.github.io/opener-price-tag/web/
- Offline: open `web/index.html` in a browser. No install, server or network needed.

## Results

"Percent of best" means the opener divided by the lifter's own best at meets in the previous 730 days, same equipment. The model was fitted on 2012–2024 meets and scored once on meets from 2025-01-01 to 2026-12-20.

Raw lifts in 2025–26:

| Opener, percent of best | Missed all three, per 1,000 | Lifts |
|---|---|---|
| 80–85 | 2.6 | 8,445 |
| 85–90 | 3.0 | 31,583 |
| 90–95 | 4.2 | 88,805 |
| 95–100 | 7.4 | 54,910 |
| 100–105 | 13.0 | 30,702 |
| 105–110 | 18.8 | 7,614 |

| Question | 2025–26 result, raw lifts |
|---|---|
| Does the exact percentage predict better than history plus a 91%-of-best cut-off (my version of the rule of thumb)? | Yes. Log loss per 1,000 lifts 39.42 against 40.10, difference −0.68, 95% range −0.89 to −0.50. AUC 0.69 against 0.65 |
| Do the predicted totals match? | 1.05 misses seen for each one predicted, calibration slope 0.89. In the lowest-risk tenth, 2.2 per 1,000 against a predicted 1.2 |
| Within one lifter on one day, is the heavier opener the one that gets missed? | Odds ratio 1.63 per 5 percentage points of best, 10 kg for a 200 kg squat (1.50 to 1.78), 1,405 entries. In 2012–2024: 1.64 (1.57 to 1.73), 4,302 entries |
| Across two meets, does a heavier opener than last time go with more misses? | Yes, but much less. Odds ratio 1.08 per 5 points (1.03 to 1.13), 938 three-miss lifts. In 2012–2024: 1.13 (1.10 to 1.16) |
| What does a heavier opener buy? | In 2012–2024, the final best on that lift was 4.2% of the earlier best higher per 5 points (4.20 to 4.24). Lifts missed three times are left out |

If you lift raw, open above 91–95% of your best only when you need the extra kilograms. The table gives the line for each group. A line here means the heaviest opener before the expected meet total drops more than 0.25% below its peak. It's always a whole percentage of best. Where the page adds a weight, that's the heaviest 2.5 kg step at or under the line, so 92% of a 200 kg squat (184 kg) shows as 182.5 kg.

| Raw group | You only need a total | You need the kilograms, and the opener adds half of the 4.2% | You need the kilograms, and the opener adds all of it |
|---|---|---|---|
| Women's squat | 91% | 99% | no line up to 110% |
| Women's bench press | 93% | 98% | no line up to 110% |
| Women's deadlift | 95% | no line up to 110% | no line up to 110% |
| Men's squat | 92% | no line up to 110% | no line up to 110% |
| Men's bench press | 92% | 99% | no line up to 110% |
| Men's deadlift | 93% | no line up to 110% | no line up to 110% |

The record can't settle how much of the 4.2% the heavier opener itself adds, so there are two columns for lifters who need the kilograms. Single-ply squat and bench press get a line at 93–94% even if the opener adds all of it. The total-only and half columns were worked out after the results were known.

Single-ply lifts in 2025–26 (14,727 lifts, 356 missed three times):

| Lift | At or below the line, per 1,000 | Above the line, per 1,000 |
|---|---|---|
| Women's squat | 14.7 | 39.3 |
| Women's bench press | 19.7 | 45.6 |
| Men's squat | 14.1 | 38.5 |
| Men's bench press | 14.5 | 57.4 |

Single-ply AUC was 0.75 against 0.72, and the same-day odds ratio was 1.39 (1.19 to 1.79). The change since the last meet showed no clear link: 1.03 (0.96 to 1.09). Counts for the bench shirt ran low. At 95–100% of best the model expected 29 (women) and 37 (men) per 1,000, and 64 and 58 happened.

## Folders

Folder names are in Korean because the pipeline checks file hashes against them.

| Path | English | Contents |
|---|---|---|
| `web/` | app | Static page, no libraries |
| `checks/` | checks | Tests for the page and the numbers quoted here |
| `코드/` | code | Pipeline, steps 00 to 07, and tests |
| `산출물/` | outputs | Results as JSON, freeze record, hold-out log, deviations |
| `산출물/app/` | outputs for the app | The six files behind `web/data.js` |
| `원자료/` | raw data | Created by the download step, not in the repository |
| `DESIGN_EN.md` | design | English version of the analysis design |

`산출물/freeze.json` and `코드/04_freeze.py` mention `설계.md`, the Korean original of `DESIGN_EN.md`. It isn't in the repository, and I left the name there because the freeze record holds that file's hash and the script's. `DESIGN_EN.md` leaves out the original's notes on this project's own planning and local file paths.

## Run

Check the published numbers without the raw data:

```
python3 checks/check_results.py
```

Check the page's calculations and the numbers in its text (needs Node.js, no packages):

```
node checks/check_app.mjs
```

The tests in `코드/tests` are part of the refit. One of them looks for names from the raw export in the outputs, so it stops with a missing-file error until the download step has run.

Refit everything (Python 3.13, about 33 minutes on my machine):

```
pip install -r 코드/requirements.txt
cp DESIGN_EN.md 설계.md
rm 산출물/freeze.json 산출물/holdout_log.jsonl
sh 코드/run_all.sh
```

The second and third lines are needed because the freeze step hashes the design file and refuses to overwrite an earlier freeze. The download address always serves the newest export. When its checksum differs from the one in `DATA_NOTICE.md`, `run_all.sh` stops at the download step. To go on with a newer export, cut at 2026-12-20, run the steps one by one:

```
cd 코드
python3 00_download.py --allow-newer
python3 01_build.py
python3 02_train.py
python3 03_within.py
python3 04_freeze.py
python3 05_holdout.py
python3 06_sensitivity.py
python3 07_export.py
```

Numbers can then shift a little, because old results get corrected in later exports. I ran `run_all.sh` on the pinned export with the Korean design file. I also ran both checks from a clean copy of the public files. I have not run the two refit lists above from a clean copy.

## What I had seen, and when

Before the design was fixed:

- I had seen column names, missing values, duplicates, which lifters have history, the 2012–2024 distribution of opener percentages and event totals, and the number of 2025–26 rows.
- While choosing the topic, I had also seen the three-miss rate pooled over all years, 2025–26 included, and success rates by attempt number.
- I had not seen three-miss rates by opener percentage in either period, or the number of three-miss lifts in 2025–26 alone.

While building the code:

- I rehearsed on every eighth lifter from 2012–2024 with a stand-in split (2012–2022 against 2023–2024). It printed model and same-day numbers for that subsample.
- I then changed the code in three places: a higher iteration limit in the model fitter, a line search in the same fitter, and a corrected count of how often the opener ended up as the final best. Models, hypotheses and pass marks stayed the same.

After the freeze at 2026-12-28 13:19:57 UTC:

- `05_holdout.py` scored 2025–26 once. It refuses to run if the code, design or fitted values differ from `산출물/freeze.json`, and it adds a line to `산출물/holdout_log.jsonl` each time it runs.

After seeing the results, I added four checks. None changed the model or the pass marks. `checks/check_results.py` recomputes them from `산출물/app/`.

1. If only half of the gain from a heavier opener is real, where does the line fall? For raw lifts, see the table under Results. Single-ply squat and bench press move down to 91–92%. With no gain at all, every group gets a line: 91–95% raw and 86–93% single-ply. The expected total then falls only because the total can be lost, so I read this line as the one for a lifter who only needs a total. The gain could be too steep because the opener and the final lift are both divided by the same earlier best.
2. Which risk curve should the page show? The fitted model was off by 1.19 per 1,000 on average across the raw 2025–26 bands, the same-day curve by 1.50 (bands weighted by number of lifts). The page shows the fitted model, with the 2025–26 rate for the same band under it. For men's raw squats at 95–100% of best the model averages 9.6 per 1,000 and 8.2 happened (6.2 to 10.0, 12,404 lifts).
3. Do the single-ply counts match band by band? Less well than raw: off by 8.43 per 1,000 on average. The bench shirt is the weak spot, with more misses than predicted in every band from 85% to 100% of best, for men and women. The table below has the figures.
4. Can the page show kilograms next to the risk? Its table now gives the change in final lift against the planned opener, counting half to all of the 2012–2024 same-day gain. In 2025–26, final lifts rose by 3.8% of best from one 5-point band to the next in raw meets and 3.7% in single-ply. The curves say 3.6% and 3.5%. This compares different lifters, so it checks the size and not the cause.

Single-ply bench press in 2025–26, missed three times per 1,000:

| Opener, percent of best | Women: predicted, happened (95% range) | Men: predicted, happened (95% range) |
|---|---|---|
| 85–90 | 6.8, 22.0 (8.1 to 40.2) | 8.6, 14.5 (4.8 to 28.6) |
| 90–95 | 13.2, 30.7 (17.2 to 48.9) | 17.3, 25.9 (15.1 to 37.4) |
| 95–100 | 29.4, 64.4 (36.0 to 92.2) | 37.2, 57.6 (39.4 to 74.8) |
| 100–105 | 44.0, 40.8 (15.1 to 74.7) | 58.2, 69.4 (46.1 to 96.8) |

Lifters with no meet in the previous two years are outside the model. The page gives them the 2012–2024 group rate instead: 12.1 per 1,000 raw lifts missed three times, against 7.4 for lifters with a recent best (single-ply 23.8 and 23.4).

`산출물/deviations.md` lists every choice the design didn't cover. `DESIGN_EN.md` has it in English.

## What the numbers cover

- IPF-edition meets, full three-lift entries, lifters with a result in the previous two years, openers from 80% to 110% of best. The page gives no answer outside that range or where past cases are too few.
- Values are averages for a group. Many lifters appear in both periods, so 2025–26 is a test on later meets, not on new people. Lifters are matched by the name in the export and by equipment.
- The same-day comparison removes whatever a lifter's three lifts share that day. Training that favored one lift stays in it, and so do entries where the later lifts are blank after a missed squat.
- The numbers for "after a missed opener" (`산출물/app/rescue.json`) describe lifters who repeated or raised the weight. The record doesn't say why an opener was missed.

## Related work I found

| Name | What it does | What this project measures instead |
|---|---|---|
| [StrengthLog attempt calculator](https://www.strengthlog.com/powerlifting-competition-attempt-calculator/) | Takes a target third attempt and returns 91%, 96% and 100% of it | Opener against an earlier meet best, with the share who missed all three. The page gives no such share |
| [FitnessVolt Attempt Optimizer](https://fitnessvolt.com/powerlifting/attempt-optimizer/) | Gives opener ranges: successful squat openers average 91.7% of best, missed ones 94.7%, "Danger zone starts at 94.7%" | The page doesn't say whether "best" is from that day or earlier. It shows no three-miss probability, range or later-period check |
| [Darragh et al. 2025](https://doras.dcu.ie/31743/1/Darraghetal_2025_PredictingPowerliftingSuccess.pdf) | Jump size and success of second and third attempts, 93,333 lifters | Their sample keeps entries with a successful opener and all nine attempts, so three misses are outside it |
| [Howells et al. 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC9206735) | Squat opener weight and winning | They compare with competitors, not with the lifter's earlier best |
| [Nishihata and Otani](https://arxiv.org/abs/2409.13333) | Rank pressure and weight choice in bench-only meets | A study of rank pressure, not an opener tool |

## Data and license

This page uses data from the OpenPowerlifting project, https://www.openpowerlifting.org. You may download a copy of the data at https://gitlab.com/openpowerlifting/opl-data.

The data is in the public domain. Details and checksums are in `DATA_NOTICE.md`. Code: MIT, see `LICENSE`.
