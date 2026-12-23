# Module 11 | Day 5 | File and API ingestion
"""Pull new data into the landing zone.

Usage (from the repository root):
    uv run python -m app.pull files          new CSV files from data/inbox/
    uv run python -m app.pull api            records changed since the last run (start the mock API first)
    uv run python -m app.pull api --full     everything again, ignoring the watermark
Environment: API_TOKEN (required for api), API_BASE_URL (default http://127.0.0.1:8765).
Exit code 0 = done, 1 = the pull failed and nothing was marked as loaded.
"""
import argparse
import sys

import httpx

from app.sources import (API_LANDING, FILES_LANDING, MANIFEST_FILE, WATERMARK_FILE, ApiClient,
                         ingest_api, ingest_files)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", choices=["files", "api"])
    parser.add_argument("--full", action="store_true", help="api only: ignore the watermark")
    args = parser.parse_args(argv)

    if args.source == "files":
        result = ingest_files()
        print(f"files: {len(result['new_files'])} new, {result['skipped']} skipped "
              f"(already loaded); {result['rows']} rows -> {FILES_LANDING}")
        for name in result["new_files"]:
            print(f"  loaded {name}")
        print(f"manifest: {MANIFEST_FILE}")
        return 0

    client = ApiClient.from_env()
    try:
        result = ingest_api(client, full=args.full)
    except (RuntimeError, httpx.HTTPError) as error:
        print(f"PULL FAILED: {str(error).splitlines()[0]}")
        print(f"Nothing landed; the watermark in {WATERMARK_FILE} is unchanged.")
        return 1
    since = result["since"] or "the beginning"
    print(f"api: {result['rows']} rows changed since {since} -> {API_LANDING}")
    print(f"watermark: {result['watermark']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
