"""Release decisions (Module 29): small pure functions, so they can be tested without a server.

Blue-green: two copies of the API, one live (gets the traffic) and one idle (gets the next release).
Canary: the new copy gets a small share of traffic first (10%, then 50%, then 100%), and the release goes on
only while its error share stays low. tools/release.py does the work; these functions make the decisions.
"""
import hashlib
import json

COLORS = ("blue", "green")
STEPS = (10, 50, 100)


def other(color: str) -> str:
    return "green" if color == "blue" else "blue"


def traffic(new: str, percent: int) -> dict[str, int]:
    """The traffic split with percent going to the new color."""
    return {new: percent, other(new): 100 - percent}


def pick(weights: dict[str, int], key: str) -> str:
    """Which color serves this request: the same key always lands in the same bucket (0-99)."""
    if sum(weights.get(c, 0) for c in COLORS) != 100:
        raise ValueError(f"weights must add up to 100: {weights}")
    bucket = int(hashlib.sha256(key.encode()).hexdigest(), 16) % 100
    total = 0
    for color in COLORS:
        total += weights.get(color, 0)
        if bucket < total:
            return color
    return COLORS[-1]


def decide(requests: int, errors: int, max_error_share: float = 0.02, min_requests: int = 20) -> str:
    """After a canary step: "wait" without enough requests, "rollback" if too many fail, else "promote"."""
    if requests < min_requests:
        return "wait"
    return "rollback" if errors / requests > max_error_share else "promote"


def smoke_checks(get, plural: str) -> list[str]:
    """Problems found by a smoke test of a new copy, before it gets any traffic (empty list = good)."""
    problems = []
    status, _ = get("/health")
    if status != 200:
        problems.append(f"health: {status}")
    status, body = get("/token", data=b"username=vera&password=vera-pass-1")
    token = json.loads(body).get("access_token") if status == 200 else None
    if not token:
        return problems + [f"login: {status}"]
    status, body = get(f"/api/v1/{plural}?limit=1", headers={"Authorization": f"Bearer {token}"})
    if status != 200:
        problems.append(f"list: {status}")
    elif json.loads(body).get("total", 0) <= 0:
        problems.append("list: no records")
    return problems
