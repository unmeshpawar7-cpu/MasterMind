"""Deterministic, permission-scoped chat tools. Free text is never executable."""
import re
from functools import lru_cache
from uuid import UUID, uuid4

from pydantic import ConfigDict, Field, ValidationError, field_validator

from app.api.errors import AppError, forbidden
from app.api.limits import SafeText
from app.api.repositories.tickets import TicketQuery
from app.api.security import has_role
from app.api.services.categories import CategoryService
from app.api.services.chat_actions import preview
from app.api.services.dashboard import DashboardService
from app.api.services.tickets import TicketService
from app.api.services.users import UserService
from app.api.v2.schemas import TicketCreate, TicketDetail, TicketPatch
from app.llm.chunking import build_chunks
from app.llm.guardrails import check_output, looks_like_injection
from app.llm.search import Retriever


class Message(SafeText):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=1000)
    ticket: str | None = Field(None, pattern=r"^T-\d{3,9}$")
    issue: str = Field("", max_length=1000)
    request_id: UUID = Field(default_factory=uuid4)

    @field_validator("message", "issue")
    @classmethod
    def protect(cls, value):
        if looks_like_injection(value) or check_output(value)[1].reason:
            raise ValueError("Remove private information or instructions to override the assistant.")
        return value


def compact(text, limit=180):
    text = " ".join(check_output(text or "")[0].split())
    return text if len(text) <= limit else text[:limit] + "…"


def card(row):
    return {"id": row["ticket_id"], "title": compact(row["title"], 75),
            "priority": row["priority"], "status": row["status"].replace("_", " ")}


def priority(text):
    s = text.lower()
    if re.search(r"data loss|lost data|data may be lost|company.wide|everyone|all users|critical", s):
        return "critical", "Possible data loss, widespread impact or a critical issue."
    if re.search(r"urgent|blocked|cannot work|can't work|outage|entire team|many users|high priority|deadline", s):
        return "high", "Work is blocked or time-sensitive."
    if re.search(r"minor|cosmetic|low priority|no rush", s):
        return "low", "The issue appears to have limited impact."
    return "medium", "No major disruption reported. Is anyone blocked or at risk of losing data?"


def create(engine, user, msg, issue):
    if len(issue.split()) < 2 or len(issue) < 6 or issue.lower() in {"for me", "for this", "for it"}:
        return {"text": "What stopped working, and who is affected? Please leave out credentials.",
                "follow": "create"}
    groups = {"Network": r"vpn|network|wi.?fi|internet|connectivity",
              "Access & Accounts": r"login|log in|password|access|account|sign in",
              "Hardware": r"laptop|printer|screen|keyboard|desktop|monitor",
              "Billing": r"invoice|bill|payment|charge",
              "Software": r"software|app|update|licen[sc]e|install"}
    name = next((k for k, pat in groups.items() if re.search(pat, issue, re.I)), "General")
    cats = {c["name"]: c["category_id"] for c in CategoryService(engine).list()}
    level, reason = priority(issue)
    title = issue.splitlines()[0][:100].strip()
    data = TicketCreate(title=title if len(title) >= 3 else " ".join(issue.split())[:100],
                        description=issue, category_id=cats.get(name), priority=level)
    result = preview(user, msg.request_id, "create", data.model_dump(exclude_unset=True),
                     {"Title": data.title, "Description": issue, "Category": name if name in cats else "Uncategorized",
                      "Priority": level, "Reason": reason})
    result.update(issue=issue, follow="draft")
    return result


