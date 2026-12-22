"""Split the handbook into chunks the retriever can find (Module 20)."""
import re
from dataclasses import dataclass
from pathlib import Path

HANDBOOK = Path("data/handbook")


@dataclass
class Chunk:
    id: str        # "<doc>#<n>", n from 1
    doc: str       # the file name without .md
    text: str      # "<doc title> - <section heading>: <section text>"


def load_docs(folder: Path = HANDBOOK) -> dict[str, str]:
    """Every .md file in the folder, by name (given)."""
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted(folder.glob("*.md"))}


def chunk_markdown(doc: str, text: str, max_words: int = 80, overlap: int = 15) -> list[Chunk]:
    """One chunk per "## " section, with the document title in front so each chunk makes sense on its own.

    A section longer than max_words is cut into windows of max_words words that overlap by `overlap` words.
    """
    # TODO 1: title = the text after "# " on the first line.
    #   Split the rest on lines that start with "## "; for each section: heading = its first line,
    #   body = the remaining lines joined with spaces. Cut the body's words into windows:
    #   start at 0, take max_words, then move on by max_words - overlap, until the end.
    #   Each window becomes Chunk(id=f"{doc}#{n}", doc=doc, text=f"{title} - {heading}: {window}"), n counting from 1.
    lines = text.strip().splitlines()
    title = lines[0].lstrip("# ").strip()
    chunks: list[Chunk] = []
    for section in re.split(r"^## ", "\n".join(lines[1:]), flags=re.M)[1:]:
        heading, *body = section.strip().splitlines()
        tokens = " ".join(line.strip() for line in body).split()
        start = 0
        while True:
            window = tokens[start:start + max_words]
            chunks.append(Chunk(f"{doc}#{len(chunks) + 1}", doc, f"{title} - {heading.strip()}: {' '.join(window)}"))
            if start + max_words >= len(tokens):
                break
            start += max_words - overlap
    return chunks


def build_chunks(folder: Path = HANDBOOK) -> list[Chunk]:
    """All chunks of all documents (given)."""
    return [c for doc, text in load_docs(folder).items() for c in chunk_markdown(doc, text)]
