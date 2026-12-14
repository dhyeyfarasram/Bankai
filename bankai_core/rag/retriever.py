"""BM25 retrieval where the access filter runs BEFORE scoring."""
import re
from dataclasses import dataclass

from rank_bm25 import BM25Okapi

from .chunking import Chunk

STOPWORDS = frozenset(
    "a an and are as at be by can do does for from how i in is it my of on or "
    "so that the to what when which who will with you your".split())


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


class Retriever:
    def __init__(self, chunks: list[Chunk]):
        # One SEPARATE index per role, built only from what that role may see.
        # BM25 statistics (e.g. how rare a word is) are computed per index, so
        # restricted documents can't influence a lower role's scores at all.
        self._index: dict[str, tuple[list[Chunk], BM25Okapi]] = {}
        all_roles = set().union(*(c.allowed_roles for c in chunks)) if chunks else set()
        for role in all_roles:
            visible = [c for c in chunks if role in c.allowed_roles]
            corpus = [tokenize(f"{c.title} {c.text}") for c in visible]
            self._index[role] = (visible, BM25Okapi(corpus))

    def search(self, query: str, role: str, k: int = 3) -> list[Hit]:
        entry = self._index.get(role)
        if entry is None:
            return []               # unknown role -> sees nothing (fail closed)
        visible, bm25 = entry
        tokens = tokenize(query)
        if not tokens:
            return []
        scores = bm25.get_scores(tokens)
        ranked = sorted(zip(visible, scores), key=lambda p: p[1], reverse=True)
        return [Hit(c, float(s)) for c, s in ranked[:k] if s > 0]