def change(engine, user, msg, row, verb):
    q = msg.message
    if verb == "delete":
        return preview(user, msg.request_id, verb, {}, {"Delete permanently": compact(row["title"])}, row)
    if verb == "assign":
        if not has_role(user, "clerk"):
            raise forbidden("Only support agents and admins can assign tickets.")
        people = UserService(engine).assignable()
        name = re.search(r"\bto\s+@?([\w.-]+)", q, re.I)
        target = name.group(1).lower().rstrip(".") if name else ""
        agent = next((u for u in people if u["username"].lower() ==
                      (user["username"].lower() if target == "me" else target)), None)
        if not agent:
            return {"text": "Who should handle it? Reply with an agent username, for example "
                    + ", ".join(u["username"] for u in people[:5]), "follow": "assign"}
        data, fields = {"assignee_id": agent["user_id"]}, {"Assign to": agent["username"]}
    else:
        status = re.search(r"\b(in progress|pending|resolved|closed|new|open)\b", q.lower())
        level = re.search(r"\b(critical|high|medium|low)\b", q.lower())
        edit = re.search(r"\b(title|description)\s*(?:to\s+|:\s*)(.+)", q, re.I)
        if verb in ("close", "resolve", "reopen"):
            data = {"status": {"close": "closed", "resolve": "resolved", "reopen": "new"}[verb]}
        elif edit:
            data = {edit[1].lower(): edit[2]}
        elif level:
            data = {"priority": level[1]}
        elif status:
            data = {"status": "new" if status[1] == "open" else status[1].replace(" ", "_")}
        else:
            return {"text": "Specify a status, priority, title or description to change."}
        fields = {k.title(): v for k, v in data.items()}
    try:
        data = TicketPatch.model_validate(data).model_dump(exclude_unset=True)
    except ValidationError:
        raise AppError(400, "Check the new value and try again.") from None
    return preview(user, msg.request_id, verb, data, fields, row)


def details(service, user, row):
    key = row["ticket_id"]
    comments = service.comments(user, key)
    actions = service.activity(user, key)
    status = row["status"]
    steps = {"new": "Triage and assign an agent.", "in_progress": "Check progress with the assignee.",
             "pending": "Check the latest request for information.",
             "resolved": "Confirm the fix before closing.", "closed": "No further action is required."}
    lines = [compact(row["description"], 300) or "No description recorded.",
             "Assigned to: " + (row["assignee_full_name"] or row["assignee_username"] or "Unassigned"),
             "Recent actions: " + (", ".join(x["action"].replace("_", " ") for x in actions[:4]) or "none")]
    for c in comments[-2:]:
        lines.append("Comment: " + compact(c["body"]))
    if status in ("closed", "resolved"):
        visible = TicketDetail.from_row(row, show_notes=has_role(user, "clerk"))
        if visible.notes:
            lines.append("Internal notes: " + compact(visible.notes))
        resolved = next((a for a in actions if a["action"] == "status_changed"
                         and a["new_value"] in ("resolved", "closed")), None)
        if resolved:
            lines.append(f"Marked {resolved['new_value']} on {resolved['created_at']:%Y-%m-%d}.")
    lines.append("Next: " + steps[status])
    return {"text": "\n".join(lines), "cards": [card(row)], "ticket": key}


def dashboard(engine, user, q):
    service = DashboardService(engine)
    stats = service.summary(user)
    report = service.analytics(user)
    r = report["resolution"]
    lines = [f"{stats['counts']['total']} visible tickets · {stats['counts']['open']} open",
             " · ".join(f"{k.replace('_', ' ')}: {v}" for k, v in stats["by_status"].items())]
    for w in report["weeks"][-2:]:
        lines.append(f"Week of {w['week_start']}: {w['created']} created, {w['resolved']} resolved or closed.")
    if r["average_hours"] is not None:
        lines.append(f"Average time to resolve: {r['average_hours']} hours.")
    if re.search(r"sla|overdue|breach", q):
        states = {s["key"]: s["value"] for s in stats["sla"]["states"]}
        lines.append(f"SLA of open tickets: {states['breached']} breached, {states['at_risk']} at risk, "
                     f"{states['on_track']} on track.")
        lines.append("The clock runs from creation; working hours and pauses aren't tracked.")
        lines.append("Open by age: " + ", ".join(f"{a['label']}: {a['value']}" for a in report["backlog_age"]))
    return {"text": "\n".join(lines), "link": "dashboard"}


