from pathlib import Path

import pytest

from bankai_core.models import Role
from bankai_core.rag.chunking import load_corpus
from bankai_core.rag.retriever import Retriever, stem, tokenize

DOCS = Path(__file__).resolve().parents[1] / "data" / "docs"


@pytest.fixture(scope="module")
def r():
    return Retriever(load_corpus(DOCS))


def top(r, q, role="customer"):
    hits = r.search(q, role, k=1)
    return hits[0].chunk.chunk_id if hits else None


def test_stemming_folds_plurals_consistently():
    assert stem("withdrawals") == stem("withdrawal") == "withdrawal"
    assert stem("policies") == stem("policy") == "policy"
    assert stem("business") == "business" and stem("fee") == "fee"
    assert tokenize("Transfers") == tokenize("transfer")


def test_singular_query_matches_plural_document(r):
    assert top(r, "What does an extra withdrawal cost?") == "savings_terms#2"


def test_split_word_is_joined(r):
    assert top(r, "What is the over draft fee?") == "fee_schedule#1"


def test_typo_is_corrected(r):
    assert top(r, "What is the overdaft fee?") == "fee_schedule#1"


def test_synonym_is_expanded(r):
    assert top(r, "How much does it cost to send money abroad?") == "fee_schedule#2"


def test_gibberish_is_not_force_matched(r):
    assert r.search("qwertyuiop zxcvbnm", "customer") == []


def test_unrelated_word_is_not_corrected_into_domain_vocabulary(r):
    # 'mortgage' / 'student' are not close to any banking-doc word
    toks = r.query_tokens("student mortgage", "customer")
    assert toks == tokenize("student mortgage")


# ---- SECURITY: spelling correction must not become a side channel ----
def test_typo_correction_never_reaches_into_restricted_vocabulary(r):
    # 'supervisor' exists only in INTERNAL documents
    assert "supervisor" in r.query_tokens("refund supervizor approval", Role.employee.value)
    assert "supervisor" not in r.query_tokens("refund supervizor approval", Role.customer.value)
    assert "supervisor" not in r.query_tokens("refund supervizor approval", Role.analyst.value)


def test_synonym_targets_are_limited_to_the_roles_vocabulary():
    chunks = load_corpus(DOCS)
    only_public_without_international = [c for c in chunks if "international" not in c.text.lower()]
    small = Retriever(only_public_without_international)
    assert "international" not in small.query_tokens("send money abroad", "customer")
