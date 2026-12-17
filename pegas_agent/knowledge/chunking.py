"""Split a Markdown fact sheet into retrieval chunks."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Chunk:
    """One searchable section of a source file."""

    chunk_index: int
    title: str
    heading: str
    text: str


def chunk_markdown(filename: str, raw: str) -> list[Chunk]:
    """Split ``raw`` on ``##`` headings.

    A preamble before the first ``##`` is its own chunk when it has text.
    ``###`` lines stay inside the current section. An empty string yields
    no chunks. A missing ``#`` title falls back to the file stem with
    hyphens replaced by spaces.
    """
    if raw.strip() == "":
        return []
    lines = raw.splitlines()
    title = _title(filename, lines)
    sections = _sections(lines, title)
    chunks: list[Chunk] = []
    for heading, body in sections:
        text = f"{title}\n\n{heading}\n\n{body}".rstrip()
        chunks.append(
            Chunk(
                chunk_index=len(chunks),
                title=title,
                heading=heading,
                text=text,
            )
        )
    return chunks


def _title(filename: str, lines: list[str]) -> str:
    for line in lines:
        if line.startswith("# "):
            return line[2:].strip()
    return Path(filename).stem.replace("-", " ")


def _sections(
    lines: list[str],
    title: str,
) -> list[tuple[str, str]]:
    preamble: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    current_heading: str | None = None
    current_body: list[str] = []
    for line in lines:
        if line.startswith("# "):
            continue
        if line.startswith("## "):
            if current_heading is None:
                preamble = current_body
            else:
                sections.append((current_heading, current_body))
            current_heading = line[3:].strip()
            current_body = []
            continue
        current_body.append(line)
    if current_heading is None:
        body = "\n".join(current_body).strip()
        return [(title, body)]
    sections.append((current_heading, current_body))
    result: list[tuple[str, str]] = []
    preamble_text = "\n".join(preamble).strip()
    if preamble_text:
        result.append((title, preamble_text))
    for heading, body_lines in sections:
        result.append((heading, "\n".join(body_lines).strip()))
    return result