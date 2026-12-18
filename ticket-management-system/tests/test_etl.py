"""The ticket pipeline (app.etl): stages, the run record, idempotent reruns, retries, recovery and reconciliation."""
import json
import threading
import time

import pandas as pd
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import OperationalError

from app.etl import runner, stages, store
from app.schema import ticket_activity, tickets

HEADER = "ticket_id,customer,estimate_hours,opened_on,status,exported_at"
STAMP = "2026-12-15T08:00:00"


@pytest.fixture(autouse=True)
def stage_root(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "STAGE_ROOT", tmp_path / "stage")


def write(folder, name, lines, header=HEADER):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text("\n".join([header, *lines]) + "\n", encoding="utf-8")
    return path


def ticket(engine, ticket_id):
    with engine.connect() as conn:
        return store.current_tickets(conn, [ticket_id]).get(ticket_id)


def set_ticket(engine, ticket_id, **values):
    with engine.begin() as conn:
        conn.execute(update(tickets).where(tickets.c.ticket_id == ticket_id).values(**values))


def rejected(engine, run_id):
    with engine.connect() as conn:
        return store.list_rejections(conn, run_id, limit=200)[0]


def count(engine, table, *where):
    with engine.connect() as conn:
        return conn.execute(select(func.count()).select_from(table).where(*where)).scalar_one()


def test_a_feed_inserts_updates_and_writes_the_history(engine, tmp_path):
    set_ticket(engine, "T-101", status="new", estimate_hours=2)
    known = ticket(engine, "T-101")["customer"]
    source = write(tmp_path, "feed.csv", [
        f"T-900, {known.upper()}  PVT LTD ,3,2026-12-01,new,{STAMP}",     # same customer, other spelling
        f"T-101,{known},9.5,{ticket(engine, 'T-101')['opened_on']},in_progress,{STAMP}"])
    run = runner.start_run(source, engine)
    assert (run["status"], run["inserted"], run["updated"], run["unchanged"]) == ("succeeded", 1, 1, 0)
    assert run["completed_stages"] == list(runner.STAGES) and run["source_kind"] == "csv"
    assert ticket(engine, "T-900")["customer"] == known
    assert ticket(engine, "T-101")["status"] == "in_progress"
    with engine.connect() as conn:
        history = conn.execute(select(ticket_activity.c.ticket_id, ticket_activity.c.actor_id, ticket_activity.c.action,
                                      ticket_activity.c.field, ticket_activity.c.old_value, ticket_activity.c.new_value)
                               .where(ticket_activity.c.ticket_id.in_(["T-900", "T-101"]),
                                      ticket_activity.c.actor_id.is_(None))).all()
    assert ("T-900", None, "imported", None, None, f"run {run['run_id']}") in history
    assert ("T-101", None, "status_changed", "status", "new", "in_progress") in history
    assert ("T-101", None, "updated", "estimate_hours", "2.0", "9.5") in history
    assert run["metrics"]["reconciliation"] == {"checked": 2, "matched": 2, "mismatches": []}


def test_json_and_api_extracts_are_read_and_the_newest_version_wins(engine, tmp_path):
    feed = tmp_path / "tickets.json"
    feed.write_text(json.dumps([{"ticket_id": "T-901", "customer": "Json Co", "estimate_hours": "1",
                                 "opened_on": "2026-12-02", "status": "new"}]), encoding="utf-8")
    assert runner.start_run(feed, engine)["source_kind"] == "json"
    assert ticket(engine, "T-901")["customer"] == "Json Co"

    api = write(tmp_path / "landing", "tickets_api.csv", [
        "T-902,Api Co,1,2026-12-02,new,2026-12-14T08:00:00",
        "T-902,Api Co,4,2026-12-02,resolved,2026-12-14T10:00:00",
        "T-902,Api Co,2,2026-12-02,in_progress,2026-12-14T09:00:00"],
        header="ticket_id,customer,estimate_hours,opened_on,status,updated_at")
    run = runner.start_run(api, engine)
    assert (run["source_kind"], run["duplicates"], run["accepted"]) == ("api", 2, 1)
    assert ticket(engine, "T-902")["status"] == "resolved"
    assert {r["rule"] for r in rejected(engine, run["run_id"])} == {"older_version"}
    assert all("row 2 is newer" in r["reason"] for r in rejected(engine, run["run_id"]))


