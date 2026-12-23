// TicketList.jsx: a React component that shows the same page of tickets as our Streamlit Browse tab.
// For reading only (Module 16): you don't need Node.js to do the exercise in WORKSHEET.md.
import { useEffect, useState } from "react";

const API = "http://127.0.0.1:8000/api/v1/tickets";

export default function TicketList({ token, onLoggedOut }) {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [nextOffset, setNextOffset] = useState(null);
  const [status, setStatus] = useState("all");
  const [error, setError] = useState("");

  useEffect(() => {
    const params = new URLSearchParams({ limit: 10, offset });
    if (status !== "all") params.set("status", status);
    fetch(`${API}?${params}`, { headers: { Authorization: `Bearer ${token}` } })
      .then(async (response) => {
        const body = await response.json();
        if (response.status === 401) return onLoggedOut();
        if (!response.ok) throw new Error(body.error.message);
        setItems(body.items);
        setTotal(body.total);
        setNextOffset(body.next_offset);
        setError("");
      })
      .catch((e) => setError(e.message));
  }, [token, offset, status]);

  return (
    <section>
      <select value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
        {["all", "new", "in_progress", "resolved"].map((s) => <option key={s}>{s}</option>)}
      </select>
      {error && <p className="error">{error}</p>}
      <table>
        <tbody>
          {items.map((row) => (
            <tr key={row.ticket_id}>
              <td>{row.ticket_id}</td><td>{row.customer}</td><td>{row.estimate_hours}</td>
              <td>{row.opened_on}</td><td>{row.status}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>{items.length ? `${offset + 1}-${offset + items.length} of ${total}` : "Nothing found"}</p>
      <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 10))}>Previous</button>
      <button disabled={nextOffset === null} onClick={() => setOffset(nextOffset)}>Next</button>
    </section>
  );
}
