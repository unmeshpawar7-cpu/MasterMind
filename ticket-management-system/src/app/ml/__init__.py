"""Machine learning for the app (Module 18 onwards)."""
import os

os.environ.setdefault("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")   # runs are kept in a local file; no server needed
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")             # MLflow 3 sends usage data unless told not to
os.environ.setdefault("MLFLOW_LOGGING_LEVEL", "WARNING")              # hide MLflow's INFO lines
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")                       # no "load this skill" hint on import
