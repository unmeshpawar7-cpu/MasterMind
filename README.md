# MasterMind Ticket Management System

This guide explains the whole project in simple English. Read it to understand the application, run it on your
computer and present it with confidence.

**In a hurry?** Read [Project overview](#1-project-overview), [AI integration](#8-ai-integration-rag-mcp--llm) and the
[Presentation preparation guide](#17-presentation-preparation-guide).

**Source code on GitHub:** [repository](https://github.com/unmeshpawar7-cpu/MasterMind) ·
[`app` branch](https://github.com/unmeshpawar7-cpu/MasterMind/tree/app)

| File or folder | What is in it |
| --- | --- |
| [ticket-management-system/](ticket-management-system/) | The application: web app, API, database code, data pipeline, AI, tests |
| [ai_training/](ai_training/) | Optional scripts that build our own version of the chat model |
| [presentation/MasterMind_Ticket_Management_System_Final.pptx](presentation/MasterMind_Ticket_Management_System_Final.pptx) | The current presentation (12 slides, with speaker notes) |
| [presentation/MasterMind_Ticket_Management_System_Updated.pptx](presentation/MasterMind_Ticket_Management_System_Updated.pptx) | The previous version (9 slides), kept for reference |
| [presentation/MasterMind_Ticket_Management_System.pptx](presentation/MasterMind_Ticket_Management_System.pptx) | The older presentation, kept for reference |

## Contents

1. [Project overview](#1-project-overview)
2. [Key features](#2-key-features)
3. [Technology stack](#3-technology-stack)
4. [Application architecture](#4-application-architecture)
5. [Project folder structure](#5-project-folder-structure)
6. [Application modules](#6-application-modules)
7. [Dashboard explanation](#7-dashboard-explanation)
8. [AI integration: RAG, MCP & LLM](#8-ai-integration-rag-mcp--llm)
9. [End-to-end workflow](#9-end-to-end-workflow)
10. [API documentation](#10-api-documentation)
11. [Database structure](#11-database-structure)
12. [Installation and setup guide](#12-installation-and-setup-guide)
13. [Environment variables](#13-environment-variables)
14. [AI workflow explanation](#14-ai-workflow-explanation)
15. [Common issues and troubleshooting](#15-common-issues-and-troubleshooting)
16. [Future enhancements](#16-future-enhancements)
17. [Presentation preparation guide](#17-presentation-preparation-guide)

---

## 1. Project overview

**What is it?** MasterMind is a web application for support tickets. A *ticket* is a record of one problem or request,
for example "My laptop will not power on".

**What problem does it solve?** In many teams, requests arrive by email, spreadsheets and other tools. Nobody can see
the full list, tickets get forgotten, and files contain duplicates and mistakes. MasterMind puts everything in one
place:

| Problem | What MasterMind does |
| --- | --- |
| Requests are scattered | One shared list for all tickets |
| Imported files contain errors | Checks every row and keeps bad rows aside with the reason |
| Nobody sees late tickets | A live dashboard marks tickets that are late or nearly late |
| Answers depend on who you ask | An AI assistant searches the support handbook and shows its source |

**What is the main purpose?** At any moment, the team can see what is open, who owns it and what is close to missing
its deadline.

**Current state:** the application works and is tested on local computers. It is **not deployed** to a server yet.

---

## 2. Key features

| Feature | In simple words |
| --- | --- |
| **Support portal** | A public start page with a help search and links to raise a ticket. It works without JavaScript. |
| **Accounts and sign-in** | Users can register, sign in, sign out and change their password. Signing out makes the old sign-in token useless. |
| **Four roles** | Requester, Viewer, Support agent and Admin. Each role can do everything the role before it can, plus more. |
| **Create and edit tickets** | A ticket has a title, description, category and priority. The app gives it an ID, starting at `T-1000`. |
| **Search and filters** | Find tickets by text, status, priority, category, assignee and more. Results can be sorted and come in pages. |
| **Assignment and status** | Support agents choose who works on a ticket and update its status. |
| **Comments** | The requester and the support team talk on the ticket itself. |
| **Activity history** | The app records who changed what and when. The history stays even if the ticket is deleted. |
| **SLA tracking** | SLA (service level agreement) is the promised time to resolve a ticket. Each open ticket is on track, at risk or breached. Admins can edit the target hours. |
| **Dashboard** | Shows counts, charts, SLA status and recent activity. Click a number to see exactly the tickets it counts. |
| **Admin tools** | Admins manage users, categories and SLA targets, and can view all activity. |
| **Data pipeline** | Loads tickets from CSV or JSON files. It checks each row, skips duplicates and explains every rejected row. |
| **MasterMind AI chat** | Answers questions about tickets and policies, suggests troubleshooting steps and prepares tickets. It saves a change only after you press **Confirm**. |
| **Ask assistant** | A question form inside the chat for viewers, agents and admins. It answers from the handbook and ticket data and shows its sources. |
| **SLA-risk score** | A small machine-learning model estimates the risk that a ticket will miss its deadline. It learned from course example data. |
| **MCP server** | Lets outside AI apps read ticket data and the handbook through three safe, read-only tools. |
| **Light and dark theme** | A switch at the top of the page changes the colours. |
| **Second client (Streamlit)** | A small extra screen, written in Python, that uses version 1 of the API. |
| **Health checks and metrics** | Addresses that tell a monitoring tool whether the app is running and how fast it is. |

---

## 3. Technology stack

| Technology | Purpose | Where it is used |
| --- | --- | --- |
| **HTML, CSS, JavaScript** | The web app. No framework and no build step. | `src/app/web/` |
| **Streamlit** | Small second client | `ui/streamlit_app.py` |
| **Python 3.12** | Main programming language | The whole backend |
| **FastAPI** and **uvicorn** | FastAPI defines the API; uvicorn is the server that runs it | `src/app/api/` |
| **Pydantic** | Checks that incoming data has the right shape | `src/app/api/v2/schemas.py` |
| **SQLAlchemy Core** | Talks to the database from Python | `src/app/schema.py`, `src/app/api/repositories/` |
| **Alembic** | Creates and updates database tables step by step (*migrations*) | `migrations/` |
| **SQLite** | Simple database in one file, for development | `db/dev.db` |
| **PostgreSQL** | Full database server, for a production-style setup | Set with `DATABASE_URL` |
| **PyJWT** | Creates and checks sign-in tokens | `src/app/api/security.py` |
| **pandas, Polars, Pandera** | Read, clean and check ticket files | `src/app/etl/`, the data modules in `src/app/` |
| **Ollama** | Runs a language model on your own computer | `src/app/llm/ollama_chat.py` |
| **MCP SDK** | Offers our tools to outside AI apps | `src/app/llm/mcp_server.py` |
| **Anthropic and OpenAI clients** | Optional: connect *Ask assistant* requests to a real model | `src/app/llm/client.py` |
| **scikit-learn, MLflow** | Train the SLA-risk model and record the training runs | `src/app/ml/` |
| **pytest** | Automated tests | `tests/` |
| **Playwright, axe-core** | Tests in a real browser, including accessibility checks | `e2e/` |
| **Prometheus client, OpenTelemetry** | Metrics and request tracing | `src/app/observability.py` |
| **Docker, Docker Compose** | Optional: run the app and PostgreSQL in containers | `Dockerfile`, `compose.yaml` |
| **GitHub Actions** | Runs checks after pushes to `main` and `TEST1`, and on pull requests | `.github/workflows/ci.yml` |
| **uv** | Installs Python and all packages | `pyproject.toml`, `uv.lock` |

Paths in this guide are inside `ticket-management-system/` unless they say otherwise. `.github/` is in the project root.

---

## 4. Application architecture

The browser never talks to the database. It sends requests to the backend, and the backend checks them, applies the
rules and reads or writes the data.

```mermaid
flowchart LR
    subgraph Clients
        WEB["Web app<br/>HTML, CSS, JavaScript"]
        PORTAL["Support portal<br/>made on the server"]
        ST["Streamlit client<br/>API version 1"]
    end

    subgraph Backend["FastAPI backend"]
        R["Routers<br/>receive and check requests"]
        S["Services<br/>rules and permissions"]
        REPO["Repositories<br/>database queries"]
        AI["AI assistant"]
        ML["SLA-risk model"]
        PIPE["Data pipeline"]
    end

    FILES["Ticket files<br/>CSV and JSON"]
    DB[("SQLite or PostgreSQL")]
    OLLAMA["Ollama<br/>local language model"]

    WEB -->|"HTTP and JSON"| R
    PORTAL -->|HTTP| R
    ST -->|"HTTP and JSON"| R
    FILES --> PIPE
    R --> PIPE --> DB
    R --> S --> REPO --> DB
    R --> AI --> S
    R --> ML
    AI --> OLLAMA
```

### The three layers

| Layer | Job | Example |
| --- | --- | --- |
| **Router** | Receives the request and checks its format | "The title must have at least 3 characters" |
| **Service** | Applies the rules and permissions | "A requester may not change the status" |
| **Repository** | Runs the database query | "Get the ticket with ID T-101" |

This split keeps each part small. For example, a new permission rule changes a service, not the database queries.

### How the frontend talks to the backend

1. The user signs in. The server returns a *token*, a signed text that proves who the user is. It lasts 30 minutes.
2. The web app sends this token with every request.
3. The backend checks the token and reads the user's **current** role from the database.
4. The backend answers in JSON, a simple text format for data.

There are two API versions. **Version 2** (`/api/v2`) serves the web app. **Version 1** (`/api/v1/tickets`) is a smaller,
older contract that still works. The Streamlit client uses it.

---

## 5. Project folder structure

```text
MasterMind/
├── README.md                     this guide
├── presentation/                 the PowerPoint files
├── ai_training/                  optional: build our own chat model for Ollama
├── .github/workflows/ci.yml      automatic checks on GitHub
└── ticket-management-system/     the application
    ├── src/app/
    │   ├── api/                  the API
    │   │   ├── main.py           creates the application
    │   │   ├── v1.py             version 1 of the ticket API
    │   │   ├── v2/routers/       version 2: tickets, users, dashboard, pipeline and more
    │   │   ├── services/         rules and permissions
    │   │   ├── repositories/     database queries
    │   │   ├── security.py       passwords and tokens
    │   │   ├── sla.py            on track, at risk or breached
    │   │   └── portal.py         the public support pages
    │   ├── web/                  the web app
    │   │   └── js/views/         one JavaScript file per screen
    │   ├── etl/                  the data pipeline
    │   ├── llm/                  AI: handbook search, tools, safety checks, MCP, Ollama
    │   ├── ml/                   the SLA-risk model
    │   ├── schema.py             all database tables
    │   └── seed.py               creates demo accounts and demo data
    ├── ui/                       the Streamlit client
    ├── migrations/               database changes, one file per step
    ├── data/handbook/            the support handbook that the AI searches
    ├── data/inbox/               sample ticket files for the pipeline
    ├── prompts/                  instructions given to the assistant's model
    ├── config/users.json         demo accounts (local use only)
    ├── tests/                    unit and API tests
    ├── e2e/                      browser tests
    ├── docs/                     detailed technical documents
    ├── .env.example              example settings
    └── pyproject.toml, uv.lock   packages and their exact versions
```

---

## 6. Application modules

| Module | What it does | Main files |
| --- | --- | --- |
| **Portal** | Public pages at `/` and `/help`: help search, services and resolution targets | `api/portal.py` |
| **Accounts and security** | Registration, sign-in, sign-out, profile, passwords, roles | `api/security.py`, `services/auth.py` |
| **Tickets** | Create, list, search, edit, assign, comment, delete, history | `services/tickets.py` |
| **Dashboard** | Calculates counts, charts, SLA status and analytics | `services/dashboard.py`, `api/sla.py` |
| **Administration** | Users, categories, SLA targets, activity monitor | `services/users.py`, `services/categories.py` |
| **Data pipeline** | Loads ticket files safely | `etl/runner.py`, `etl/stages.py` |
| **MasterMind AI chat** | Understands the request, reads tickets, prepares changes | `services/chat.py`, `services/chat_actions.py` |
| **Ask assistant** | Answers read-only questions with sources | `api/assistant.py`, `llm/agent.py` |
| **SLA-risk model** | Trains the model and scores a ticket | `ml/`, `api/scoring.py` |
| **MCP server** | Offers three read-only tools to outside AI apps | `llm/mcp_server.py` |

`services/` and `api/` here mean `src/app/api/services/` and `src/app/api/`.

### Roles and permissions

| Action | Requester | Viewer | Support agent | Admin |
| --- | :---: | :---: | :---: | :---: |
| Create a ticket | Yes | Yes | Yes | Yes |
| See own tickets | Yes | Yes | Yes | Yes |
| Edit own ticket until it is closed (title, description, category, priority) | Yes | Yes | Yes | Yes |
| See all tickets | No | Yes | Yes | Yes |
| Use *Ask assistant* and *SLA risk* | No | Yes | Yes | Yes |
| Change status, assign, edit or comment on any ticket | No | No | Yes | Yes |
| Delete tickets | No | No | No | Yes |
| Manage users, categories, SLA targets and the pipeline | No | No | No | Yes |

In the code, the roles are named `user`, `viewer`, `clerk` and `admin`.

### How the data pipeline works

```mermaid
flowchart LR
    F["CSV or JSON file"] --> E["1. Extract<br/>read the file"]
    E --> V["2. Validate<br/>clean and check every row"]
    V -->|"good rows"| L["3. Load<br/>save all rows or none"]
    V -->|"bad rows"| X["Rejected rows<br/>rule and reason"]
    L --> C["4. Reconcile<br/>compare the counts"]
```

- If the same file is sent twice, the pipeline recognises its content and skips it.
- If too much of the file is bad, the *quality gate* blocks the load.
- If a run fails, an admin can resume it from the last finished stage.

---

## 7. Dashboard explanation

Open it at <http://127.0.0.1:8000/app/#/dashboard> after signing in.

| Part of the page | What it shows |
| --- | --- |
| **My work** | *Assigned to me*, *Overdue* and *Waiting on me*, for the signed-in agent. Requesters see cards for their own tickets. Viewers do not have this part. |
| **Period** | Today, 7 days, 30 days, 90 days, all time or your own dates |
| **Filters** | Status, priority, category, assignee and customer |
| **Overview** | Eight numbers: total, open, in progress, pending, resolved, closed, high priority (unresolved) and assigned to me (unresolved) |
| **SLA** | How many unresolved tickets are breached, at risk or on track |
| **Charts** | Tickets by status and by priority |
| **Recent activity** | The latest changes |
| **Ticket analytics** | Average and median time to resolve, created and resolved tickets, workload, first response time, top customers, categories and age of open tickets |

### Important metrics

| Metric | Meaning |
| --- | --- |
| **Open** | New tickets that nobody has started. The database calls this status `new`. |
| **Unresolved** | Open, in progress and pending tickets together |
| **Breached** | The SLA time has passed and the ticket is still unresolved |
| **At risk** | Less than 20% of the SLA time is left |
| **Median time to resolve** | The middle value: half of the tickets were faster, half were slower |
| **Small line on a card** | The last seven days |
| **Arrow on a card** | Change compared with the period just before |

Default SLA targets: **Critical 4 hours, High 8 hours, Medium 24 hours, Low 72 hours**.

### What users can do here

- Click any number to open exactly the tickets it counts.
- Share a filtered view: the filters are part of the page address.
- Create a ticket, refresh the data or open the AI chat.

The page refreshes itself every 60 seconds. A requester sees only their own tickets.

---

## 8. AI integration: RAG, MCP & LLM

> **The most important point:** these are three separate things. The web chat uses RAG, and it uses the LLM for
> troubleshooting. The web chat does **not** use MCP. MCP is a separate entrance for outside AI apps.

```mermaid
flowchart TD
    Q["User asks in the web chat"] --> G{"Safety check"}
    G -->|"trick or private data"| NO["Refused"]
    G -->|"safe"| I{"Rules in the code<br/>pick the path"}
    I -->|"How do I fix this?"| H1["RAG: search the handbook"]
    I -->|"What is the policy?"| H2["RAG: search the handbook"]
    I -->|"Show, count or change tickets"| T["Ticket functions<br/>with the user's permissions"]
    H1 --> LLM["LLM in Ollama<br/>writes the steps"]
    LLM --> O["Output check"]
    O --> A["Answer"]
    H2 -->|"handbook text and source"| A
    T -->|"live data"| A
    T -->|"change requested"| P["Preview"]
    P -->|"user presses Confirm"| DB[("Database")]

    EXT["Outside AI app"] --> MCP["MCP server"]
    MCP --> TOOLS["3 read-only tools"]
    TOOLS --> RES["Ticket data or handbook text"]
```

### RAG (Retrieval-Augmented Generation)

- **What it means:** first find trusted text, then build the answer from it. It is like an open-book exam.
- **Why we use it:** a language model does not know our support rules and may guess. RAG ties the answer to our handbook.
- **How it works:** the app cuts documents into small pieces, finds the pieces that match the question and uses them for
  the answer.
- **How it is implemented here:**
  1. The handbook has 6 files in `data/handbook/`. The app cuts them into 12 pieces, called *chunks*.
  2. It searches in two ways: by the same words (*BM25*) and by similar text (*TF-IDF vectors*).
  3. It joins both result lists and puts the best pieces first.
  4. For a policy question, the chat shows the handbook text and its source. For troubleshooting, it gives the text to the LLM.
  5. The search runs inside the app. There is no separate vector database.
- **Example:** ask *"What do I need before escalating to engineering?"* The chat answers *"Escalate to engineering only
  with steps to reproduce, the customer impact and any error messages..."* and shows the source `sd-04-escalation#1`.
- **Code:** `llm/chunking.py`, `llm/search.py`, `llm/rag.py`

### LLM (Large Language Model)

- **What it means:** a program that learned from a very large amount of text. It reads a question and writes an answer.
- **Why we use it:** it can turn a problem description and handbook text into clear steps.
- **How it works:** it receives instructions, the problem and the handbook text, then writes the answer piece by piece.
- **How it is implemented here:**
  1. The model runs on the same computer through Ollama, so the chat needs no cloud key.
  2. The app prefers our own model, `ticketbot-english:csv1`. If it is not installed, the app uses `llama3.2:3b`.
  3. In the chat, the LLM only writes troubleshooting steps. The code chooses the path and handles tickets.
  4. The LLM has no access to the database and cannot change a ticket.
  5. If Ollama is off, the chat shows basic steps instead. Ticket and policy questions still work.
- **Example:** write *"My VPN keeps disconnecting"*. The app searches the handbook, the LLM writes a few steps, and the
  app checks each line before showing it.
- **Code:** `llm/ollama_chat.py`, `api/mastermind.py`

### MCP (Model Context Protocol)

- **What it means:** a standard way for AI apps to use tools from other programs. Think of it as a USB port for AI apps.
- **Why we use it:** any AI app that supports MCP can read our ticket data without special code for each app.
- **How it works:** the AI app starts our MCP server, asks which tools it has and calls one when needed.
- **How it is implemented here:** the server offers three tools. None of them can change data.

  | Tool | What it returns |
  | --- | --- |
  | `count_by_status` | How many tickets have a given status |
  | `get_record` | One ticket, for example `T-101` |
  | `search_handbook` | The three best handbook pieces |

- **Example:** an outside AI app gets the question *"How many tickets are new?"* It calls `count_by_status` with `new` and
  receives, for example, `{"status": "new", "count": 16}`.
- **Try it:** `uv run python -m app.llm.mcp_client` starts the server, lists the tools and calls two of them.
- **Take care:** the MCP server has no sign-in. It runs only on your own computer and reads the database in your settings.
- **Code:** `llm/mcp_server.py`, `llm/mcp_client.py`, `llm/tools.py`

Many MCP apps use settings in this form to start a server. Replace the path with your own:

```json
{
  "mcpServers": {
    "ticket-desk": {
      "command": "uv",
      "args": ["run", "--directory", "C:/path/to/MasterMind/ticket-management-system",
               "python", "-m", "app.llm.mcp_server"]
    }
  }
}
```

### The "Ask assistant" form

This form is inside the chat, for viewers, agents and admins. It uses the same three read-only tools **directly in
Python, not through MCP**.

- **From the web form:** it always uses the `offline` stand-in. This is a set of rules, **not** an LLM.
- **From the API** (`POST /api/v1/assistant/ask`): it uses the provider in `LLM_PROVIDER`. This can be `offline`,
  `anthropic` or `openai` (also for Ollama and other compatible servers). A real model may choose which of the three
  read-only tools to call, up to four steps per question.

### The SLA-risk model

This is classic machine learning, not an LLM. It takes six inputs, such as urgency and queue size, and returns a score
from 0 to 1. It learned from 600 course example tickets. On the test part of that data it caught 92% of late tickets; a
simple rule caught 54%. About 4 in 10 of its warnings were right. It has not been tested on real support data.

---

## 9. End-to-end workflow

**Example:** Uma's VPN stops working.

1. **Sign in.** Uma signs in at `/app/`. The server checks the password and returns a token for 30 minutes.
2. **Create.** Uma fills in the ticket form or tells the AI chat about the problem. The chat shows a preview, and Uma
   presses **Confirm**.
3. **Save.** The backend checks the token, the role and the data. It saves the ticket and its first history entry
   together. The SLA clock starts.
4. **Assign.** Cleo, a support agent, sees the ticket on the dashboard and takes it.
5. **Work.** Cleo changes the status to *In progress*. They discuss the problem in comments. Cleo can ask the AI chat for
   a policy or for troubleshooting steps.
6. **Track.** Uma follows the status, comments and history on the ticket page. The dashboard shows whether it is on time.
7. **Resolve.** Cleo sets the status to *Resolved*, then *Closed*. The SLA check stops, and the history stays.

```mermaid
sequenceDiagram
    actor U as Uma (requester)
    participant W as Web app
    participant A as FastAPI backend
    participant D as Database
    U->>W: Fill in the ticket form
    W->>A: POST /api/v2/tickets with the token
    A->>A: Check token, role and data
    A->>D: Save ticket and history together
    D-->>A: Saved
    A-->>W: 201 Created with the new ticket
    W-->>U: Show the ticket page
```

### Ticket status

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> InProgress: an agent starts work
    InProgress --> Pending: wait
    Pending --> InProgress: continue
    InProgress --> Resolved: fixed
    Resolved --> Closed: finished
    Resolved --> InProgress: reopened
    Closed --> [*]
    InProgress: In progress
```

This is the **usual** order. *Wait* means the team needs more information. The app does not force this order: a support agent can choose any status. A requester cannot change
the status.

Tickets can also arrive from files. In that case the pipeline checks and saves them (see
[How the data pipeline works](#how-the-data-pipeline-works)).

---

## 10. API documentation

An API is the set of addresses that programs use to talk to the backend. The API documentation page lists **52 operations**.
When the app is running, open <http://127.0.0.1:8000/docs> to read and try them. Select **Authorize** first and sign in.

The tables below show the important ones. The full reference is in
[ticket-management-system/docs/api.md](ticket-management-system/docs/api.md).

**Methods:** `GET` reads, `POST` creates or starts something, `PATCH` changes some fields, `PUT` sets values and `DELETE`
removes.

### Accounts

| Method | Endpoint | Purpose | Who |
| --- | --- | --- | --- |
| POST | `/api/v2/auth/register` | Create a requester account | Everyone |
| POST | `/api/v2/auth/login` | Sign in and get a token | Everyone |
| POST | `/api/v2/auth/logout` | Sign out | Signed in |
| GET, PATCH | `/api/v2/auth/me` | Read or change your profile | Signed in |
| POST | `/api/v2/auth/me/password` | Change your password | Signed in |

### Tickets

| Method | Endpoint | Purpose | Who |
| --- | --- | --- | --- |
| GET | `/api/v2/tickets` | List, search and filter | Signed in (requesters: own tickets) |
| POST | `/api/v2/tickets` | Create a ticket | Signed in |
| GET | `/api/v2/tickets/{ticket_id}` | Read one ticket | Signed in (requesters: own tickets) |
| PATCH | `/api/v2/tickets/{ticket_id}` | Change a ticket | Owner (some fields) or agent |
| DELETE | `/api/v2/tickets/{ticket_id}` | Delete a ticket | Admin |
| POST | `/api/v2/tickets/{ticket_id}/assign` | Assign or unassign | Agent |
| GET, POST | `/api/v2/tickets/{ticket_id}/comments` | Read or add comments | Read: anyone who can see the ticket. Add: owner or agent |
| GET | `/api/v2/tickets/{ticket_id}/activity` | Read the history | Anyone who can see the ticket |

### Dashboard and administration

| Method | Endpoint | Purpose | Who |
| --- | --- | --- | --- |
| GET | `/api/v2/dashboard` | Counts, SLA, charts, recent activity | Signed in |
| GET | `/api/v2/dashboard/analytics` | Trends, workload, time to resolve | Signed in |
| GET | `/api/v2/sla-targets` | Read the SLA targets | Signed in |
| PUT | `/api/v2/sla-targets` | Change the SLA targets | Admin |
| GET | `/api/v2/activity` | Changes on all tickets | Admin |
| GET, POST | `/api/v2/users` | List or create users | Admin |
| GET, PATCH | `/api/v2/users/{user_id}` | Read or change a user | Admin |
| GET | `/api/v2/categories` | List categories | Signed in |
| POST | `/api/v2/categories` | Create a category | Admin |
| PATCH, DELETE | `/api/v2/categories/{category_id}` | Change or delete a category | Admin |

### Data pipeline (admin only)

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/v2/pipeline/sources` | Files that can be loaded |
| GET, POST | `/api/v2/pipeline/runs` | List runs or start one |
| GET | `/api/v2/pipeline/runs/{run_id}/rejections` | Rejected rows with reasons |
| POST | `/api/v2/pipeline/runs/{run_id}/resume` | Continue a failed run |

### AI and scoring

| Method | Endpoint | Purpose | Who |
| --- | --- | --- | --- |
| GET | `/api/v1/assistant/health` | Is the local model ready? | Signed in |
| POST | `/api/v1/assistant/chat` | Send a message to the chat | Signed in |
| POST | `/api/v1/assistant/confirm` | Save a change after its preview | Signed in; the role is checked again |
| POST | `/api/v1/assistant/ask` | Ask a read-only question | Viewer and above |
| GET | `/api/v1/assistant/usage` | Today's usage and cost | Admin |
| POST | `/api/v1/tickets/score` | Get an SLA-risk score | Viewer and above |

### System

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | Is the app running? |
| GET | `/health/ready` | Can the app reach the database? |
| GET | `/metrics` | Numbers for monitoring tools (Prometheus format) |

### Examples

#### 1. Sign in

```http
POST /api/v2/auth/login
Content-Type: application/json

{"username": "uma", "password": "<password>"}
```

```json
{"access_token": "<token>", "token_type": "bearer", "expires_in": 1800,
 "user": {"user_id": 5, "username": "uma", "full_name": "Uma User", "role": "user"}}
```

The real `user` object has a few more fields. Send the token with every later request.

#### 2. Create a ticket

```http
POST /api/v2/tickets
Authorization: Bearer <token>
Content-Type: application/json

{"title": "VPN is down", "description": "It stops after five minutes", "priority": "high", "category_id": 3}
```

Answer: `201 Created`

```json
{"ticket_id": "T-1000", "title": "VPN is down", "description": "It stops after five minutes",
 "customer": "Uma User", "estimate_hours": 0.0, "opened_on": "2026-12-23", "status": "new", "priority": "high",
 "notes": null, "category": {"category_id": 3, "name": "Network"},
 "reporter": {"user_id": 5, "username": "uma", "full_name": "Uma User"}, "assignee": null, "comment_count": 0,
 "created_at": "2026-12-23T13:09:40Z", "updated_at": "2026-12-23T13:09:40Z"}
```

#### 3. An action that is not allowed

A requester tries to change the status:

```http
PATCH /api/v2/tickets/T-1000
Authorization: Bearer <token>
Content-Type: application/json

{"status": "closed"}
```

Answer: `403 Forbidden`

```json
{"error": {"code": "forbidden", "message": "You cannot change status on this ticket"}}
```

#### 4. Ask the assistant (viewer and above)

```http
POST /api/v1/assistant/ask
Authorization: Bearer <token>
Content-Type: application/json

{"question": "How quickly must an urgent ticket get a first response?", "local_only": true}
```

```json
{"answer": "Urgent tickets need a first response within 1 hour and normal tickets within 8 working hours.",
 "sources": ["sd-02-sla#1"], "tools": ["search_handbook"], "redacted": [], "trace_id": "8b598368de94",
 "model": "offline-agent-stand-in", "prompt_version": "v1", "cached": false, "cost": 0.000285, "latency_ms": 0}
```

`local_only: true` uses the offline stand-in. The `cost` here is only an example calculation; nothing is paid.

### Common error codes

| Code | Meaning |
| --- | --- |
| 400 | The request makes no sense, for example nothing to change |
| 401 | Not signed in, or the token has expired |
| 403 | Signed in, but not allowed |
| 404 | Not found, or you may not see it |
| 409 | Conflict, for example the username is taken |
| 413 | The request is too large |
| 422 | A field is missing or wrong, or the chat refused the message |
| 429 | Too many wrong passwords; wait and try again |
| 503 | A part is not ready, for example the database or the risk model |

---

## 11. Database structure

**Technology:** SQLite for development (one file, `db/dev.db`) or PostgreSQL for a production-style setup. The same code
works with both. The tables are defined in `src/app/schema.py` and created by 10 migrations.

```mermaid
erDiagram
    customers ||--o{ tickets : has
    categories |o--o{ tickets : groups
    users |o--o{ tickets : "reports or is assigned"
    tickets ||--o{ ticket_comments : has
    users ||--o{ ticket_comments : writes
    users |o--o{ ticket_activity : "makes changes"
    users |o--o{ pipeline_runs : starts
    pipeline_runs ||--o{ pipeline_rejections : "sets aside"

    tickets {
        string ticket_id PK
        int customer_id FK
        int category_id FK
        int reporter_id FK
        int assignee_id FK
        string title
        string status
        string priority
        datetime created_at
    }
    users {
        int user_id PK
        string username
        string role
        string password_hash
        boolean is_active
    }
    ticket_activity {
        int activity_id PK
        string ticket_id
        int actor_id FK
        string action
        string old_value
        string new_value
    }
```

*PK* (primary key) identifies a row. *FK* (foreign key) points to a row in another table.

| Table | Purpose |
| --- | --- |
| `tickets` | The main table: one row per ticket |
| `customers` | Customer names, stored once |
| `users` | Accounts, roles and hashed passwords |
| `categories` | Ticket groups, such as Hardware or Network |
| `ticket_comments` | The conversation on each ticket |
| `ticket_activity` | The history of every change |
| `sla_targets` | Hours to resolve for each priority, if an admin changed them |
| `pipeline_runs` | One row per file load, with counts and a log |
| `pipeline_rejections` | Rejected rows with the rule and the reason |
| `assistant_actions` | Changes confirmed in the AI chat. It stops the same request from being saved twice. |
| `worklogs` | Work hours from a second sample source, used to practise comparing data |

### Important fields

| Field | Purpose |
| --- | --- |
| `tickets.ticket_id` | `T-000` to `T-999` for imported tickets; `T-1000` and up for tickets created in the app |
| `tickets.status` | `new`, `in_progress`, `pending`, `resolved` or `closed` |
| `tickets.priority` | `low`, `medium`, `high` or `critical` |
| `tickets.reporter_id` | Who raised the ticket. Requesters see tickets by this field. |
| `tickets.assignee_id` | Who works on it. It can be empty. |
| `tickets.created_at` | Start of the SLA clock |
| `users.password_hash` | A one-way code made from the password. The password itself is never stored. |
| `users.tokens_valid_after` | Tokens made before this time are refused, for example after sign-out |

### Relationships worth knowing

- One customer has many tickets. A ticket always has one customer.
- Deleting a ticket deletes its comments, but **not** its history. This is why `ticket_activity` has no foreign key to
  `tickets`.
- Users are switched off, not deleted, so old tickets and comments keep their author.

---

## 12. Installation and setup guide

### Prerequisites

| Needed | Why |
| --- | --- |
| [Git](https://git-scm.com/) | Download the project |
| [uv](https://docs.astral.sh/uv/) | Installs Python 3.12 and all packages |
| A current browser | Use the web app |
| [Ollama](https://ollama.com/download) (optional) | Real LLM answers in the chat |
| PostgreSQL (optional) | Use it instead of SQLite |

You do **not** need Node.js. The commands below work in PowerShell and in Bash.

### Step 1. Clone the project

The current version is on the `app` branch. You need access to the repository.

```bash
git clone -b app https://github.com/unmeshpawar7-cpu/MasterMind.git
cd MasterMind/ticket-management-system
```

Run **all** the next commands from the `ticket-management-system` folder.

### Step 2. Install the dependencies

```bash
uv sync
```

### Step 3. Create your settings file

```bash
cp .env.example .env
uv run python -c "import secrets; print(secrets.token_hex(32))"
```

The second command prints a random text. Open `.env` and paste it after `JWT_SECRET=`. Never share or commit `.env`.

### Step 4. Set up the database

> **Only for a new database.** `app.load` resets the tickets. It refuses when the app was already used, but skip this step
> anyway if you already have data to keep.

```bash
uv run alembic upgrade head
uv run python -m app.load
uv run python -m app.seed
uv run python -m app.seed --history
```

| Command | What it does |
| --- | --- |
| `alembic upgrade head` | Creates the tables |
| `app.load` | Loads 30 sample tickets |
| `app.seed` | Creates the demo accounts and categories |
| `app.seed --history` | Optional: adds demo tickets, up to about 200, so the dashboard looks full |

To use PostgreSQL, create an empty database and set `DATABASE_URL` in `.env` before this step.

### Step 5. Start the backend and the frontend

```bash
uv run uvicorn app.api.main:app --port 8000
```

This one command starts **both**. The backend also serves the web app, so there is no separate frontend server. Press
`Ctrl+C` to stop it.

### Step 6. Open the application

| Address | Page |
| --- | --- |
| <http://127.0.0.1:8000/> | Support portal |
| <http://127.0.0.1:8000/app/> | Web app |
| <http://127.0.0.1:8000/docs> | API documentation |

**Demo accounts, for local use only:**

| Username | Password | Role |
| --- | --- | --- |
| `admin` | `admin-pass-1` | Admin |
| `cleo` | `cleo-pass-1` | Support agent |
| `vera` | `vera-pass-1` | Viewer |
| `uma` | `uma-pass-1` | Requester |

These passwords are public training data. Never use these accounts on a shared server. With `APP_ENV=prod` the app does not
create them; there, make the first admin with `uv run python -m app.seed --admin <username>`.

### Optional steps

#### Turn on the local LLM

Install and start Ollama, then download the model once:

```bash
ollama pull llama3.2:3b
```

Restart the app. The chat header should show **Online** and the model name. To build our own model, see
[ai_training/README.md](ai_training/README.md).

#### Turn on the SLA-risk score

Train the model once:

```bash
uv run python -m app.ml.train
uv run python -m app.ml.evaluate
```

#### Start the Streamlit client

Use a second terminal, while the app runs on port 8000. Then open <http://localhost:8501>.

```bash
uv run streamlit run ui/streamlit_app.py --server.headless true
```

#### Load a sample file through the pipeline

```bash
uv run python -m app.etl run data/raw/tickets_batch_2026-12-15.csv
uv run python -m app.etl runs
```

This file has 40 rows. On fresh demo data the pipeline accepts 30 and rejects 10, so it is a good example to show. It also
updates some sample tickets, so use it only with demo data. Admins can do the same on the **Pipeline** page.

#### Run the tests

```bash
uv run pytest
```

For the browser tests, install the browsers once and then run them:

```bash
uv run --group e2e playwright install chromium firefox
uv run --group e2e pytest e2e
```

#### Use Docker

The project has a `Dockerfile` and a `compose.yaml` for the app with PostgreSQL. The steps are in the
[application README](ticket-management-system/README.md). We did not test this path while writing this guide.

---

## 13. Environment variables

Settings live in `ticket-management-system/.env`. Start from `.env.example`. Only `JWT_SECRET` is required.

| Variable | Example or default | Meaning |
| --- | --- | --- |
| `JWT_SECRET` | `<at least 32 random characters>` | **Required.** Signs the sign-in tokens |
| `DATABASE_URL` | empty = SQLite, or `postgresql://<user>:<password>@localhost:5432/<database>` | Which database to use |
| `APP_ENV` | `dev` | `dev`, `staging` or `prod`. `prod` hides the API pages, turns off registration and refuses unsafe settings |
| `TOKEN_MINUTES` | `30` | How long a sign-in lasts |
| `ALLOW_REGISTRATION` | `true` | Can people create their own account? |
| `LOGIN_MAX_FAILURES` | `5` | Wrong passwords for one username from one network address before a pause |
| `LOGIN_WINDOW_SECONDS` | `900` | Length of that time window, in seconds |
| `MAX_BODY_BYTES` | `1048576` | Largest request, in bytes (1 MB) |
| `LOG_LEVEL` | `INFO` | How much detail is logged |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Address of Ollama. It must be on the same computer. |
| `OLLAMA_MODEL` | `ticketbot-english:csv1` | Chat model. If it is missing, the app uses `llama3.2:3b`. |
| `OLLAMA_TIMEOUT` | `60` | Seconds to wait for the model |
| `LLM_PROVIDER` | `offline` | For the *ask* API: `offline`, `anthropic` or `openai` |
| `LLM_MODEL` | `<model name>` | Model for that provider |
| `LLM_BASE_URL` | `<server address>` | Address of an OpenAI-compatible server |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` | `<your key>` | Only for that provider |
| `LLM_DAILY_BUDGET` | `1.0` | Daily spending limit for the *ask* API |
| `MODEL_PATH` | `models/final.joblib` | File of the SLA-risk model |
| `DB_PASSWORD` | `<password>` | Only for Docker Compose |

A minimal `.env`:

```dotenv
JWT_SECRET=<paste your random text here>
DATABASE_URL=
LLM_PROVIDER=offline
```

**Safety rule:** never put real keys, passwords or tokens in Git, slides, screenshots or chat messages.

---

## 14. AI workflow explanation

### Example A: a troubleshooting question in the web chat

*"My VPN keeps disconnecting"*

| Step | What happens |
| --- | --- |
| 1. User query | The web app sends the message with the user's token. |
| 2. Safety check | The app refuses attempts to trick the AI and messages that seem to contain private data. |
| 3. Choose the path | Rules in the code see a troubleshooting question. The LLM does not choose. |
| 4. Information retrieval (RAG) | The app finds up to two handbook pieces. It also looks for similar resolved tickets that the user may see. |
| 5. Context preparation | The app joins its instructions, the problem and the handbook pieces. Similar tickets are shown to the user but **not** sent to the LLM. |
| 6. LLM processing | The local model writes short steps. |
| 7. Output check | The app checks each line before it appears. |
| 8. Tool execution through MCP | **Not used here.** The web chat does not use MCP. |
| 9. Final response | The user sees the steps and the handbook source. |

### Example B: a change in the web chat

*"Create a ticket for my laptop screen flickers and I cannot work"*

1. The rules in the code see a request to create a ticket. The LLM is not used.
2. The app prepares a title, category and priority and shows a **preview**. Nothing is saved yet.
3. The user presses **Confirm** within five minutes.
4. The backend checks the user's role again and saves the ticket and its history.

### Example C: a question from an outside AI app through MCP

*"How many tickets are new?"*

1. The outside AI app starts our MCP server and reads the list of tools.
2. Its own LLM decides to call `count_by_status` with `new`.
3. Our server checks the input, reads the database and returns the number.
4. The outside app writes the final answer.

### Who uses what?

| Entry point | RAG | LLM | MCP |
| --- | :---: | :---: | :---: |
| Chat: troubleshooting | Yes | Yes, local | No |
| Chat: policy question | Yes (search only) | No | No |
| Chat: ticket questions and changes | No | No | No |
| *Ask assistant* form in the chat | Yes | No, offline stand-in | No |
| *Ask* API with a real provider | Yes | Yes | No |
| Outside AI app | Through `search_handbook` | The app's own LLM | Yes |

---

## 15. Common issues and troubleshooting

| Problem | Likely reason | What to do |
| --- | --- | --- |
| `uv` is not recognised | uv is not installed, or the terminal is old | Install uv and open a new terminal |
| Sign-in fails with a server error | `JWT_SECRET` is missing or too short | Follow [Step 3](#step-3-create-your-settings-file) and restart |
| "no such table" | The database was not created | Run `uv run alembic upgrade head` |
| Demo accounts do not work | The accounts were not created | Run `uv run python -m app.seed` |
| Port 8000 is already in use | Another program, or an old copy of the app, uses it | Stop it, or use `--port 8010` |
| Suddenly signed out | The token expired after 30 minutes, or you signed out in another window | Sign in again |
| "Too many" failed sign-ins (429) | Five wrong passwords in 15 minutes | Wait up to 15 minutes |
| The dashboard shows few tickets | The period is too short | Choose **90 days** or **All time** |
| The chat says it is offline | Ollama is not running, or the model is missing | Start Ollama and check with `ollama list` |
| Streamlit cannot reach the API | The app is not running on port 8000 | Start the app first. For another port, set `API_BASE_URL` in that terminal. |
| The first AI answer is slow | The model must load into memory first | Ask one question before the demo. In our test the first answer took 23 seconds, later ones about 6. |
| The AI gives a weak or unrelated answer | The handbook is small and the model is small | Check the source. Use a question from the [demo script](#demo-script-about-4-minutes). |
| SLA-risk score gives 503 | The model file does not exist | Run `app.ml.train`, then `app.ml.evaluate` |
| `/docs` gives 404 | `APP_ENV=prod` hides it | Use `APP_ENV=dev` on your computer |
| Files are not found | Wrong folder | Run commands from `ticket-management-system` |
| The pipeline says "skipped" | The same file was loaded before | This is correct behaviour |
| Strange characters or encoding errors on Windows | Python does not use UTF-8 | In PowerShell run `$env:PYTHONUTF8 = "1"` first |

---

## 16. Future enhancements

These features do **not** exist today. They are ideas for later.

| Idea | Why it would help |
| --- | --- |
| Deploy to a cloud server | Real users could try it |
| Email notifications | People would hear about updates and late tickets |
| File attachments on tickets | Users could add screenshots and logs |
| Single sign-on (SSO) | Users could sign in with their company account |
| Larger handbook | Better and more complete AI answers |
| Train the risk model on real tickets | Scores would fit a real support team |
| Pause the SLA clock while a ticket is pending | Fairer SLA numbers |
| Automatic escalation of late tickets | Less manual follow-up |
| Connect the web chat to tools through MCP | One shared way to use tools |
| Shared store for sign-in limits and AI budget | Needed when several servers run at the same time |

---

## 17. Presentation preparation guide

### Plan for the 12 slides

Plan about 1.5 to 2 minutes per slide, plus the demo and questions. Every slide has speaker notes in PowerPoint.

| Slide | Topic | Main message |
| ---: | --- | --- |
| 1 | Introduction | One shared queue for every support ticket |
| 2 | Problem and solution | Four problems, four answers |
| 3 | Architecture and technology | One backend serves every screen and owns every rule |
| 4 | Landing page and sign-in | Help is open to everyone; tickets need an account |
| 5 | Dashboard | The whole desk at a glance |
| 6 | Admin page | People, work and targets in view |
| 7 | New ticket | One short form creates a ticket |
| 8 | Core functions and roles | From a new ticket to a full history |
| 9 | RAG, MCP and LLM | What each one really does here |
| 10 | End-to-end workflow | What the user, the backend and the AI do |
| 11 | Security, integrations, future | What works, what does not and what is next |
| 12 | Conclusion, demo and GitHub links | A working, tested application |

### How to introduce the project (30 seconds)

> "Support requests often arrive by email, spreadsheets and other tools, so nobody sees the full picture. MasterMind puts
> all tickets in one place. Users raise tickets, agents solve them, and a live dashboard shows what is late. An AI
> assistant finds policies, suggests fixes and prepares tickets, but a person always confirms the change."

### How to explain the architecture

Use one sentence for each part, from left to right:

1. "People use a web app in the browser."
2. "The web app talks to one FastAPI backend."
3. "In the backend, routers check the request, services apply the rules, and repositories read and write data."
4. "The data is in SQLite for development or PostgreSQL for a production-style setup."
5. "The AI and the data pipeline are parts of the same backend."

### How to demonstrate the dashboard

1. Sign in as `admin` and choose **90 days**.
2. Point to **My work**: "This is what I must do now."
3. Click a number, for example **High priority**: "Every number opens its tickets."
4. Go back and scroll to **SLA**: "Breached tickets are already late."
5. Show one chart in **Ticket analytics**.

### How to explain the ticket lifecycle

> "A ticket starts as Open. An agent takes it and it becomes In progress. If we need information, it is Pending. When the
> problem is fixed, it is Resolved, and then Closed. Every step is saved in the history. This is the usual order, but an
> agent can choose any status, for example to reopen a ticket."

### How to explain RAG, MCP and LLM

| Term | Say this | Compare it with |
| --- | --- | --- |
| **RAG** | "First look it up in our handbook, then answer." | An open-book exam |
| **LLM** | "It writes troubleshooting steps in clear language." | A helpful writer without access to the ticket database |
| **MCP** | "It lets outside AI apps use our read-only tools." | A USB port |

**Do not say:** "The chat uses MCP", "The AI changes tickets on its own" or "Every answer comes from the LLM". These
statements are wrong for this application.

### Demo script (about 4 minutes)

**Before you start:**

1. Start the app and Ollama, and sign in as `admin`.
2. Send *"My VPN keeps disconnecting"* to the chat once, so that the model is loaded.
3. [Load the sample file](#load-a-sample-file-through-the-pipeline) once, so that there is a run to show.

| Step | Do this | Say this |
| ---: | --- | --- |
| 1 | Open the dashboard and click a number | "The number and the list always match." |
| 2 | Open a ticket and its **History** tab | "Here we see who changed what." |
| 3 | Ask the chat: *"What do I need before escalating to engineering?"* | "The answer comes from our handbook, with its source." |
| 4 | Write: *"Create a ticket for my laptop screen flickers and I cannot work"*. Then press **Confirm** | "The AI prepares it. A person decides." |
| 5 | Open **Pipeline** and select the run you prepared | "Every rejected row has a reason." |

**Backup plan:** if Ollama does not work, steps 1 to 5 still work, because none of them needs the LLM. If the app does not
start, use the screenshots on slides 4 to 8 and 10.

### Questions you may be asked

#### General

| Question | Suggested answer |
| --- | --- |
| Is it in production? | No. It runs and is tested on local computers. Deployment is the next step. |
| How is it different from a spreadsheet? | It has roles, history, SLA tracking, checked imports and a live dashboard. |
| Did you measure time or cost savings? | Not yet. We need a pilot with real users to measure that. |
| Is the data in the demo real? | No. It is demo data and demo accounts. |

#### Technology

| Question | Suggested answer |
| --- | --- |
| Why FastAPI? | It is a Python framework, checks input automatically and creates the API documentation for us. |
| Why no React or Angular? | The screens work well with plain JavaScript modules. There is no build step and less to maintain. |
| Why two databases? | SQLite needs no setup, so development is easy. PostgreSQL is better when many people work at the same time. |
| Why two API versions? | Version 1 is an older contract that still works for its clients. Version 2 has the full features. |
| How did you test it? | 531 automated tests passed on SQLite and on PostgreSQL 18, and 80 browser tests passed in Microsoft Edge. GitHub Actions is also set up to test Chromium and Firefox. |
| What if saving fails halfway? | The ticket and its history are saved in one transaction: both or neither. |

#### Security

| Question | Suggested answer |
| --- | --- |
| How are passwords stored? | As salted hashes (PBKDF2). We cannot read the original password. |
| Can a user see other people's tickets? | A requester cannot. The server checks this on every request, not only in the screen. |
| What happens after many wrong passwords? | After five failures in 15 minutes, sign-in for that username is paused from that network address. The real owner can still sign in from another one. |
| What if an admin changes someone's role? | The old token stops working, and the new role applies at the next sign-in. |

#### AI

| Question | Suggested answer |
| --- | --- |
| Which model do you use? | A local model in Ollama. In our demo it is `llama3.2:3b`. The app can also use our own `ticketbot-english:csv1`. |
| Does ticket data go to the cloud? | Not from the chat; its model runs on the same computer. If someone sets up a cloud provider for the *ask* API, those questions go to that provider. Known patterns such as phone numbers and emails are hidden first. |
| Can the AI change or delete a ticket on its own? | No. In the chat, the LLM has no tools: the app prepares a change, the user confirms it and the server checks the role again. In the *ask* API, the tools can only read. |
| How do you reduce wrong answers? | We search our handbook first, show the source and check the output. Answers can still be wrong, so people should check them. |
| Where is your vector database? | We do not need one for 12 pieces of text. The search runs inside the app. |
| Where is MCP used? | In a separate server for outside AI apps. It has three read-only tools. The web chat does not use it. |
| Why not use MCP in the chat? | The chat runs inside the same backend, so it can call the code directly. MCP is useful for programs outside it. |
| What is prompt injection, and how do you handle it? | It is a text that tries to trick the AI into ignoring its rules. We refuse known patterns, and the LLM has no power to change data. |
| How good is the risk model? | On course test data it caught 92% of late tickets; a simple rule caught 54%. About 4 in 10 warnings were right. It is not tested on real tickets. |

#### Difficult details

| Question | Suggested answer |
| --- | --- |
| The handbook says the SLA clock pauses. Does the app do that? | No. The handbook is a sample policy text. In the app, the clock runs from creation until the ticket is resolved. |
| Is SLA about the first response or about resolving? | The dashboard's SLA is the time to **resolve**. The handbook also gives a target for the **first response**. The dashboard shows first response time as a separate chart. |
| Are late tickets escalated automatically? | No. The dashboard shows them. Automatic escalation is a future idea. |

### Final checklist

- [ ] The app starts, and `/health/ready` shows `"status": "ok"`.
- [ ] The dashboard shows demo data for 90 days.
- [ ] Ollama is running, and the chat header says **Online**.
- [ ] I can explain slide 9 (RAG, MCP and LLM) without reading it.
- [ ] I know what is **not** built yet (see [Future enhancements](#16-future-enhancements)).
- [ ] No real passwords, keys or customer data are on the screen.

### Where to read more

| Document | Topic |
| --- | --- |
| [Application README](ticket-management-system/README.md) | All commands and settings |
| [docs/architecture.md](ticket-management-system/docs/architecture.md) | Layers and security design |
| [docs/logic.md](ticket-management-system/docs/logic.md) | How each feature works |
| [docs/api.md](ticket-management-system/docs/api.md) | Every endpoint |
| [docs/database.md](ticket-management-system/docs/database.md) | Tables and migrations |
| [docs/pipeline.md](ticket-management-system/docs/pipeline.md) | The data pipeline |
| [docs/mastermind-ai.md](ticket-management-system/docs/mastermind-ai.md) | The AI chat |