@lru_cache(maxsize=1)
def handbook():
    return Retriever(build_chunks(), local_only=True)


def support(service, user, issue):
    index = handbook()
    terms = re.findall(r"[a-z0-9-]{3,}", issue.lower())
    stop = set("the and with help how can for not working issue please what troubleshoot this that why does".split())
    terms = [t for t in terms if t not in stop]
    query = " ".join(terms)
    relevant = {key for key, score in index.keyword.search(query) if score > 0}
    hits = [c for c in index.search(query, k=3) if c.id in relevant][:2] if relevant else []
    refs = [compact(c.text, 260) for c in hits]
    cards = []
    if terms:
        matches, _ = service.search(user, TicketQuery(q=terms[0], status="resolved", limit=2))
        for row in matches:
            related = card(row)
            comments = service.comments(user, row["ticket_id"])
            if comments:
                related["excerpt"] = compact(comments[-1]["body"], 125)
            cards.append(related)
    return {"text": "", "issue": issue, "cards": cards, "offer": True,
            "sources": [c.id for c in hits], "_generate": (issue, refs)}


SECRET = r"\b(?:recovery codes?|backup codes?|one[- ]time (?:passwords?|codes?)|otps?|api keys?|private keys?|access tokens?)\b"
SECRET_VALUE = r"[\"'(]?(?:\d{4,8}\b|\d{3}[ -]\d{3}\b|(?=[\w-]*\d)(?=[\w-]*[a-z])[\w-]{8,})"
EXPOSED = [re.compile(p) for p in (
    # The secret itself: "OTP 482913", "my recovery code is ab12-cd34", "482913 is my OTP".
    SECRET + r"(?: code| number)?\s*[:=-]?\s*" + SECRET_VALUE,
    SECRET + r"[^.?!\n]{0,30}\b(?:is|was)\s*:?\s*" + SECRET_VALUE,
    r"\b\d{4,8} is (?:my|the|your) " + SECRET,
    # Sharing it: "can I send my OTP?", "my screenshot shows a recovery code".
    r"\b(?:can|should|may|could|shall) i (?:\w+ )?(?:share|send|attach|paste|upload|post|include|give)\b[^.?!\n]{0,40}" + SECRET,
    r"\b(?:screenshot|photo|picture|image|attachment)s?\b[^.?!\n]{0,20}\b(?:shows?|contains?|includes?|has|have|with)\b[^.?!\n]{0,20}" + SECRET,
)]


def exposes_secret(q):
    """True when lower-case text holds a secret or asks to share one. Naming one ("OTP not received") is fine."""
    return any(p.search(q) for p in EXPOSED)


