from datetime import date, datetime

CACHE = {}  # path -> rows


def parse_date(s):
    try:
        return date.fromisoformat(s)
    except ValueError:
        return datetime.strptime(s, "%d/%m/%Y").date()


def money(x):
    return "{:,.2f}".format(x)
