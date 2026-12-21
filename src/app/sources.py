# Module 11 | Day 5 | File and API ingestion
"""Getting data in: new files from an inbox folder, and records from a REST API.

Files: data/inbox/*.csv -> data/landing/tickets_files.csv
       Each file's checksum is remembered in state/files_manifest.json, so a file is loaded once,
       even if it is sent again under another name.
API:   GET /api/v1/tickets, page by page, with a token, retries and a watermark
       -> data/landing/tickets_api.csv. The watermark (state/tickets_api_watermark.json)
       remembers the newest updated_at, so the next run asks only for what changed since.
"""
import hashlib
import json
import os
import time
from pathlib import Path

import httpx
import pandas as pd

INBOX = Path("data/inbox")
FILES_LANDING = Path("data/landing/tickets_files.csv")
API_LANDING = Path("data/landing/tickets_api.csv")
MANIFEST_FILE = Path("state/files_manifest.json")
WATERMARK_FILE = Path("state/tickets_api_watermark.json")
ENDPOINT = "/api/v1/tickets"
PAGE_SIZE = 10


def append_csv(frame: pd.DataFrame, path: Path) -> None:
    """Add rows to a CSV file; write the header only when the file is new."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, mode="a", header=not path.exists(), index=False)


# ---------------------------------------------------------------- files

def file_checksum(path: Path | str) -> str:
    """A fingerprint of the file's content: same bytes, same checksum, whatever the name."""
    # TODO 1: return the SHA-256 hex digest of the file's bytes.
    #         hashlib.sha256(...).hexdigest() and Path(path).read_bytes() are all you need.
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_manifest(path: Path = MANIFEST_FILE) -> dict[str, str]:
    """{file name: checksum} for every file loaded so far ({} on the first run)."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_manifest(manifest: dict[str, str], path: Path = MANIFEST_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def new_files(inbox: Path = INBOX, manifest: dict[str, str] | None = None) -> list[Path]:
    """The inbox's CSV files that have not been loaded before, in name order."""
    # TODO 2: go through sorted(Path(inbox).glob("*.csv")). Skip a file when its checksum is
    #         already in the manifest's values, or belongs to a file already picked in this run
    #         (the same file sent twice under two names). Return the files to load.
    seen = set((manifest or {}).values())
    picked = []
    for path in sorted(Path(inbox).glob("*.csv")):
        checksum = file_checksum(path)
        if checksum in seen:
            continue
        seen.add(checksum)
        picked.append(path)
    return picked


def ingest_files(inbox: Path = INBOX, landing: Path = FILES_LANDING,
                 manifest_path: Path = MANIFEST_FILE) -> dict:
    """Land every new inbox file, then record it in the manifest."""
    manifest = load_manifest(manifest_path)
    files = new_files(inbox, manifest)
    frames = []
    for path in files:
        frame = pd.read_csv(path, dtype=str)
        frame["source_file"] = path.name
        frames.append(frame)
    if frames:
        append_csv(pd.concat(frames, ignore_index=True), landing)
    for path in files:  # only after the rows are safely written
        manifest[path.name] = file_checksum(path)
    save_manifest(manifest, manifest_path)
    total = len(list(Path(inbox).glob("*.csv")))
    return {"new_files": [p.name for p in files], "rows": sum(len(f) for f in frames),
            "skipped": total - len(files)}


# ---------------------------------------------------------------- API

