# Reading React and Angular: the same screen, three ways

Open ui/streamlit_app.py (our Streamlit Browse tab), TicketList.jsx (React) and ticket-list.component.ts (Angular).
All three show one page of tickets from GET /api/v1/tickets. For each question, write the line (or a few words) from each file.

| # | Question | Streamlit (ui/streamlit_app.py) | React (.jsx) | Angular (.ts) |
| --- | --- | --- | --- | --- |
| 1 | Where is the current offset kept between clicks? | `st.session_state.offset` (survives Streamlit's rerun) | `const [offset, setOffset] = useState(0)` | the component field `offset = 0` |
| 2 | Where is the API called, and with which address? | `api().list_page(...)` in `list_view()`; the client uses `API_BASE_URL` (default `http://127.0.0.1:8000`) + `/api/v1/tickets` | `fetch(`${API}?${params}`)` inside `useEffect`, `API = "http://127.0.0.1:8000/api/v1/tickets"` | `this.http.get<Page>("http://127.0.0.1:8000/api/v1/tickets", ...)` in `load()` |
| 3 | Where does the token go? | `ApiClient(token=st.session_state.get("token"))` sends `Authorization: Bearer <token>` | `headers: { Authorization: `Bearer ${token}` }` | `new HttpHeaders({ Authorization: `Bearer ${this.token}` })` |
| 4 | What happens on a 401? | `UiError` is caught in `main()`: the token is dropped and "Please log in again." is shown | `if (response.status === 401) return onLoggedOut();` | nothing special: the `error` callback shows the API's message |
| 5 | Where is an error shown to the person? | `st.error(str(error))` | `{error && <p className="error">{error}</p>}` | `<p class="error" *ngIf="error">{{ error }}</p>` |
| 6 | What makes the list load again after Next is clicked? | the button sets `st.session_state.offset`, then `st.rerun()` runs the whole script again | `setOffset(...)` changes state, and `useEffect` runs again because `offset` is in its dependency list | the click handler calls `load()` itself |
| 7 | Which field of the API's answer decides whether Next is enabled? | `page["next_offset"] is None` disables Next | `nextOffset === null` (from `body.next_offset`) | `page?.next_offset === null` |
| 8 | Changing the status filter: what else is reset, and why? | `on_change=reset_offset` sets offset to 0: page 3 of all tickets may not exist for one status | `setOffset(0)` in the `onChange` handler, same reason | `offset = 0; load()` in `ngModelChange`, same reason |

Last question: a browser app on http://localhost:5173 calls our API on http://127.0.0.1:8000. What must the API allow, and why doesn't Streamlit need it?

**Answer:** the API must allow the origin `http://localhost:5173` with CORS (the `Access-Control-Allow-Origin` header, the methods and the `Authorization` header), because the browser blocks a page from reading answers from another origin unless the server says so. Streamlit calls the API from its Python server, not from the browser, so no browser rule applies. Our API reads the allowed origins from `CORS_ORIGINS` (see `src/app/api/main.py`).
