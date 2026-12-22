# Model monitoring

The squad's model, weeks 1–6 after release. Run:  uv run python tools/drift_report.py

## What the report shows

- Feature that drifted: estimate_hours
- First week it drifted (a number): 3
- Prediction drift, from which week (a number, or "none"): 3
- Accuracy fell (decay), from which week (a number, or "none"): 3
- Why weeks 5 and 6 have no accuracy: their outcomes (labels) are not known yet; labels arrive about two weeks late, so prediction drift is the early warning

## Our monitoring plan

| What we check | How often | Threshold | Who is told | What they do |
| --- | --- | --- | --- | --- |
| Feature drift (PSI per feature) | Every week, on the week's prediction log | WATCH at 0.1, ALERT at 0.25 | The squad's on-call, by ticket | Find what changed in the data (a new source, a new kind of customer) |
| Prediction drift (PSI of the score) | Every week | WATCH at 0.1, ALERT at 0.25 | On-call, by ticket | Compare with feature drift; check the share of positive predictions |
| Accuracy on labelled weeks | Every week, once labels arrive | Below the release accuracy by 5 points or more | Model owner | Retrain on recent data through the training pipeline; release as challenger |

## Decision for week 6

- Retrain: estimate_hours has stayed shifted since week 3, the scores moved with it, and accuracy fell in weeks 3 and 4. Retrain on data that includes weeks 3–6 once their labels are in, compare with the current model on the latest labelled weeks, and release only if it is better.
