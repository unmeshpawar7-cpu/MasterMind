"""What the interactive API documentation shows: the guide at the top of /docs, the endpoint groups and the
Swagger UI settings. The endpoints themselves document their own inputs and outputs."""

DEV_ACCOUNTS = (
    ("admin", "admin-pass-1", "Admin: everything, including users and the data pipeline"),
    ("cleo", "cleo-pass-1", "Support agent: work on every ticket"),
    ("sam", "sam-pass-1", "Support agent"),
    ("vera", "vera-pass-1", "Viewer: read every ticket"),
    ("uma", "uma-pass-1", "Requester: own tickets only"),
)

TAGS = [
    {"name": "health", "description": "Is the server up? No sign-in needed."},
    {"name": "auth", "description": "OAuth2 password sign-in used by the **Authorize** button (form fields)."},
    {"name": "v2: public", "description": "The landing page's overview: totals, service categories and SLA targets. No sign-in and no ticket details."},
    {"name": "v2: auth and profile", "description": "Register, sign in and out, your profile and password."},
    {"name": "v2: tickets", "description": "Create, list, search, change, assign and delete tickets; comments and "
                                          "each ticket's history. Requesters see only their own tickets."},
    {"name": "v2: categories", "description": "Ticket categories. Everyone reads them; admins change them."},
    {"name": "v2: users", "description": "User management (admins) and the list of support agents."},
    {"name": "v2: dashboards and activity", "description": "Dashboard figures, ticket analytics, the admin "
                                                          "overview and the activity monitor."},
    {"name": "v2: data pipeline", "description": "Admins: run the ticket data pipeline, resume a failed run, "
                                                 "and read run history and rejected rows."},
    {"name": "v1: tickets", "description": "The course API contract (docs/api-spec-v1.md), unchanged."},
    {"name": "model", "description": "Module 19: score a ticket's risk of missing its SLA with the deployed model "
                                  "(train it first: `uv run python -m app.ml.train` then `app.ml.evaluate`)."},
    {"name": "summary", "description": "Module 23: the ticket summary (counts by status, estimate total, tickets needing attention). Viewers and clerks; built from docs/specs/summary.md."},
    {"name": "assistant", "description": "Module 21: ask about tickets or the support handbook. Read-only tools, "
                                      "prompt-injection refusal, personal data removed, cost budget and traces."},
]

SWAGGER_UI_PARAMETERS = {
    "persistAuthorization": True,       # stay signed in when the page reloads
    "displayRequestDuration": True,
    "docExpansion": "none",             # groups start collapsed
    "filter": True,                     # search box for endpoints
    "tryItOutEnabled": True,
    "defaultModelsExpandDepth": 0,
}

CONTACT = {"name": "Master Mind"}


def description(environment: str, training_accounts: bool = True) -> str:
    """The guide at the top of /docs. The development accounts are listed everywhere except in production,
    and not once the database has accounts of its own (then the training passwords no longer sign in)."""
    accounts = ""
    if environment != "prod" and not training_accounts:
        accounts = ("\n**Accounts:** sign in with one of this database's own accounts. The training accounts in "
                    "`config/users.json` no longer sign in, because this database has accounts of its own.\n")
    elif environment != "prod":
        rows = "\n".join(f"| `{user}` | `{password}` | {role} |" for user, password, role in DEV_ACCOUNTS)
        accounts = ("\n**Development accounts** (created by `uv run python -m app.seed`; training passwords, "
                    "never used in production):\n\n| Username | Password | Can do |\n| --- | --- | --- |\n"
                    f"{rows}\n")
    return f"""Ticket Management System API. Designed & developed by **Master Mind**.

### Test the API in three steps
1. Select the green **Authorize** button below this guide, enter a username and password, and select
   **Authorize** again. You stay signed in until you select **Logout** or the token expires.
2. Open a group below, pick an endpoint and select **Execute**. Request bodies come with a working example.
3. Sign in as another account to see what each role may do: a refused request returns 403.
{accounts}
### Good to know
- **Two versions:** `/api/v2` is the ticket management API. `/api/v1` is the course contract and stays as published.
- **Sign in without the button:** `POST /api/v2/auth/login` returns `access_token`; send it as
  `Authorization: Bearer <token>`.
- **Errors** always look like `{{"error": {{"code": "...", "message": "...", "details": [...]}}}}`.
  Invalid input is 422 with one detail per field.
- **Lists** take `limit` and `offset` and return `total` and `next_offset`.
- **Other formats:** [ReDoc](/redoc) for reading, and [openapi.json](/openapi.json) to import into Postman or
  another client. The web app is at [/app](/app/).
"""
