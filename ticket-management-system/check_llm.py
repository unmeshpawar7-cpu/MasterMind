"""Self-checker for the Module 20 lab: chunks, hybrid search, the prompt, structured answers and evals.

Run from the repository root:  export PYTHONPATH=src && uv run python check_llm.py
It always uses the offline stand-in (no key, no cost, same result every time), whatever LLM_PROVIDER says.
"""
import json
import os
import sys

EXPECTED = json.loads(r"""{"docs": 6, "golden": 8, "chunks": 12, "first_id": "sd-01-intake#1", "first_text": "Ticket intake - How tickets arrive: Customers open tickets by email, phone or the help portal. Phone tickets are typed in by the agent during the call. Every ticket gets an ID starting with T.", "top1": ["sd-03-triage#2", "sd-03-triage#2", "sd-04-escalation#1", "sd-06-model#1", "sd-05-closing#2", "sd-06-model#1", "sd-04-escalation#2", "sd-05-closing#1"], "first_answer": {"answer": "Mark a ticket urgent when a customer cannot work at all, when data may be lost, or when many customers report the same problem.", "sources": ["sd-03-triage#2"], "confident": false}, "hit3": 1.0, "summary": {"hit": 1.0, "cited": 0.625, "keywords": 0.625, "faithful": 0.875, "judge": 0.875}}""")
os.environ["EMBED_PROVIDER"] = "local"
passed = 0
total = 7


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def attempt(label, fn):
    try:
        return fn()
    except NotImplementedError as err:
        todo(f"{label}: {err}" if str(err) in label else f"{label}: finish {err} first")
    except Exception as err:  # noqa: BLE001
        todo(f"{label}: {type(err).__name__}: {str(err).splitlines()[0] if str(err) else ''}")
    return None


def finish():
    print(f"\n{passed} of {total} checks passed.")
    if passed == total:
        print('\nDone. Try  uv run python -m app.llm.ask "..."  and  uv run python -m app.llm.evals  with your provider.')
    sys.exit(0 if passed == total else 1)


print("Checking your handbook assistant\n")
try:
    from app.llm import chunking as C, evals as E, rag as R, search as S
    from app.llm.client import OfflineLLM, Reply
    docs = C.load_docs()
    golden = E.load_golden()
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: {type(err).__name__}: {err}. Did you run  uv add anthropic openai  and copy src/app/llm/ and data/ from the kit?")
    finish()

if len(docs) == EXPECTED["docs"] and len(golden) == EXPECTED["golden"]:
    ok(f"Step 1: {len(docs)} handbook documents and {len(golden)} golden questions found")
else:
    todo(f"Step 1: expected {EXPECTED['docs']} documents in data/handbook/ and {EXPECTED['golden']} lines in data/golden.jsonl")


def check_chunks():
    chunks = C.build_chunks()
    if len(chunks) != EXPECTED["chunks"] or chunks[0].id != EXPECTED["first_id"] or chunks[0].text != EXPECTED["first_text"]:
        return todo(f"TODO 1: expected {EXPECTED['chunks']} chunks, the first {EXPECTED['first_id']}: '{EXPECTED['first_text'][:60]}...'")
    long = "# T\n\n## H\n" + " ".join(f"w{i}" for i in range(100))
    parts = C.chunk_markdown("x", long, max_words=40, overlap=10)
    if [p.id for p in parts] != ["x#1", "x#2", "x#3"] or not parts[1].text.startswith("T - H: w30 "):
        return todo("TODO 1: a 100-word section with max_words=40, overlap=10 should give x#1..x#3; x#2 starts at w30")
    ok(f"TODO 1: {len(chunks)} chunks, each with its document title; long sections become overlapping windows")


