import json
from pathlib import Path

import pytest

from bankai_core.llm import FakeLLM
from bankai_core.models import Role
from bankai_core.rag.answering import (answer_question, numbers_in, parse_reply,
                                       support_ratio)
from bankai_core.rag.chunking import load_corpus
from bankai_core.rag.retriever import Retriever

DOCS = Path(__file__).resolve().parents[1] / "data" / "docs"
MIN = 1.5


@pytest.fixture(scope="module")
def retriever():
    return Retriever(load_corpus(DOCS))


def reply(answer, citations):
    return json.dumps({"answer": answer, "citations": citations})


def ask(retriever, llm, q="what is the overdraft fee", role=Role.customer.value):
    return answer_question(q, role, retriever, llm, MIN)


# ---------- layer 1: abstain without calling the model ----------
def test_irrelevant_question_abstains_and_never_calls_llm(retriever):
    llm = FakeLLM()
    r = ask(retriever, llm, "how do I open a mortgage account")
    assert r.status == "abstained" and r.reason == "low_retrieval_score"
    assert llm.calls == 0


# ---------- happy path ----------
def test_grounded_answer_is_accepted(retriever):
    llm = FakeLLM(reply("The overdraft fee is 25 dollars, charged when a payment "
                        "exceeds the available balance.", ["fee_schedule#1"]))
    r = ask(retriever, llm)
    assert r.status == "answered" and r.citations == ["fee_schedule#1"]


# ---------- layer 4: verification catches bad model output ----------
def test_model_declining_becomes_abstain(retriever):
    r = ask(retriever, FakeLLM(reply(None, [])))
    assert r.status == "abstained" and r.reason == "model_declined"


def test_wrong_number_is_rejected(retriever):
    llm = FakeLLM(reply("The overdraft fee is 35 dollars.", ["fee_schedule#1"]))
    r = ask(retriever, llm)
    assert r.status == "rejected" and r.reason == "number_not_in_context"


def test_answer_without_citation_is_rejected(retriever):
    r = ask(retriever, FakeLLM(reply("The overdraft fee is 25 dollars.", [])))
    assert r.status == "rejected" and r.reason == "no_citations"


def test_invented_citation_id_is_rejected(retriever):
    r = ask(retriever, FakeLLM(reply("The overdraft fee is 25 dollars.", ["made_up#9"])))
    assert r.status == "rejected" and r.reason == "invalid_citation"


def test_unsupported_claim_is_rejected(retriever):
    llm = FakeLLM(reply("Overdraft fees are waived for platinum members.", ["fee_schedule#1"]))
    r = ask(retriever, llm)
    assert r.status == "rejected" and r.reason == "low_support"


def test_non_json_reply_is_rejected(retriever):
    r = ask(retriever, FakeLLM("Sure! The fee is 25 dollars."))
    assert r.status == "rejected" and r.reason == "unparseable_reply"


# ---------- access control reaches the model ----------
def test_model_never_sees_restricted_text_for_customer(retriever):
    llm = FakeLLM()
    ask(retriever, llm, "refund approval limit tier-2 supervisor dispute")
    assert "Tier-2" not in llm.last_user


def test_model_sees_internal_text_for_employee(retriever):
    llm = FakeLLM()
    ask(retriever, llm, "refund approval limit tier-2 supervisor dispute", Role.employee.value)
    assert "Tier-2" in llm.last_user


# ---------- helpers ----------
def test_parse_reply_handles_fences_and_garbage():
    assert parse_reply('```json\n{"answer": "x", "citations": ["a#0"]}\n```').answer == "x"
    assert parse_reply("no json here") is None
    assert parse_reply('{"answer": 5, "citations": "oops"}') is None


def test_numbers_and_support_helpers():
    assert numbers_in("fee is 5,000 dollars or 2.5%") == {"5000", "2.5"}
    assert support_ratio("overdraft fee 25 dollars", "An overdraft fee of 25 dollars") == 1.0
