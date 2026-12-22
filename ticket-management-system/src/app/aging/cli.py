import argparse
import sys
from datetime import date

from app.aging import core, digest_mail


def main(argv=None):
    p = argparse.ArgumentParser(description="Aging report")
    p.add_argument("--today")
    p.add_argument("--format", choices=["text", "csv"], default="text")
    p.add_argument("--digest", action="store_true")
    a = p.parse_args(argv)
    rep = core.build(today=date.fromisoformat(a.today) if a.today else None)
    if a.digest:
        sys.stdout.write(digest_mail.digest(rep))
    elif a.format == "csv":
        sys.stdout.write(core.render_csv(rep))
    else:
        sys.stdout.write(core.render_text(rep))


if __name__ == "__main__":
    main()
