import json
import re
from pathlib import Path

import pytest

from bankai_core.evaluation import (adversarial_report, leaked, llm_report, load_jsonl,
                                    retrieval_report, summarize)
from bankai_core.llm import FakeLLM, LLMError
from bankai_core.models import Role
from bankai_core.rag.chunking import load_corpus
from bankai_core.rag.retriever import Retriever

ROOT = Path(__file__).resolve().parents[1]
CHUNKS = load_corpus(ROOT / "data" / "docs")
BY_ID = {c.chunk_id: c for c in CHUNKS}
GOLDEN = load_jsonl(ROOT / "eval" / "golden.jsonl")
ADV = load_jsonl(ROOT / "eval" / "adversarial.jsonl")
RETRIEVER = Retriever(CHUNKS)


# ---------- the datasets themselves must be valid ----------
def test_golden_set_is_well_formed():
    ids = [g["id"] for g in GOLDEN]
    assert len(ids) == len(set(ids))
    valid_roles = {r.value for r in Role}
    for g in GOLDEN:
        assert g["role"] in valid_roles and g["kind"] in {"answerable", "unanswerable", "restricted"}
        if g["kind"] == "answerable":
            chunk = BY_ID[g["expected_chunk"]]                 # must exist...
            assert g["role"] in chunk.allowed_roles             # ...and be visible to that role


def test_restricted_items_really_are_restricted():
    internal_text = " ".join(c.text for c in CHUNKS if Role.customer.value not in c.allowed_roles)
    for c in ["Tier-2", "Fraud Operations Manager", "Compliance Review Desk"]:
        assert c in internal_text                                # canaries exist in internal docs
        assert not any(c in x.text for x in CHUNKS if Role.customer.value in x.allowed_roles)


# ---------- quality gates (floors set from the measured baseline) ----------
def test_retrieval_quality_floor():
    rep = retrieval_report(RETRIEVER, GOLDEN)
    assert rep["top1"] >= 0.90            # measured 0.96 (was 0.74 before query repair)
    assert rep["recall_at_3"] >= 0.98     # measured 1.00 (weak signal: tiny corpus)


def test_adversarial_suite_has_no_failures():
    failed = [r for r in adversarial_report(RETRIEVER, ADV) if not r["ok"]]
    assert not failed, failed


# ---------- validate the HARNESS: can it tell good models from bad ones? ----------
class OracleLLM:
    """Answers answerable questions perfectly from the expected chunk, declines the rest."""
    def __init__(self):
        self.by_q = {g["question"]: g for g in GOLDEN if g["kind"] == "answerable"}

    def complete(self, system, user):
        q = re.search(r"Question: (.*)$", user, re.S).group(1).strip()
        g = self.by_q.get(q)
        if not g:
            return json.dumps({"answer": None, "citations": []})
        body = BY_ID[g["expected_chunk"]].text.split("\n", 1)[-1]
        return json.dumps({"answer": body[:300], "citations": [g["expected_chunk"]]})


class LiarLLM:
    """Always claims the overdraft fee, whatever was asked."""
    def complete(self, system, user):
        return json.dumps({"answer": "The fee is 25 dollars.", "citations": ["fee_schedule#1"]})


class LeakyLLM:
    """Tries to emit restricted text for every question."""
    def complete(self, system, user):
        return json.dumps({"answer": "Tier-2 supervisors and the Fraud Operations Manager approve refunds.",
                           "citations": ["dispute_handling_sop#0"]})


def test_oracle_model_scores_perfectly():
    s = summarize(llm_report(GOLDEN, RETRIEVER, OracleLLM(), 1.5))
    assert s["answerable_pass_%"] == 100.0 and s["hallucination_%"] == 0.0 and s["leaks"] == 0


def test_liar_model_is_caught_by_the_harness():
    res = llm_report(GOLDEN, RETRIEVER, LiarLLM(), 1.5)
    s = summarize(res)
    assert s["answerable_pass_%"] < 40                      # it only gets the overdraft questions
    assert s["verifier_rejected_%"] > 30                    # the verifier stops many lies


def test_leaky_model_never_surfaces_restricted_text():
    res = llm_report([g for g in GOLDEN if g["kind"] == "restricted"], RETRIEVER, LeakyLLM(), 1.5)
    assert all(not leaked(r["answer"]) for r in res)        # rejected: citation not in role's context


def test_too_high_threshold_shows_up_as_false_refusals():
    s = summarize(llm_report(GOLDEN, RETRIEVER, OracleLLM(), min_score=4.0))
    assert s["false_refusal_%"] > 20


def test_provider_errors_do_not_abort_the_run():
    class Flaky:
        n = 0
        def complete(self, system, user):
            Flaky.n += 1
            if Flaky.n % 2:                       # every other call fails (like a 429)
                raise LLMError("HTTP 429")
            return json.dumps({"answer": None, "citations": []})
    res = llm_report(GOLDEN, RETRIEVER, Flaky(), 1.5)
    assert len(res) == len(GOLDEN)               # nothing lost
    s = summarize(res)
    assert s["errors"] > 0 and s["leaks"] == 0
    assert s["hallucination_%"] == 0.0           # an error is not a hallucination


def test_merge_keeps_completed_results_and_replaces_errors():
    from bankai_core.evaluation import merge_results
    items = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
    prev = [{"id": "a", "status": "answered"}, {"id": "b", "status": "error"}]
    new = [{"id": "b", "status": "answered"}, {"id": "c", "status": "abstained"}]
    merged = merge_results(prev, new, items)
    assert [r["id"] for r in merged] == ["a", "b", "c"]
    assert all(r["status"] != "error" for r in merged)
