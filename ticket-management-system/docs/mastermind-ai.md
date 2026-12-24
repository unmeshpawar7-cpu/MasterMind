# MasterMind AI

Open the mascot after signing in to the browser app. Try **Show my pending tickets**, **Summarize T-101** (if visible), **Assign it to me**, or **My VPN keeps disconnecting**. Choose **Create a ticket** to review the issue, category and suggested priority. Check the preview before selecting **Confirm**. Use **Cancel** to discard it. Type a follow-up such as **Everyone is blocked** to revise a draft.

## Run locally

Run the commands below from the ticket-management-system directory. Follow the [project setup](../README.md) for Python, a unique JWT_SECRET and the database. Keep the same working directory so the handbook and local SQLite file can be found. Do not reset an existing database.

1. Install [Ollama for Windows](https://docs.ollama.com/windows) or use the [installer for your OS](https://ollama.com/download). Start Ollama. If the service is already running, skip `ollama serve`.
2. In PowerShell, run `ollama pull llama3.2:3b`, then `ollama list`. The initial download requires internet access. Local inference works without a cloud API key.
3. Optionally add these settings to the ignored .env file. Use one installed local model. For alternatives, first pull `qwen2.5:7b` or `gemma3:4b` and then set OLLAMA_MODEL to the corresponding name.

```dotenv
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2:3b
OLLAMA_TIMEOUT=60
```

4. Start the app once. Stop any prior copy using this port before restarting.

```powershell
uv sync --frozen
uv run alembic upgrade head
uv run uvicorn app.api.main:app --host 127.0.0.1 --port 8011
```

5. Open [the app](http://127.0.0.1:8011/app/). Check the header of the chat for model availability. If offline, verify the exact tag with `ollama list`, check the app server's loopback address and restart the app after changing settings. For a low-memory machine, close other models before testing.

## How it works

- The original Module 21 viewer assistant at /api/v1/assistant/ask remains separate. The authenticated widget extends the same router. It uses the existing session, Module 20 handbook chunks and keyword index, Module 21 guardrails and v2 application services. No new package, cloud gateway or vector database is required.
- GET /api/v1/assistant/health checks Ollama's local model listing. POST /api/v1/assistant/chat accepts a message, optional UUID request_id, last ticket reference and a bounded issue description. Each NDJSON line contains a result, delta or completion flag. For integration retries, reuse the same request_id.
- The server routes common English requests using explicit intents. Ticket details, summaries, counts, trends, links and suggested writes come from controlled tools. The summary shows excerpts, recent actions and comments. Only clerks and admins can see internal notes. The dashboard uses real scoped data. The current database lacks reliable first-response timestamps, business hours and pause intervals. For SLA questions the assistant distinguishes handbook targets from recorded backlog ages.
- Troubleshooting uses the [Ollama chat API](https://docs.ollama.com/api/chat) over loopback with redirects and proxy environment settings disabled. It sends a bounded issue and up to two handbook excerpts. Related resolved tickets are retrieved under the signed-in user's permissions and displayed separately. Their bodies, comments and notes are never automatically forwarded to the model. Do not paste private information into questions. Pattern-based redaction cannot recognize every secret.
- Inference is limited to one request at a time per process, 2,048 context tokens and 100 generated tokens. Output is screened and streamed by line. Busy, offline or timed-out models leave deterministic tools operational. Model suggestions may be wrong. The model has no SQL, shell or write tools.
- POST /api/v1/assistant/confirm accepts only a signed preview token and boolean confirmed set to true. Previews are account-bound, expire after five minutes and include a fingerprint of the ticket snapshot for changes. The server checks the current role again. Agents may assign tickets or change status. Only admins may delete. Requesters may edit permitted fields on their own eligible tickets. Activity and an assistant_actions audit receipt commit together. Its composite key prevents replay by the same account and request ID. Separate new requests are distinct operations. Treat preview tokens as sensitive. They are signed, not encrypted.
- History is limited to five conversations of roughly 40 messages in the signed-in tab's memory. It survives navigation within the app and clears on refresh, logout or account change. Clear chat removes the current conversation. Minimize keeps a response running. Closing stops the stream and retains history. Cancelling the UI cannot reverse an already submitted write.
- For shared deployment, use the project's production settings, HTTPS, unique credentials and existing role controls. Keep Ollama private on the same host, enforce local-only models, review access to the audit table and apply deployment-specific resource limits.

## Verification

```powershell
uv sync --frozen --group e2e
$env:E2E_BROWSER_CHANNEL = "msedge"
.venv\Scripts\python -m pytest tests e2e -q
```

The browser suite uses installed Edge on this Windows machine. Tests use disposable databases. Leave TEST_DATABASE_URL unset unless it points to a dedicated throwaway test database.

## Change map

| Files | Purpose |
| --- | --- |
| src/app/api/assistant.py, src/app/api/mastermind.py | Existing router, health, streaming and confirmation |
| src/app/api/services/chat.py, chat_actions.py, tickets.py | Intent routing, permission-scoped reads, preview signing and atomic writes |
| src/app/llm/ollama_chat.py | Local asynchronous transport, model selection and safe streaming |
| src/app/schema.py, migrations/versions/20261222_b428731d9aa1_assistant_actions.py | Receipt table and reversible migration |
| src/app/web/index.html, js/app.js, js/mastermind.js, css/mastermind.css | Lazy mounting, widget, mascot, history, themes and responsive controls |
| tests/test_mastermind.py, e2e/test_mastermind_ui.py | Role, lifecycle, fallbacks, browser, mobile and accessibility checks |
| .env.example, README.md, docs/mastermind-ai.md | Configuration and operating guide |

## Assistant tools in chat

Viewers, agents and admins can choose **Ask assistant** for the original read-only question form, including example questions, source IDs, tool names, redactions and trace details. This widget uses the local tool gateway and local handbook embeddings even if a separate provider is configured for `/api/v1/assistant/ask`. The existing trace settings apply to these questions. Requesters use the permission-scoped chat and handbook search.

Use **SLA risk** or type **Score SLA risk for T-101**. Review the six inputs before scoring. The ticket supplies estimated hours when a ticket is specified. Other starting values are editable examples. The score estimates risk using the course history and does not establish a breach or change the ticket. On a new installation run these commands from ticket-management-system before scoring.

```powershell
uv run python -m app.ml.train
uv run python -m app.ml.evaluate
```