def test_rejected_rows_keep_their_reason_and_the_row_as_received(engine, tmp_path):
    source = write(tmp_path, "messy.csv", [
        f"T-903,Acme,2,2026-12-01,new,{STAMP}",
        f"T-903,Acme,2,2026-12-01,new,{STAMP}",            # exact repeat
        f"T-904,Acme,2,2026-12-01,waiting,{STAMP}",        # unknown status
        f"T-905,Acme,-1,2026-12-01,new,{STAMP}",           # negative estimate
        f"T-906,Acme,2,31-31-2026,new,{STAMP}",            # unreadable date
        f"T-907,Acme,100000,2026-12-01,new,{STAMP}",       # bigger than the column holds
        f"T-908,Acme,2,2026-12-01,new,{STAMP}",
        f"T-909,Acme,2,2026-12-01,new,{STAMP}",
        f"T-910,Acme,2,2026-12-01,new,{STAMP}",
        f"T-911,Acme,2,2026-12-01,new,{STAMP}",
        f"T-912,Acme,2,2026-12-01,new,{STAMP}"])
    run = runner.start_run(source, engine)
    assert (run["status"], run["records_read"], run["duplicates"], run["rejected"], run["accepted"]) == \
        ("succeeded", 11, 1, 4, 6)
    rows = {r["row_number"]: r for r in rejected(engine, run["run_id"])}
    assert {n: (r["kind"], r["rule"]) for n, r in rows.items()} == {
        2: ("duplicate", "exact_repeat"), 3: ("contract", "contract:status"),
        4: ("contract", "contract:estimate_hours"), 5: ("contract", "contract:opened_on"),
        6: ("business_rule", "estimate_too_large")}
    assert rows[5]["record"]["opened_on"] == "31-31-2026"          # as it arrived, not as parsed
    assert rows[2]["reason"] == "exact repeat of row 1"
    assert ticket(engine, "T-904") is None and ticket(engine, "T-912") is not None


def test_a_batch_below_the_quality_gate_is_blocked_and_loads_nothing(engine, tmp_path):
    source = write(tmp_path, "gappy.csv", [f",Acme,2,2026-12-01,new,{STAMP}", f"T-913,Acme,2,2026-12-01,new,{STAMP}"])
    run = runner.start_run(source, engine)
    assert run["status"] == "blocked" and "uniqueness" in run["error"]
    assert [r["rule"] for r in rejected(engine, run["run_id"])] == ["contract:ticket_id"]
    assert ticket(engine, "T-913") is None
    strict = runner.start_run(write(tmp_path, "small.csv", [f"T-914,Acme,2,2026-12-01,new,{STAMP}"]), engine,
                              strict=True, as_of="2026-12-15T09:00:00")
    assert strict["status"] == "blocked" and "row_count 1 < 25" in strict["error"]


def test_tickets_closed_in_the_app_are_not_changed_by_the_feed(engine, tmp_path):
    set_ticket(engine, "T-102", status="closed")
    run = runner.start_run(write(tmp_path, "f.csv", [f"T-102,Acme,2,2026-12-01,new,{STAMP}"]), engine)
    assert [r["rule"] for r in rejected(engine, run["run_id"])] == ["closed_in_app"]
    assert ticket(engine, "T-102")["status"] == "closed"


def test_the_same_content_is_skipped_and_a_forced_rerun_changes_nothing(engine, tmp_path):
    source = write(tmp_path, "f.csv", [f"T-915,Acme,2,2026-12-01,new,{STAMP}", f"T-916,Acme,3,2026-12-01,new,{STAMP}"])
    first = runner.start_run(source, engine)
    before = (count(engine, tickets), count(engine, ticket_activity))
    again = runner.start_run(source, engine)
    assert again["status"] == "skipped" and f"run {first['run_id']}" in again["log"][0]["message"]
    forced = runner.start_run(source, engine, force=True)
    assert (forced["status"], forced["inserted"], forced["updated"], forced["unchanged"]) == ("succeeded", 0, 0, 2)
    assert (count(engine, tickets), count(engine, ticket_activity)) == before


