import argparse
from datetime import date

from app.notices import batch


def main(argv=None):
    p = argparse.ArgumentParser(description="Reminder notices")
    p.add_argument("--today")
    p.add_argument("--outbox", default="outbox")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    notices = batch.run(date.fromisoformat(a.today) if a.today else date.today())
    print(batch.summary(notices))
    if not a.dry_run:
        print("wrote", batch.write_outbox(notices, a.outbox), "notices to", a.outbox)


if __name__ == "__main__":
    main()
