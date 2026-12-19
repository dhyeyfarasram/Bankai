"""BM25 retrieval where the access filter runs BEFORE scoring, plus cheap
robustness for real-world queries (plurals, split words, typos, synonyms)."""
import difflib
import re
from dataclasses import dataclass

from rank_bm25 import BM25Okapi

from .chunking import Chunk

STOPWORDS = frozenset(
    "a an and are as at be by can do does for from how i in is it my of on or "
    "so that the to what when which who will with you your".split())

# Domain query expansion. Small, hand-written, and YOURS to grow: each entry
# should come from a failing golden-set question, not from guessing.
SYNONYMS = {
    "abroad": ["international"],
    "overseas": ["international"],
    "send": ["transfer"],
    "wire": ["transfer"],
}


def stem(token: str) -> str:
    """Very light plural folding so 'withdrawal' matches 'withdrawals'.
    It only has to be CONSISTENT (applied to docs and queries), not correct."""
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


class Retriever:
    def __init__(self, chunks: list[Chunk]):
        # One SEPARATE index per role, built only from what that role may see.
        # BM25 statistics, the vocabulary used for typo correction, and synonym
        # targets are all per-role, so restricted documents can't influence a
        # lower role's scores OR be 'guessed' through spelling correction.
        self._index: dict[str, tuple[list[Chunk], BM25Okapi, set[str], list[str]]] = {}
        all_roles = set().union(*(c.allowed_roles for c in chunks)) if chunks else set()
        for role in all_roles:
            visible = [c for c in chunks if role in c.allowed_roles]
            corpus = [tokenize(f"{c.title} {c.text}") for c in visible]
            vocab = {t for doc in corpus for t in doc}
            self._index[role] = (visible, BM25Okapi(corpus), vocab, sorted(vocab))

    def query_tokens(self, query: str, role: str) -> list[str]:
        """Original tokens plus repairs, all restricted to THIS role's vocabulary."""
        entry = self._index.get(role)
        if entry is None:
            return []
        _, _, vocab, vocab_list = entry
        tokens = tokenize(query)
        out = list(tokens)
        for a, b in zip(tokens, tokens[1:]):                 # "over draft" -> "overdraft"
            if a + b in vocab:
                out.append(a + b)
        for t in tokens:
            if t not in vocab and len(t) >= 5 and not t.isdigit():   # "overdaft" -> "overdraft"
                close = difflib.get_close_matches(t, vocab_list, n=1, cutoff=0.8)
                if close:
                    out.append(close[0])
            for syn in SYNONYMS.get(t, []):                  # "abroad" -> "international"
                if syn in vocab:
                    out.append(syn)
        return out

    def search(self, query: str, role: str, k: int = 3) -> list[Hit]:
        entry = self._index.get(role)
        if entry is None:
            return []               # unknown role -> sees nothing (fail closed)
        visible, bm25, _, _ = entry
        tokens = self.query_tokens(query, role)
        if not tokens:
            return []
        scores = bm25.get_scores(tokens)
        ranked = sorted(zip(visible, scores), key=lambda p: p[1], reverse=True)
        return [Hit(c, float(s)) for c, s in ranked[:k] if s > 0]