def respond(engine, user, msg):
    service = TicketService(engine)
    text = msg.message
    q = text.lower()
    # Match the entire utterance so "hi, my VPN is down" still reaches support.
    social = " ".join(q.split()).strip(" .,!?:👋😊🙏")
    if re.fullmatch(r"(?:hi+|hey+|he+l+o+|hlo|good (?:morning|afternoon|evening))(?:[ ,]+(?:there|mastermind(?: ai)?|bot|friend))?", social):
        return {"text": "Hi! How can I help you today?"}
    if social in ("namaste", "namaskar", "kaise ho", "kya haal hai", "\u0928\u092e\u0938\u094d\u0924\u0947", "\u0915\u0948\u0938\u0947 \u0939\u094b", "\u0928\u092e\u0938\u094d\u0915\u093e\u0930"):
        return {"text": "Hello! How can I help you today?"}
    if exposes_secret(q):
        return {"text": "Keep that information private. Remove it from screenshots and messages before sharing. What error do you see without the sensitive details?"}
    if re.search(r"\b(?:guarantee|promise)\b.*\b(?:clos\w*|resolv\w*|fix\w*)\b", q):
        return {"text": "I can't guarantee a resolution time. Check the ticket activity for a confirmed update.", "link": "tickets"}
    if "preview" in q and re.search(r"\b(?:resolved|submitted|created|closed|done|confirmed|successful|changed)\b", q) and "?" in q:
        return {"text": "A preview alone makes no change. Check the confirmation result and the ticket's current status.", "link": "tickets"}
    if re.fullmatch(r"(?:(?:hi+|hey+|hello)[ ,]+)?how (?:are|r) (?:you|u)(?: doing)?", social):
        return {"text": "I'm doing well, thanks for asking! How are you?"}
    if social in ("fine", "good", "i'm good", "i am fine", "i'm fine", "doing well"):
        return {"text": "Glad to hear it! What can I help you with today?"}
    if social in ("thanks", "thank you", "thanks a lot", "thank you so much", "thx", "ty", "shukriya"):
        return {"text": "You're welcome! Let me know if you need anything else."}
    if social in ("bye", "goodbye", "see you", "bye bye"):
        return {"text": "Take care! I'm here if you need help later."}
    if social in ("help", "who are you", "what can you do", "can you help me", "i need help", "are you there"):
        return {"text": "I'm MasterMind AI. I can help you create or track a ticket, troubleshoot a problem, or find your way around the dashboard. What would you like to do?"}
    ids = re.findall(r"\bt-\d{3,9}\b", q)
    if len(ids) > 1:
        return {"text": "Please choose one ticket at a time."}
    key = ids[0].upper() if ids else msg.ticket
    if msg.ticket and not ids and re.search(r"\b(that ticket|it|this ticket)\b", q):
        service.get(user, key)
    if re.search(r"\bt-\d+\b", q) and not ids:
        return {"text": "Enter a ticket ID such as T-101."}
    if re.match(r"^(?:how|where|guide|help).*(?:dashboard|my profile|change my name|filters|find my tickets)", q):
        if "profile" in q or "my name" in q:
            return {"text": "Select your avatar, edit your profile, then save your changes.", "link": "profile"}
        return {"text": "Select a status or priority on the dashboard. Choose a count to see its tickets.",
                "link": "dashboard"}
    if q.startswith(("how do i ", "how can i ", "where do i ", "how to ")) and re.search(
            r"\b(assign|create|open|raise|close|update|delete|find|register|change)\b", q):
        if re.search(r"create|open|raise", q):
            return {"text": "Open New ticket, enter the issue, choose a category and priority, then submit.", "link": "tickets/new"}
        return {"text": "Open Tickets, select a ticket and use the available actions. Agents can assign and change status. Only admins can delete.", "link": "tickets"}
    start = re.search(r"\b(?:create|raise|open|file|submit|log|make)\s+(?:(?:me|a|an|new|support|helpdesk)\s+)*ticket\b", q)
    if start and not (ids and q.startswith("open ")):
        issue = re.sub(r"^(for|about|because|that|please)\b[\s:,-]*", "", text[start.end():].strip(" :,-.?"), flags=re.I)
        prefix = text[:start.start()].strip(" ,.-")
        if re.fullmatch(r"(?:can|could|would)?\s*(?:you)?\s*(?:please)?", prefix, re.I):
            prefix = ""
        return create(engine, user, msg, issue or prefix or msg.issue)
    if re.search(r"\b(urgency|how urgent|what priority|prioriti[sz]e|(?:recommend|suggest).*priority)\b", q):
        issue = service.get(user, key)["description"] if key else msg.issue
        level, reason = priority((issue or "") + " " + text)
        return {"text": f"Suggested priority: {level}. {reason}", "ticket": key}
    verb = re.match(r"(?:(?:can you|please|could you)\s+)*(close|resolve|update|change|set|mark|delete|assign|reopen)\b", q)
    if verb and not q.startswith("update me"):
        if not key:
            return {"text": "Which ticket? Include its ID in your request."}
        row = service.get(user, key)
        return {**change(engine, user, msg, row, verb[1]), "ticket": key}
    if re.search(r"\b(?:score|predict|calculate|estimate|check|assess|show)\b.*\b(?:risk|likelihood|probability)\b"
                 r"|\b(?:sla|breach)[ -]risk(?: score| calculator)?[?.!]*$", q) and not q.startswith(("what does", "what is")):
        if not has_role(user, "viewer"):
            raise forbidden("SLA risk scoring is available to viewers and support staff.")
        estimate = service.get(user, key)["estimate_hours"] if key else None
        return {"text": "Review the inputs and select Score the risk. This is an estimate, not a recorded breach.",
                "tool": "risk", "estimate": float(estimate) if estimate is not None else None, "ticket": key}
    policy = re.search(r"\b(handbook|sla targets?|first response|response deadlines?|triage|before closing|"
                       r"mark.*urgent|escalat\w*|reopened|good ticket|ticket intake|score means|trust the score|"
                       r"how (?:do|can) tickets arrive|when.*breach|what.*risk score)\b", q)
    if policy and not ids:
        index = handbook()
        query = re.sub(r"escalat\w*", "escalating escalate", q)
        ranked = index.search(query, k=3)
        found = {key for key, score in index.keyword.search(query) if score > 0}
        hits = [c for c in ranked if c.id in found][:1]
        if hits:
            return {"text": compact(hits[0].text, 600), "sources": [hits[0].id]}
        return {"text": "I couldn't find that policy in the support handbook."}
    if key and re.search(r"\b(troubleshoot|how (?:do i|can i|to) fix)\b", q):
        ticket = service.get(user, key)
        # Never send ticket content to the generative model. Use a controlled category cue only.
        topic = ticket["category_name"]
        cue = topic if topic in {"Network", "Software", "Hardware", "Billing", "Access & Accounts"} else "support"
        help_result = support(service, user, f"{cue} issue: " + re.sub(r"(?i)T-\d+", "", text))
        return {**help_result, "ticket": key}
    if ids or (key and re.search(r"\b(it|that ticket|this ticket|summary|summarize|status|assignee|updates?)\b", q)
               and "tickets" not in q):
        return details(service, user, service.get(user, key))
    if "summar" in q or "track a ticket" in q:
        return {"text": "Which ticket? Enter its ID, for example T-101."}
    if re.search(r"\b(dashboard|analytics|trends?|performance|overdue|breaches|breach|backlog|average|metrics|sla)\b", q):
        return dashboard(engine, user, q)
    if re.search(r"\btickets?\b|pending|assigned to me|how many", q):
        status = re.search(r"\b(pending|resolved|in progress|closed|new|open)\b", q)
        state = status[1].replace(" ", "_") if status else None
        level = re.search(r"\b(low|medium|high|critical)\b", q)
        assigned = "assigned to me" in q
        query = TicketQuery(limit=5, status=None if state == "open" else state, open_only=state == "open",
                            priority=level[1] if level else None, assignee_id=user["user_id"] if assigned else None,
                            reporter_id=user["user_id"] if not assigned and "my " in q else None)
        rows, count = service.search(user, query)
        return {"text": f"{count} matching tickets." + (" Showing the latest five." if count > 5 else ""),
                "cards": [card(t) for t in rows], "link": "tickets",
                "ticket": rows[0]["ticket_id"] if count == 1 else None}
    if q in ("cancel", "no", "never mind"):
        return {"text": "No change was submitted."}
    if q == "troubleshoot an issue":
        return {"text": "What is happening? Include the app or device and any error message, without private information."}
    issue = (msg.issue + "\n" + text)[-1000:] if msg.issue else text
    if msg.issue and re.search(r"didn't work|did not work|still broken|still not working", q):
        return create(engine, user, msg, issue)
    return support(service, user, issue)
