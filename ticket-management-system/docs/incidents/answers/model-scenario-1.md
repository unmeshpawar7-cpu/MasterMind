# Model incident notes: example (scenario 1)

Started (UTC): 09:30. Week 7's drift report alerts. Run: uv run python tools/drift_incident.py report

- Signal that fired (feature drift, prediction drift, or both): both
- Feature that changed: estimate_hours
- Data bug or real drift (bug or drift): bug
- Action (fix-pipeline, retrain, rollback-model, or none): fix-pipeline
- Evidence (numbers from the report): estimate_hours is 0 in 100% of rows (mean was above 0 in week 6); its PSI is far above 0.25; positive predictions fell to 0%
- Who you tell, and what you tell them: the data pipeline owner: the feature arrives empty since week 7; the model's users: do not trust this week's predictions; we do not retrain on broken data
