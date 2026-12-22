"""Experiment tracking with MLflow (Module 18): every training run leaves a record you can compare later."""
import mlflow

EXPERIMENT = "ticket-breached_sla"


def log_run(name: str, params: dict, metrics: dict, tags: dict | None = None) -> str:
    """One MLflow run: its parameters, its metrics and a few tags. Returns the run ID."""
    mlflow.set_experiment(EXPERIMENT)
    # TODO 4: with mlflow.start_run(run_name=name) as run:
    #     mlflow.log_params(params); mlflow.log_metrics(metrics); mlflow.set_tags(tags or {})
    #     return run.info.run_id
    with mlflow.start_run(run_name=name) as run:
        mlflow.log_params(params)
        mlflow.log_metrics(metrics)
        mlflow.set_tags(tags or {})
        return run.info.run_id
