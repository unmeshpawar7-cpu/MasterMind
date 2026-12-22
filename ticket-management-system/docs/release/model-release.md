# Model release: champion and challenger

Run:  uv run python tools/ct_pipeline.py

- Champion (production): version 1, accuracy on the latest labelled week: 0.68
- Challenger: version 2, trained on: weeks 2-3, accuracy on the same week: 0.76
- Shadow on the weeks without labels: agreement 0.90, positive rate champion 0.77, challenger 0.68
- Decision (promote, review or keep): promote
- Why: the challenger is better by more than 2 points on week 4, which neither model was trained on, and in shadow it agrees with the champion on most new requests, so its behaviour changes only where the data changed
- How we roll the model back: promote version 1 again in the registry (Registry().promote("risk", 1)); the API loads the production version
