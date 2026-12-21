# Module 11 | Day 5 | File and API ingestion
"""Self-checker for the Module 11 lab: file and API ingestion.

Run from the repository root:  uv run python check_ingest.py
It starts its own copy of the mock API on a free port; you don't need yours running.
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
EXPECTED = json.loads(r"""{"id": "ticket_id", "inbox": ["tickets_2026-12-13.csv", "tickets_2026-12-14.csv", "tickets_2026-12-14_resent.csv", "tickets_2026-12-15.csv"], "day5_file": "tickets_day5.csv", "day6_file": "tickets_day6.csv", "checksum_first": "5c6e904d72adbbb4cb69d8a151a6770b3e16ad362461b2014f83dcf1826e0c57", "resent_pair": ["tickets_2026-12-14.csv", "tickets_2026-12-14_resent.csv"], "first_run": ["tickets_2026-12-13.csv", "tickets_2026-12-14.csv", "tickets_2026-12-15.csv"], "file_rows": 27, "day5_ids": ["T-101", "T-102", "T-103", "T-104", "T-105", "T-106", "T-107", "T-108", "T-109", "T-110", "T-111", "T-112", "T-113", "T-114", "T-115", "T-116", "T-117", "T-118", "T-119", "T-120", "T-121", "T-122", "T-123", "T-124", "T-125"], "mark5": "2026-12-15T06:00:00", "day6_ids": ["T-104", "T-110", "T-116", "T-122", "T-126", "T-127"], "mark6": "2026-12-16T07:20:00"}""")
passed = 0
total = 7


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def attempt(label, fn):
    try:
        return fn()
    except NotImplementedError as err:
        todo(f"{err}: {label}")
    except Exception as err:  # noqa: BLE001
        todo(f"{label}: {type(err).__name__}: {str(err).splitlines()[0] if str(err) else ''}")
    return None


print("Checking your ingestion\n")
try:
    import httpx
    sys.path.insert(0, str(ROOT / "tools"))
    import mock_api
    from app import sources as s
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: {err}. Did you run: uv add httpx  and copy tools/ and src/app/ from the kit?")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)

INBOX = ROOT / "data" / "inbox"
DAY5 = ROOT / "data" / "api" / EXPECTED["day5_file"]
DAY6 = ROOT / "data" / "api" / EXPECTED["day6_file"]
names = sorted(p.name for p in INBOX.glob("*.csv"))
if names == EXPECTED["inbox"] and DAY5.exists() and DAY6.exists():
    ok(f"httpx {httpx.__version__}; {len(names)} inbox files and the API data are in place")
else:
    todo("Step 1: copy data/inbox/ and data/api/ from the kit")
    print(f"\n{passed} of {total} checks passed.")
    sys.exit(1)


def quiet_client(base_url, token=mock_api.DEFAULT_TOKEN, waits=None):
    return s.ApiClient(base_url, token, sleep=(waits.append if waits is not None else (lambda _: None)),
                       log=lambda _: None)


# 2 - TODO 1
def check_checksum():
    first = s.file_checksum(INBOX / EXPECTED["inbox"][0])
    if first != EXPECTED["checksum_first"]:
        return todo(f"TODO 1: wrong checksum for {EXPECTED['inbox'][0]} (expected SHA-256 hex digest)")
    a, b = (s.file_checksum(INBOX / n) for n in EXPECTED["resent_pair"])
    if a != b:
        return todo("TODO 1: a resent copy should have the same checksum as the original")
    ok("TODO 1: file_checksum gives the SHA-256 of the content; a resent copy has the same one")


attempt("file_checksum", check_checksum)


# 3 - TODO 2
def check_new_files():
    first = [p.name for p in s.new_files(INBOX, {})]
    if first != EXPECTED["first_run"]:
        return todo(f"TODO 2: first run should pick {EXPECTED['first_run']}, got {first}")
    one = {EXPECTED["first_run"][0]: s.file_checksum(INBOX / EXPECTED["first_run"][0])}
    second = [p.name for p in s.new_files(INBOX, one)]
    if second != EXPECTED["first_run"][1:]:
        return todo(f"TODO 2: with {EXPECTED['first_run'][0]} in the manifest, expected {EXPECTED['first_run'][1:]}, got {second}")
    everything = {n: s.file_checksum(INBOX / n) for n in EXPECTED["first_run"]}
    if s.new_files(INBOX, everything):
        return todo("TODO 2: when every file is in the manifest there is nothing new")
    ok(f"TODO 2: new_files picks {len(first)} files, skips the resent copy and anything already loaded")


attempt("new_files", check_new_files)


# 4 - TODO 3
def check_retries():
    server, url = mock_api.start_in_background(str(DAY5))
    try:
        waits = []
        client = quiet_client(url, waits=waits)
        body = client.get(s.ENDPOINT, {"page": 2, "page_size": 10})
        if body.get("page") != 2 or waits != [0.5]:
            return todo(f"TODO 3: page 2 answers 503 once: expected one wait of 0.5 s, got {waits}")
        waits.clear()
        body = client.get(s.ENDPOINT, {"page": 3, "page_size": 10})
        if body.get("page") != 3 or waits != [1.0]:
            return todo(f"TODO 3: page 3 answers 429 with Retry-After: 1: expected one wait of 1 s, got {waits}")
        waits.clear()
        try:
            quiet_client(url, token="wrong", waits=waits).get(s.ENDPOINT, {"page": 1})
            return todo("TODO 3: a 401 (wrong token) should raise an error")
        except httpx.HTTPStatusError as err:
            if err.response.status_code != 401 or waits:
                return todo("TODO 3: a 401 should raise at once, without waiting or retrying")
        try:
            client.get(s.ENDPOINT, {"page": 1, "page_size": 99})
            return todo("TODO 3: a 400 should raise an error")
        except httpx.HTTPStatusError:
            if waits:
                return todo("TODO 3: a 400 should raise at once, without retrying")
        try:
            client.get("/api/v1/broken")
            return todo("TODO 3: an API that always answers 503 should make get() give up")
        except RuntimeError as err:
            if waits != [0.5, 1.0, 2.0, 4.0] or "gave up after 5 attempts" not in str(err):
                return todo(f"TODO 3: expected waits 0.5, 1, 2, 4 then 'gave up after 5 attempts'; got {waits}")
        ok("TODO 3: get retries 503 (backoff) and 429 (Retry-After), fails fast on 401/400, gives up after 5")
    finally:
        server.shutdown()


attempt("ApiClient.get", check_retries)


# 5 - TODO 4
def check_pages():
    server, url = mock_api.start_in_background(str(DAY5), flaky=False)
    try:
        items = quiet_client(url).fetch_all(s.ENDPOINT, {"page_size": 10})
        ids = [i[EXPECTED["id"]] for i in items]
        if ids != EXPECTED["day5_ids"]:
            return todo(f"TODO 4: expected {len(EXPECTED['day5_ids'])} items over 3 pages, got {len(ids)}")
        ok(f"TODO 4: fetch_all follows next_page: {len(ids)} items over 3 pages")
    finally:
        server.shutdown()


attempt("ApiClient.fetch_all", check_pages)


# 6 - TODO 5
def check_incremental():
    server, url = mock_api.start_in_background(str(DAY5), flaky=False)
    try:
        items, mark = s.fetch_incremental(quiet_client(url), None)
        if len(items) != len(EXPECTED["day5_ids"]) or mark != EXPECTED["mark5"]:
            return todo(f"TODO 5: first load: expected {len(EXPECTED['day5_ids'])} items and watermark {EXPECTED['mark5']}, got {len(items)} and {mark}")
        items, again = s.fetch_incremental(quiet_client(url), mark)
        if items or again != mark:
            return todo("TODO 5: nothing changed: expected 0 items and the same watermark")
    finally:
        server.shutdown()
    server, url = mock_api.start_in_background(str(DAY6), flaky=False)
    try:
        items, mark6 = s.fetch_incremental(quiet_client(url), mark)
        ids = sorted(i[EXPECTED["id"]] for i in items)
        if ids != EXPECTED["day6_ids"] or mark6 != EXPECTED["mark6"]:
            return todo(f"TODO 5: Day 6: expected {EXPECTED['day6_ids']} and watermark {EXPECTED['mark6']}, got {ids} and {mark6}")
        ok(f"TODO 5: fetch_incremental asks only for changes: {len(EXPECTED['day5_ids'])} rows, then 0, then {len(ids)}")
    finally:
        server.shutdown()


attempt("fetch_incremental", check_incremental)


# 7 - the whole pull, twice, in a scratch folder
def check_end_to_end():
    tmp = Path(tempfile.mkdtemp())
    landing, manifest = tmp / "files.csv", tmp / "manifest.json"
    r1 = s.ingest_files(INBOX, landing, manifest)
    r2 = s.ingest_files(INBOX, landing, manifest)
    if (r1["rows"], r2["rows"]) != (EXPECTED["file_rows"], 0):
        return todo(f"files: expected {EXPECTED['file_rows']} rows then 0 on the rerun, got {r1['rows']} then {r2['rows']}")
    server, url = mock_api.start_in_background(str(DAY5))  # flaky, like real life
    try:
        api_landing, mark = tmp / "api.csv", tmp / "mark.json"
        a1 = s.ingest_api(quiet_client(url), api_landing, mark)
        a2 = s.ingest_api(quiet_client(url), api_landing, mark)
    finally:
        server.shutdown()
    if (a1["rows"], a2["rows"]) != (len(EXPECTED["day5_ids"]), 0):
        return todo(f"api: expected {len(EXPECTED['day5_ids'])} rows then 0 on the rerun, got {a1['rows']} then {a2['rows']}")
    ok(f"Reruns are safe: files {r1['rows']} rows then 0; API {a1['rows']} rows (through a 503 and a 429) then 0")


attempt("ingest_files and ingest_api", check_end_to_end)

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Run both pulls for real, commit (not data/landing or state), and open the pull request.")
sys.exit(0 if passed == total else 1)