class ApiClient:
    """Talks to one REST API: adds the token, retries what is worth retrying, follows the pages."""

    def __init__(self, base_url: str, token: str, max_retries: int = 4, backoff: float = 0.5,
                 timeout: float = 5.0, sleep=time.sleep, log=print):
        self.http = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout,
                                 headers={"Authorization": f"Bearer {token}"})
        self.max_retries = max_retries
        self.backoff = backoff
        self.sleep = sleep
        self.log = log

    @classmethod
    def from_env(cls, **kwargs) -> "ApiClient":
        """Read the address and the token from environment variables, never from the code."""
        token = os.environ.get("API_TOKEN")
        if not token:
            raise SystemExit("API_TOKEN is not set. Run: export API_TOKEN=lab-token-123")
        return cls(os.environ.get("API_BASE_URL", "http://127.0.0.1:8765"), token, **kwargs)

    def get(self, path: str, params: dict | None = None) -> dict:
        """One GET that returns the JSON body, retrying network errors, 5xx and 429."""
        # TODO 3: loop for attempt in range(self.max_retries + 1):
        #   - send self.http.get(path, params=params); an httpx.TransportError (no answer)
        #     is worth retrying: wait self.backoff * 2 ** attempt
        #   - 200: return response.json()
        #   - 429: wait the seconds in the Retry-After header (else the backoff)
        #   - 500 or more: wait self.backoff * 2 ** attempt (0.5, 1, 2, 4 seconds)
        #   - any other status (401, 404, 400): response.raise_for_status() - retrying won't help
        #   Before each wait: self.log(f"  attempt {attempt + 1}: {reason}; waiting {wait:g} s")
        #   and self.sleep(wait). After the last attempt:
        #   raise RuntimeError(f"gave up after {self.max_retries + 1} attempts: {reason}")
        for attempt in range(self.max_retries + 1):
            try:
                response = self.http.get(path, params=params)
            except httpx.TransportError as error:
                reason = f"no answer ({type(error).__name__})"
                wait = self.backoff * 2 ** attempt
            else:
                if response.status_code == 200:
                    return response.json()
                if response.status_code == 429:
                    reason = "429 too many requests"
                    wait = float(response.headers.get("Retry-After", self.backoff * 2 ** attempt))
                elif response.status_code >= 500:
                    reason = f"{response.status_code} server error"
                    wait = self.backoff * 2 ** attempt
                else:
                    response.raise_for_status()  # 4xx: our mistake, retrying won't help
                    reason, wait = f"unexpected {response.status_code}", 0
            if attempt == self.max_retries:
                break
            self.log(f"  attempt {attempt + 1}: {reason}; waiting {wait:g} s")
            self.sleep(wait)
        raise RuntimeError(f"gave up after {self.max_retries + 1} attempts: {reason}")

    def fetch_all(self, path: str, params: dict | None = None) -> list[dict]:
        """Every item, following the pages until next_page is null."""
        # TODO 4: start at page 1. Call self.get(path, {**params, "page": page}), add the body's
        #         "items" to one list, self.log(f"  page {page}: {len(body['items'])} rows"),
        #         and move to body["next_page"] until it is None. Return the list.
        params = dict(params or {})
        items, page = [], 1
        while page is not None:
            body = self.get(path, {**params, "page": page})
            items.extend(body["items"])
            self.log(f"  page {page}: {len(body['items'])} rows")
            page = body["next_page"]
        return items


# ---------------------------------------------------------------- incremental loads

def load_watermark(path: Path = WATERMARK_FILE) -> str | None:
    """The newest updated_at loaded so far, or None before the first load."""
    return json.loads(path.read_text(encoding="utf-8"))["updated_since"] if path.exists() else None


def save_watermark(value: str, path: Path = WATERMARK_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"updated_since": value}), encoding="utf-8")


def fetch_incremental(client: ApiClient, watermark: str | None) -> tuple[list[dict], str | None]:
    """Only the records changed after the watermark; returns (items, new watermark)."""
    # TODO 5 (Day 6): params = {"page_size": PAGE_SIZE}; add "updated_since": watermark when
    #         there is one. items = client.fetch_all(ENDPOINT, params). The new watermark is the
    #         largest "updated_at" in items, or the old watermark when nothing came back.
    params = {"page_size": PAGE_SIZE}
    if watermark:
        params["updated_since"] = watermark
    items = client.fetch_all(ENDPOINT, params)
    newest = max((item["updated_at"] for item in items), default=watermark)
    return items, newest


def ingest_api(client: ApiClient, landing: Path = API_LANDING, state_path: Path = WATERMARK_FILE,
               full: bool = False) -> dict:
    """Land what changed since the last run; move the watermark only after the rows are written."""
    watermark = None if full else load_watermark(state_path)
    items, newest = fetch_incremental(client, watermark)
    if items:
        append_csv(pd.DataFrame(items), landing)
    if newest:
        save_watermark(newest, state_path)
    return {"since": watermark, "rows": len(items), "watermark": newest}