def check_hybrid():
    fused = S.hybrid([("a", 9), ("b", 5), ("c", 1)], [("c", 0.9), ("a", 0.8), ("d", 0.1)], k=3)
    if fused != [("a", 0.0325), ("c", 0.0323), ("b", 0.0161)]:
        return todo(f"TODO 2: on the small example expected [('a', 0.0325), ('c', 0.0323), ('b', 0.0161)], got {fused}")
    retriever = S.Retriever(C.build_chunks())
    top = [retriever.search(g["question"], k=1)[0].id for g in golden]
    if top != EXPECTED["top1"]:
        return todo(f"TODO 2: top chunk per golden question should be {EXPECTED['top1']}, got {top}")
    ok("TODO 2: reciprocal rank fusion of keyword and vector search; golden questions find the expected chunks")


def check_prompt():
    chunks = C.build_chunks()[:2]
    p = R.build_prompt("Why?", chunks)
    want = "\n".join(["Handbook extracts:", f"[{chunks[0].id}] {chunks[0].text}", f"[{chunks[1].id}] {chunks[1].text}", "", "Question: Why?"])
    if p != want:
        return todo("TODO 3: 'Handbook extracts:', one '[id] text' line per chunk, an empty line, then 'Question: ...'")
    ok("TODO 3: the prompt numbers every extract by its ID, then asks the question")


class Flaky:
    name = "flaky"

    def __init__(self, replies):
        self.replies, self.calls = list(replies), 0

    def complete(self, system, user, temperature=0.0, max_tokens=600):
        self.calls += 1
        return Reply(self.replies.pop(0), self.name)


def check_ask():
    retriever = S.Retriever(C.build_chunks())
    q = golden[0]["question"]
    answer, reply, chunks = R.ask(q, retriever, OfflineLLM())
    if not isinstance(answer, R.Answer) or answer.model_dump() != EXPECTED["first_answer"]:
        return todo(f"TODO 4: with the offline stand-in expected {EXPECTED['first_answer']}, got {answer}")
    good = json.dumps({"answer": "ok", "sources": [chunks[0].id, "made-up#9"], "confident": True})
    flaky = Flaky(["Sure! Here is the answer: ...", "```json\n" + good + "\n```"])
    a2, _, _ = R.ask(q, retriever, flaky)
    if flaky.calls != 2 or a2.sources != [chunks[0].id]:
        return todo("TODO 4: after broken JSON, retry once; keep only sources that were given")
    broken = Flaky(["no", "still no"])
    a3, _, _ = R.ask(q, retriever, broken)
    if a3 != R.FALLBACK or broken.calls != 2:
        return todo("TODO 4: after two broken replies, return FALLBACK (and don't call a third time)")
    ok("TODO 4: a validated JSON answer with sources; one retry on broken JSON, then a safe fallback")


def check_hits():
    got = E.hit_rate(S.Retriever(C.build_chunks()), golden, k=3)
    if got != EXPECTED["hit3"]:
        return todo(f"TODO 5: hit rate at k=3 should be {EXPECTED['hit3']}, got {got}")
    one = E.hit_rate(S.Retriever(C.build_chunks()), golden, k=1)
    ok(f"TODO 5: retrieval hit rate {got} at k=3 ({one} at k=1)")


def check_faithful():
    chunk = C.Chunk("x#1", "x", "Payment runs happen every Tuesday and Friday.")
    if E.faithfulness("Payment runs happen on Tuesday and Friday.", [chunk]) != 1.0:
        return todo("TODO 6: an answer using only the extract's words should score 1.0")
    if E.faithfulness("Payment runs happen every Monday.", [chunk]) != 0.8:
        return todo("TODO 6: 'Payment runs happen every Monday.' should score 0.8 (4 of its 5 content words are in the extract)")
    summary = E.run_evals(S.Retriever(C.build_chunks()), OfflineLLM(), golden, show=False)
    if summary != EXPECTED["summary"]:
        return todo(f"TODO 6: offline evals expected {EXPECTED['summary']}, got {summary}")
    ok(f"TODO 6: faithfulness works; offline evals {summary}")


attempt("TODO 1, chunking", check_chunks)
attempt("TODO 2, hybrid search", check_hybrid)
attempt("TODO 3, the prompt", check_prompt)
attempt("TODO 4, structured answer", check_ask)
attempt("TODO 5, retrieval hit rate", check_hits)
attempt("TODO 6, faithfulness", check_faithful)
finish()
