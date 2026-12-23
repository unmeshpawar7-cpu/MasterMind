# Module 3 | Ticket project
"""Sample rows for the Ticket triage app, as text, the way they arrive from a file."""
APP = "Ticket triage"
CLASS_NAME = "Ticket"
FIELDS = ['ticket_id', 'customer', 'estimate_hours', 'opened_on', 'status']

ROWS = [
    {"ticket_id": "T-101", "customer": "Asha", "estimate_hours": "2", "opened_on": "2026-12-10", "status": "new"},
    {"ticket_id": "T-102", "customer": "Ravi", "estimate_hours": "0.5", "opened_on": "2026-12-09", "status": "resolved"},
    {"ticket_id": "T-103", "customer": "Meera", "estimate_hours": "4", "opened_on": "2026-12-11", "status": "in_progress"},
    {"ticket_id": "T-104", "customer": "Kabir", "estimate_hours": "1.5", "opened_on": "2026-12-12", "status": "New"},
    {"ticket_id": "T-105", "customer": "Asha", "estimate_hours": "3", "opened_on": "2026-12-12", "status": "new"},
    {"ticket_id": "T-106", "customer": "Ravi", "estimate_hours": "two", "opened_on": "2026-12-13", "status": "new"},
    {"ticket_id": "T-107", "customer": "Meera", "estimate_hours": "1", "opened_on": "2026-12-13", "status": "waiting"},
    {"ticket_id": "T-108", "customer": "Kabir", "estimate_hours": "2", "status": "new"},
]

# The right answers, used by check_models.py
EXPECTED = {'valid': 5, 'errors': 3, 'counts': {'in_progress': 1, 'new': 3, 'resolved': 1}, 'attention': ['T-101', 'T-104', 'T-105'], 'total': 11.0, 'bad_ids': ['T-106', 'T-107', 'T-108']}
