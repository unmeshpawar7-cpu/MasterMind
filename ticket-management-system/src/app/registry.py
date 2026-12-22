"""A small model registry (Module 29): every model version, its file, its checksum, its metrics and its stage.

models/registry.json is the index; each version's model is a JSON file next to it (models/<name>-v<N>.json).
Stages: "staging" (a challenger), "production" (the champion: exactly one), "archived".
Rolling back a model is promoting the previous version again. In the cloud: MLflow, SageMaker Model Registry,
Azure ML or Vertex AI Model Registry do this job.
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


class Registry:
    def __init__(self, folder: str | Path = "models"):
        self.folder = Path(folder)
        self.index = self.folder / "registry.json"

    def _load(self) -> dict:
        return json.loads(self.index.read_text()) if self.index.exists() else {"models": {}}

    def _save(self, data: dict) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self.index.write_text(json.dumps(data, indent=2) + "\n")

    def versions(self, name: str) -> list[dict]:
        return self._load()["models"].get(name, [])

    def register(self, name: str, model: dict, metrics: dict, data: str, stage: str = "staging") -> int:
        """Save a new version (as a challenger, unless stage says otherwise) and return its number."""
        index = self._load()
        entries = index["models"].setdefault(name, [])
        version = len(entries) + 1
        text = json.dumps(model, indent=2, sort_keys=True)
        file = f"{name}-v{version}.json"
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / file).write_text(text + "\n")
        entries.append({"version": version, "stage": stage, "file": file,
                        "sha256": hashlib.sha256(text.encode()).hexdigest(), "metrics": metrics, "data": data,
                        "created": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        self._save(index)
        return version

    def get(self, name: str, stage: str = "production") -> tuple[dict, dict]:
        """(entry, model) of the version in that stage; refuses a file whose checksum changed."""
        entry = next((e for e in self.versions(name) if e["stage"] == stage), None)
        if entry is None:
            raise LookupError(f"no {stage} version of {name}")
        text = (self.folder / entry["file"]).read_text().rstrip("\n")
        if hashlib.sha256(text.encode()).hexdigest() != entry["sha256"]:
            raise ValueError(f"{entry['file']} was changed after it was registered")
        return entry, json.loads(text)

    def promote(self, name: str, version: int) -> None:
        """Make version the production model; the old production version is archived."""
        index = self._load()
        entries = index["models"].get(name, [])
        target = next((e for e in entries if e["version"] == version), None)
        if target is None:
            raise LookupError(f"{name} has no version {version}")
        for e in entries:
            if e["stage"] == "production" and e is not target:
                e["stage"] = "archived"
        target["stage"] = "production"
        target["promoted"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self._save(index)
