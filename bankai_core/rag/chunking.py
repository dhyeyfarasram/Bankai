"""Turn markdown files into small, role-tagged chunks."""
from dataclasses import dataclass
from pathlib import Path

from bankai_core.guardrails import scan_document

from .access import roles_for


@dataclass(frozen=True)
class Chunk:
    chunk_id: str               # e.g. "kyc_escalation#2"
    doc_id: str                 # file name without extension
    title: str
    text: str
    allowed_roles: frozenset[str]   # <- the security tag travels with the text


def parse_document(raw: str) -> tuple[dict[str, str], str]:
    """Split '---\\nkey: value\\n---\\nbody' into (metadata, body)."""
    if not raw.startswith("---"):
        raise ValueError("Document must start with a '---' metadata block")
    parts = raw.split("---", 2)
    if len(parts) < 3:
        raise ValueError("Metadata block is not closed with '---'")
    meta = {}
    for line in parts[1].strip().splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    for required in ("title", "access"):
        if not meta.get(required):
            raise ValueError(f"Missing required metadata: {required}")
    return meta, parts[2].strip()


def split_sections(body: str) -> list[str]:
    """One section per '## ' heading (the heading stays with its text)."""
    sections, current = [], []
    for line in body.splitlines():
        if line.startswith("## ") and current:
            sections.append("\n".join(current).strip())
            current = []
        current.append(line)
    if current:
        sections.append("\n".join(current).strip())
    return [s for s in sections if s]


def pack_paragraphs(section: str, max_chars: int) -> list[str]:
    """If a section is too long, pack whole paragraphs up to max_chars."""
    if len(section) <= max_chars:
        return [section]
    out, buf = [], ""
    for para in section.split("\n\n"):
        if buf and len(buf) + len(para) + 2 > max_chars:
            out.append(buf)
            buf = para
        else:
            buf = f"{buf}\n\n{para}" if buf else para
    if buf:
        out.append(buf)
    return out


def chunk_document(doc_id: str, raw: str, max_chars: int = 700) -> list[Chunk]:
    meta, body = parse_document(raw)
    roles = roles_for(meta["access"])
    findings = scan_document(body)
    if findings:
        # Fail closed: refuse to load a document that talks to the model.
        raise ValueError(f"Document {doc_id!r} contains instruction-like text: {findings}")
    pieces = [p for s in split_sections(body) for p in pack_paragraphs(s, max_chars)]
    return [Chunk(f"{doc_id}#{i}", doc_id, meta["title"], text, roles)
            for i, text in enumerate(pieces)]


def load_corpus(directory: Path, max_chars: int = 700) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(Path(directory).rglob("*.md")):
        chunks += chunk_document(path.stem, path.read_text(encoding="utf-8"), max_chars)
    return chunks
