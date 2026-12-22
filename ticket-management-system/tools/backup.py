"""Backup and restore drill for the staging database (Module 29).

  uv run python tools/backup.py backup              pg_dump the staging database to backups/<time>.dump
  uv run python tools/backup.py restore FILE        restore FILE into a second database, app_restore
  uv run python tools/backup.py verify              compare every table's rows and checksum: app vs app_restore
  uv run python tools/backup.py drill               all three, timed (the time is your measured RTO)
  uv run python tools/backup.py recover TABLE FILE  put back the rows of TABLE that are missing now (Module 30)
Needs the staging stack running (tools/release.py up, or docker compose ... up -d --wait).
In the cloud, the managed database takes automatic backups and point-in-time recovery; you still practise
restoring into a new database and checking it.
"""
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from app.recovery import compare  # noqa: E402

COMPOSE = ["docker", "compose", "-f", "compose.yaml", "-f", "compose.staging.yaml"]
AUTH = 'export PGPASSWORD="$(cat /run/secrets/db_owner_password)";'


def in_db(command: str, stdin: bytes | None = None, binary: bool = False):
    r = subprocess.run(COMPOSE + ["exec", "-T", "db", "sh", "-c", f"{AUTH} {command}"], input=stdin if stdin is not None else b"", capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode().strip()[-300:])
    return r.stdout if binary else r.stdout.decode()


def sql(db: str, query: str) -> str:
    return in_db(f"psql -h localhost -U app -d {db} -tA -F '|' -c \"{query}\"")


def backup() -> Path:
    Path("backups").mkdir(exist_ok=True)
    file = Path("backups") / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".dump")
    file.write_bytes(in_db("pg_dump -h localhost -U app -d app -Fc", binary=True))
    print(f"backup: {file} ({file.stat().st_size:,} bytes)")
    return file


def restore(file: Path) -> None:
    in_db("dropdb -h localhost -U app --if-exists app_restore && createdb -h localhost -U app app_restore")
    in_db("pg_restore -h localhost -U app -d app_restore --no-owner --no-privileges", stdin=Path(file).read_bytes())
    print(f"restore: {file} -> app_restore")


def fingerprint(db: str) -> dict[str, tuple[int, str]]:
    tables = sql(db, "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1").split()
    out = {}
    for t in tables:
        n, md5 = sql(db, f"SELECT count(*), md5(coalesce(string_agg(r::text, '|' ORDER BY r::text), '')) FROM {t} r").strip().split("|")
        out[t] = (int(n), md5)
    return out


def verify() -> bool:
    source, restored = fingerprint("app"), fingerprint("app_restore")
    for t, (n, md5) in sorted(source.items()):
        print(f"  {t:<24} {n:>6} rows  {md5[:12]}")
    problems = compare(source, restored)
    print("verify: " + ("OK, every table matches" if not problems else "FAILED: " + "; ".join(problems)))
    return not problems


def count(db: str, table: str) -> int:
    return int(sql(db, f"SELECT count(*) FROM {table}").strip())


def recover(table: str, file: Path) -> None:
    """Restore FILE into app_restore, then copy back only the rows of TABLE that are missing in app."""
    if not table.replace("_", "").isalnum():
        raise ValueError(f"not a table name: {table}")
    before = count("app", table)
    restore(file)
    in_db(f"pg_dump -h localhost -U app -d app_restore --data-only --inserts --on-conflict-do-nothing -t {table} "
          f"| psql -h localhost -U app -d app -q -v ON_ERROR_STOP=1")
    print(f"recover: {table} had {before} rows, now {count('app', table)} (backup had {count('app_restore', table)})")


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "drill"
    if cmd == "backup":
        backup()
    elif cmd == "restore":
        restore(Path(sys.argv[2]))
    elif cmd == "verify":
        return 0 if verify() else 1
    elif cmd == "recover":
        recover(sys.argv[2], Path(sys.argv[3]))
    elif cmd == "drill":
        start = time.time()
        file = backup()
        restore(file)
        good = verify()
        print(f"drill: {'passed' if good else 'FAILED'}; backup + restore + verify took {time.time() - start:.1f} s (measured RTO)")
        return 0 if good else 1
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
