# Model incident notes: example (scenario 2)

Started (UTC): 09:30. Week 7's drift report alerts. Run: uv run python tools/drift_incident.py report

- Signal that fired (feature drift, prediction drift, or both): both
- Feature that changed: age_days
- Data bug or real drift (bug or drift): drift
- Action (fix-pipeline, retrain, rollback-model, or none): retrain
- Evidence (numbers from the report): age_days's PSI is far above 0.25 and its mean rose; no zeros or empty values; the share of positive predictions fell sharply
- Who you tell, and what you tell them: the model owner: real drift in age_days; start the CT pipeline with the newest weeks once labels arrive, and compare before promoting; the business: predictions may be less reliable until then