def test_the_load_is_retried_after_a_transient_database_error(engine, tmp_path, monkeypatch):
    real, calls = store.apply_rows, []

    def flaky(conn, rows, run_id):
        calls.append(run_id)
        if len(calls) == 1:
            raise OperationalError("UPSERT", {}, Exception("database is locked"))
        return real(conn, rows, run_id)

    monkeypatch.setattr(store, "apply_rows", flaky)
    run = runner.start_run(write(tmp_path, "f.csv", [f"T-917,Acme,2,2026-12-01,new,{STAMP}"]), engine,
                           sleep=lambda seconds: None)
    assert (run["status"], run["load_attempts"], run["inserted"]) == ("succeeded", 2, 1)
    assert any("retrying" in e["message"] for e in run["log"])


def test_a_crashed_load_writes_nothing_and_resume_finishes_from_the_checkpoint(engine, tmp_path):
    source = write(tmp_path, "f.csv", [f"T-918,Acme,2,2026-12-01,new,{STAMP}", f"T-919,Acme,2,2026-12-01,new,{STAMP}"])
    crashed = runner.start_run(source, engine, fail_at="load")
    assert (crashed["status"], crashed["failed_stage"], crashed["failed"]) == ("failed", "load", 2)
    assert crashed["completed_stages"] == ["extract", "validate"]
    assert ticket(engine, "T-918") is None and count(engine, ticket_activity, ticket_activity.c.ticket_id == "T-918") == 0
    done = runner.resume_run(crashed["run_id"], engine)
    assert (done["status"], done["inserted"], done["failed"]) == ("succeeded", 2, 0)
    assert any(e["message"] == "resuming after extract, validate" for e in done["log"])
    assert ticket(engine, "T-918") is not None
    with pytest.raises(ValueError):
        runner.resume_run(crashed["run_id"], engine)


def test_a_crash_right_after_the_load_commits_never_loads_twice(engine, tmp_path, monkeypatch):
    real, crashed = runner.Run.save, []

    def crash_after_load(self, **values):
        if "load" in values.get("completed_stages", []) and not crashed:
            crashed.append(True)
            raise SystemExit("process killed after the load committed")
        return real(self, **values)

    monkeypatch.setattr(runner.Run, "save", crash_after_load)
    source = write(tmp_path, "f.csv", [f"T-930,Acme,2,2026-12-01,new,{STAMP}", f"T-931,Acme,2,2026-12-01,new,{STAMP}"])
    with pytest.raises(SystemExit):
        runner.start_run(source, engine)
    with engine.connect() as conn:
        killed = store.list_runs(conn)[0][0]
    assert killed["status"] == "running" and "load" in killed["completed_stages"] and killed["inserted"] == 2
    done = runner.resume_run(killed["run_id"], engine)
    assert (done["status"], done["inserted"], done["unchanged"], done["load_attempts"]) == ("succeeded", 2, 0, 1)
    assert count(engine, ticket_activity, ticket_activity.c.ticket_id == "T-930") == 1


def test_two_runs_at_once_load_one_after_the_other(engine, tmp_path, monkeypatch):
    lines = [f"T-932,Acme,2,2026-12-01,new,{STAMP}", f"T-933,Acme,2,2026-12-01,new,{STAMP}"]
    first, second = write(tmp_path / "a", "feed.csv", lines), write(tmp_path / "b", "feed.csv", lines)
    real_load, real_parties = runner.Run.load, store.upsert_parties
    loading, second_loading, entered = threading.Event(), threading.Event(), []

    def load(self):
        entered.append(self.run_id)
        if len(entered) == 2:
            second_loading.set()
        return real_load(self)

    def parties_after_a_pause(conn, names):
        if not loading.is_set():        # the first load has read "before"; let the second run reach its load
            loading.set()
            second_loading.wait(2)    # SQLite: the second run waits at its first write instead
            time.sleep(0.5)
        return real_parties(conn, names)

    monkeypatch.setattr(runner.Run, "load", load)
    monkeypatch.setattr(store, "upsert_parties", parties_after_a_pause)
    results, errors = [], []

    def run(source):
        try:
            results.append(runner.start_run(source, engine))
        except Exception as err:        # noqa: BLE001 - reported by the assertion below
            errors.append(err)

    threads = [threading.Thread(target=run, args=(first,))]
    threads[0].start()
    assert loading.wait(10)
    threads.append(threading.Thread(target=run, args=(second,)))
    threads[1].start()
    for thread in threads:
        thread.join(30)
    assert errors == [] and [r["status"] for r in results] == ["succeeded", "succeeded"]
    assert sorted(r["inserted"] for r in results) == [0, 2] and [r["load_attempts"] for r in results] == [1, 1]
    assert count(engine, ticket_activity, ticket_activity.c.ticket_id == "T-932",
                 ticket_activity.c.action == "imported") == 1


