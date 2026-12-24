"""Pipeline monitoring for admins: runs, rejected rows, the sources that can be run, and starting or resuming a run."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.engine import Engine

from app.api.errors import AppError, not_found
from app.config import get_settings
from app.etl import runner, stages, store
from app.sources import file_checksum

# Only files in these places can be started from the API, so a request can never name an arbitrary path.
SOURCE_FOLDERS = ("data/inbox", "data/landing", "data/raw", "data/api")
SOURCE_FILES = ("data/tickets.csv", "data/tickets.json")
SOURCE_SUFFIXES = (".csv", ".json")


def available_files() -> list[Path]:
    found = [Path(f) for f in SOURCE_FILES if Path(f).is_file()]
    for folder in SOURCE_FOLDERS:
        if Path(folder).is_dir():
            found += [p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in SOURCE_SUFFIXES]
    return sorted(found)


class PipelineService:
    def __init__(self, engine: Engine):
        self.engine = engine

    def runs(self, *, status: str | None, limit: int, offset: int) -> tuple[list[dict], int]:
        with self.engine.connect() as conn:
            return store.list_runs(conn, status=status, limit=limit, offset=offset)

    def run(self, run_id: int) -> dict:
        with self.engine.connect() as conn:
            record = store.get_run(conn, run_id)
        if record is None:
            raise not_found(f"Run {run_id}")
        return record

    def rejections(self, run_id: int, *, kind: str | None, limit: int, offset: int) -> tuple[list[dict], int]:
        self.run(run_id)
        with self.engine.connect() as conn:
            return store.list_rejections(conn, run_id, kind=kind, limit=limit, offset=offset)

    def summary(self) -> dict:
        minutes = get_settings()["pipeline_stale_minutes"]
        with self.engine.connect() as conn:
            return store.summary(conn, stale_after=timedelta(minutes=minutes))

    def sources(self) -> list[dict]:
        with self.engine.connect() as conn:
            loaded = store.loaded_checksums(conn)
        out = []
        for path in available_files():
            info = path.stat()
            out.append({"path": path.as_posix(), "kind": stages.detect_kind(path), "size_bytes": info.st_size,
                        "modified_at": datetime.fromtimestamp(info.st_mtime, timezone.utc),
                        "loaded_by_run": loaded.get(file_checksum(path))})
        return out

    def start(self, user: dict, source: str, *, strict: bool, force: bool) -> dict:
        if source not in {p.as_posix() for p in available_files()}:
            raise AppError(400, "Pick a source listed by GET /api/v2/pipeline/sources")
        return runner.start_run(source, self.engine, strict=strict, force=force, triggered_by=user["user_id"])

    def resume(self, run_id: int) -> dict:
        self.run(run_id)
        try:
            return runner.resume_run(run_id, self.engine,
                                     quiet_for=timedelta(minutes=get_settings()["pipeline_stale_minutes"]))
        except ValueError as err:
            raise AppError(409, str(err)) from None
