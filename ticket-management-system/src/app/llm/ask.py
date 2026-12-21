"""Ask the handbook from the terminal (Module 20).  uv run python -m app.llm.ask "your question" """
import sys

from app.llm.chunking import build_chunks
from app.llm.client import get_llm
from app.llm.rag import ask, to_json
from app.llm.search import Retriever

if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How quickly must an urgent ticket get a first response?"
    llm = get_llm()
    answer, reply, chunks = ask(question, Retriever(build_chunks()), llm)
    print(f"question: {question}")
    print(f"retrieved: {[c.id for c in chunks]}")
    print(f"answer: {to_json(answer)}")
    print(f"model: {reply.model} · input tokens: {reply.input_tokens} · output tokens: {reply.output_tokens}")
