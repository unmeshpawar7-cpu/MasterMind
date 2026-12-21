# Modules 11-12 | Replay sample API changes in the isolated batch database
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app import sources


def apply_updates(out: Path, url: str, engine: Engine) -> tuple[Path, int, int]:
    from tools import mock_api

    landing = out / sources.API_LANDING
    for day in (5, 6):
        server, base = mock_api.start_in_background(f"data/api/tickets_day{day}.csv", flaky=False)
        try:
            client = sources.ApiClient(base, mock_api.DEFAULT_TOKEN)
            try:
                result = sources.ingest_api(client, landing, out / sources.WATERMARK_FILE)
                print(f"API day {day}: {result['rows']} changes")
            finally:
                client.http.close()
        finally:
            server.shutdown()
            server.server_close()

    # Keep all relative staging paths and checkpoints local to this run.
    dates = pd.read_csv(landing)["updated_at"].str[:10]
    subprocess.run(
        [sys.executable, "-m", "app.pipeline", "backfill",
         "--start", dates.min(), "--end", dates.max()],
        cwd=out, env={**os.environ, "DATABASE_URL": url}, check=True,
    )
    with engine.connect() as conn:
        final = pd.read_sql(text("""
            SELECT ticket_id, name AS customer, estimate_hours, opened_on, status
            FROM tickets JOIN customers USING (customer_id) ORDER BY ticket_id
        """), conn)
    snapshot = out / "tickets_current.csv"
    final.to_csv(snapshot, index=False)
    return snapshot, final.customer.nunique(), len(final)
