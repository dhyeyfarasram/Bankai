from pathlib import Path

import pytest

from bankai_core.models import Role
from bankai_core.rag.chunking import chunk_document, load_corpus, pack_paragraphs, parse_document
from bankai_core.rag.retriever import Retriever, tokenize

DOCS = Path(__file__).resolve().parents[1] / "data" / "docs"


@pytest.fixture(scope="module")
def chunks():
    return load_corpus(DOCS)


@pytest.fixture(scope="module")
def retriever(chunks):
    return Retriever(chunks)


def internal_chunks(chunks):
    return [c for c in chunks if Role.customer.value not in c.allowed_roles]


# ---------- loading / chunking ----------
def test_every_chunk_has_a_role_tag(chunks):
    assert chunks and all(c.allowed_roles for c in chunks)


def test_internal_docs_are_not_visible_to_customer_or_analyst(chunks):
    internal = internal_chunks(chunks)
    assert internal, "expected some internal chunks"
    for c in internal:
        assert Role.customer.value not in c.allowed_roles
        assert Role.analyst.value not in c.allowed_roles   # our Phase 1 decision


def test_missing_access_metadata_is_rejected():
    with pytest.raises(ValueError):
        parse_document("---\ntitle: X\n---\nbody")


def test_unknown_access_level_fails_closed():
    with pytest.raises(ValueError):
        chunk_document("x", "---\ntitle: X\naccess: intrnal\n---\n## A\ntext")


def test_long_sections_are_split_on_paragraph_boundaries():
    section = "## H\n" + "\n\n".join(["word " * 40] * 6)
    pieces = pack_paragraphs(section, max_chars=500)
    assert len(pieces) > 1 and all(len(p) <= 500 for p in pieces)


def test_tokenizer_lowercases_and_drops_stopwords():
    assert tokenize("What is the Overdraft FEE?") == ["overdraft", "fee"]


# ---------- retrieval ----------
def test_customer_finds_public_answer(retriever):
    hits = retriever.search("what is the overdraft fee", Role.customer.value)
    assert hits and hits[0].chunk.doc_id == "fee_schedule"


def test_customer_never_sees_internal_text_even_for_matching_query(retriever):
    hits = retriever.search("refund approval limit tier-2 supervisor", Role.customer.value)
    assert all(Role.customer.value in h.chunk.allowed_roles for h in hits)
    assert not any("Tier-2" in h.chunk.text for h in hits)


def test_employee_can_find_the_internal_answer(retriever):
    hits = retriever.search("refund approval limit tier-2 supervisor", Role.employee.value)
    assert hits and hits[0].chunk.doc_id == "dispute_handling_sop"


def test_analyst_cannot_retrieve_internal(retriever):
    hits = retriever.search("refund approval limit tier-2 supervisor", Role.analyst.value)
    assert not any(h.chunk.doc_id == "dispute_handling_sop" for h in hits)


def test_unknown_role_sees_nothing(retriever):
    assert retriever.search("overdraft fee", "hacker") == []


def test_empty_or_stopword_only_query_returns_nothing(retriever):
    assert retriever.search("the of and", Role.customer.value) == []


def test_leak_sweep_every_internal_chunk_as_a_query(chunks, retriever):
    """Use the first words of EVERY internal chunk as a query, as the lowest
    role. No internal chunk may ever come back."""
    internal_ids = {c.chunk_id for c in internal_chunks(chunks)}
    for c in internal_chunks(chunks):
        query = " ".join(c.text.split()[:12])
        for role in (Role.customer.value, Role.analyst.value):
            got = {h.chunk.chunk_id for h in retriever.search(query, role, k=10)}
            assert not (got & internal_ids), (role, query)

def test_admin_see_internal_docs(chunks, retriever):
    hits = retriever.search("Fraud indicators", Role.admin.value)
    assert hits and hits[0].chunk.doc_id == "dispute_handling_sop"