"""Evaluate the handbook assistant (Module 20): a golden set, retrieval hits, faithfulness, and an LLM judge.

Run:  uv run python -m app.llm.evals           (uses LLM_PROVIDER from .env; offline stand-in by default)
"""
import json
from pathlib import Path

from app.llm.chunking import Chunk, build_chunks
from app.llm.client import get_llm, words
from app.llm.rag import ask
from app.llm.search import Retriever

GOLDEN = Path("data/golden.jsonl")
JUDGE = ("You are a strict grader. Decide whether the answer is fully supported by the extracts: every fact in it "
         'must appear in them. Reply with JSON only: {"faithful": true or false, "reason": "<one sentence>"}')


def load_golden(path: Path = GOLDEN) -> list[dict]:
    """One question per line: {"question", "doc", "must"} (given)."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def hit_rate(retriever: Retriever, golden: list[dict], k: int = 3) -> float:
    """Share of golden questions whose expected document is among the top k chunks."""
    # TODO 5: hits = number of items where item["doc"] is the .doc of any chunk in retriever.search(item["question"], k=k)
    #   return round(hits / len(golden), 3)
    hits = sum(any(c.doc == item["doc"] for c in retriever.search(item["question"], k=k)) for item in golden)
    return round(hits / len(golden), 3)


def faithfulness(answer: str, context: list[Chunk]) -> float:
    """A cheap check: the share of the answer's content words that appear in the extracts. 1.0 = nothing new."""
    # TODO 6: a = set(words(answer)); c = set of words(...) over every chunk's text
    #   if a is empty, return 1.0; else return round(len(a & c) / len(a), 3)
    a = set(words(answer))
    c = {w for chunk in context for w in words(chunk.text)}
    return 1.0 if not a else round(len(a & c) / len(a), 3)


def judge(llm, question: str, answer: str, context: list[Chunk]) -> dict:
    """LLM-as-judge: a second LLM call grades the first answer against the same extracts (given)."""
    extracts = "\n".join(f"[{c.id}] {c.text}" for c in context)
    reply = llm.complete(JUDGE, f"Extracts:\n{extracts}\n\nQuestion: {question}\n\nAnswer: {answer}")
    try:
        verdict = json.loads(reply.text.strip().strip("`").removeprefix("json").strip())
        return {"faithful": bool(verdict.get("faithful")), "reason": str(verdict.get("reason", ""))}
    except (json.JSONDecodeError, AttributeError):
        return {"faithful": False, "reason": "the judge's reply was not valid JSON"}


def run_evals(retriever: Retriever, llm, golden: list[dict], k: int = 3, show: bool = True) -> dict:
    """Every golden question through the whole pipeline (given). Prints one line per question and the averages."""
    rows = []
    for item in golden:
        answer, reply, chunks = ask(item["question"], retriever, llm, k=k)
        rows.append({
            "hit": any(c.doc == item["doc"] for c in chunks),
            "cited": any(s.split("#")[0] == item["doc"] for s in answer.sources),
            "keywords": all(m.lower() in answer.answer.lower() for m in item["must"]),
            "faithful": faithfulness(answer.answer, chunks),
            "judge": judge(llm, item["question"], answer.answer, chunks)["faithful"],
        })
        if show:
            r = rows[-1]
            print(f"{'Y' if r['hit'] else '-'} {'Y' if r['cited'] else '-'} {'Y' if r['keywords'] else '-'} "
                  f"{r['faithful']:.2f} {'Y' if r['judge'] else '-'}  {item['question']}")
    n = len(rows)
    summary = {key: round(sum(float(r[key]) for r in rows) / n, 3) for key in ("hit", "cited", "keywords", "faithful", "judge")}
    if show:
        print(f"\naverages over {n} questions: {summary}")
    return summary


def compare(blueprints: dict, retriever: Retriever, llm, golden: list[dict]) -> dict:
    """Side by side, like a playground: each blueprint is a dict of settings for run_evals, e.g. {"k": 1} (given)."""
    results = {name: run_evals(retriever, llm, golden, show=False, **settings) for name, settings in blueprints.items()}
    for name, summary in results.items():
        print(f"{name:<12}{summary}")
    return results


if __name__ == "__main__":
    llm = get_llm()
    print(f"model: {llm.name}\nhit cited keywords faithful judge  question")
    retriever, golden = Retriever(build_chunks()), load_golden()
    run_evals(retriever, llm, golden)
    print(f"\nretrieval hit rate at k=3: {hit_rate(retriever, golden)}")
    print("\nblueprints compared:")
    compare({"k=1": {"k": 1}, "k=3": {"k": 3}}, retriever, llm, golden)