def test_a_byte_order_mark_and_spaced_headers_are_read(engine, tmp_path):
    header = "\ufeff ticket_id , customer,estimate_hours,opened_on,status,exported_at"
    csv_run = runner.start_run(write(tmp_path, "excel.csv", [f"T-934,Acme,2,2026-12-01,new,{STAMP}"], header=header),
                               engine)
    path = tmp_path / "bom.json"
    path.write_text("\ufeff" + json.dumps([{"ticket_id": "T-935", "customer": "Acme", "estimate_hours": 2,
                                            "opened_on": "2026-12-01", "status": "new"}]), encoding="utf-8")
    json_run = runner.start_run(path, engine)
    assert [(r["status"], r["inserted"]) for r in (csv_run, json_run)] == [("succeeded", 1), ("succeeded", 1)]


def test_a_source_changed_before_resume_is_refused(engine, tmp_path):
    source = write(tmp_path, "f.csv", [f"T-920,Acme,2,2026-12-01,new,{STAMP}"])
    crashed = runner.start_run(source, engine, fail_at="extract")
    source.write_text(source.read_text(encoding="utf-8") + f"T-921,Acme,2,2026-12-01,new,{STAMP}\n", encoding="utf-8")
    again = runner.resume_run(crashed["run_id"], engine)
    assert again["status"] == "failed" and "changed since the run started" in again["error"]


def test_reconciliation_fails_the_run_when_the_table_disagrees(engine, tmp_path, monkeypatch):
    monkeypatch.setattr(store, "apply_rows", lambda conn, rows, run_id: {"inserted": 1, "updated": 0, "unchanged": 0})
    run = runner.start_run(write(tmp_path, "f.csv", [f"T-922,Acme,2,2026-12-01,new,{STAMP}"]), engine)
    assert (run["status"], run["failed_stage"]) == ("failed", "reconcile")
    assert run["metrics"]["reconciliation"]["mismatches"] == ["T-922 missing"]


def test_a_source_without_the_contract_columns_fails_in_extract(engine, tmp_path):
    run = runner.start_run(write(tmp_path, "f.csv", ["T-923,Acme,2"], header="ticket_id,customer,estimate_hours"),
                           engine)
    assert (run["status"], run["failed_stage"]) == ("failed", "extract")
    assert "missing column(s) opened_on, status" in run["error"]
    with pytest.raises(stages.SourceError):
        stages.detect_kind(tmp_path / "f.txt")


def test_duplicates_without_an_export_time_keep_the_later_row():
    raw = pd.DataFrame({"row_number": [1, 2], "ticket_id": ["T-1", "T-1"], "customer": ["A", "A"],
                        "estimate_hours": ["1", "2"], "opened_on": ["2026-12-01"] * 2, "status": ["new"] * 2,
                        "exported_at": ["", ""]})
    kept, dropped = stages.find_duplicates(stages.clean(raw))
    assert kept["estimate_hours"].tolist() == [2.0] and dropped[0]["row_number"] == 1


def test_the_command_line_runs_lists_and_shows(engine, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", engine.url.render_as_string(hide_password=False))
    source = write(tmp_path, "f.csv", [f"T-924,Acme,2,2026-12-01,new,{STAMP}"])
    assert runner.main(["run", str(source)]) == 0
    assert runner.main(["run", str(source), "--fail-at", "load", "--force"]) == 1
    assert runner.main(["resume", "2"]) == 0
    assert runner.main(["runs"]) == 0 and runner.main(["show", "1"]) == 0
    out = capsys.readouterr().out
    assert "run 1 succeeded: 1 read" in out and "run 2 failed" in out and "2 run(s)" in out
