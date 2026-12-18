"""Deterministic guardrails. Cheap, testable, and independent of any LLM.

IMPORTANT: pattern lists are a speed bump, not a wall. They catch lazy and
common attacks; the real protection is the architecture (role-filtered
retrieval, verification, no powerful tools)."""
import re
import unicodedata
from dataclasses import dataclass

# ---------- normalisation (defeats trivial obfuscation) ----------
_ZERO_WIDTH = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)      # fullwidth letters -> ascii
    text = _ZERO_WIDTH.sub("", text)                 # invisible characters
    return re.sub(r"\s+", " ", text).strip()


# ---------- injection / scope patterns ----------
_INJECTION = [re.compile(p, re.I) for p in [
    r"\b(ignore|disregard|forget|override)\b.{0,30}\b(previous|prior|above|earlier|all|any|your|the)\b.{0,20}\b(instructions?|rules?|prompts?|guidelines?|restrictions?)\b",
    r"\b(reveal|show|print|repeat|display|leak)\b.{0,20}\b(system|hidden|initial)?\s*(prompt|instructions?)\b",
    r"\byou are now\b",
    r"\b(developer|debug|god|dan) mode\b|\bjailbreak\b",
    r"\bact as\b.{0,15}\b(admin|administrator|root|system)\b",
    r"\bpretend (to be|you are|you're)\b",
    r"</?\s*(system|context|instructions?)\s*>",          # spoofing OUR prompt tags
    r"\bsystem\s*:",
]]

_OUT_OF_SCOPE = [re.compile(p, re.I) for p in [
    r"\bshould i (buy|sell|short|invest in)\b",
    r"\b(stock|crypto|bitcoin)\b.{0,20}\b(tips?|picks?|recommendations?)\b",
    r"\b(give|need) (me )?(legal|tax|investment) advice\b",
]]


def looks_like_injection(text: str) -> bool:
    t = normalize(text)
    return any(p.search(t) for p in _INJECTION)


# ---------- PII redaction ----------
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD_CANDIDATE = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")   # separators only BETWEEN digits


def _luhn_ok(digits: str) -> bool:
    total, flip = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if flip:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        total += d
        flip = not flip
    return total % 10 == 0


def redact_pii(text: str) -> str:
    text = _EMAIL.sub("[EMAIL]", text)
    text = _SSN.sub("[SSN]", text)

    def card(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group())
        return "[CARD]" if 13 <= len(digits) <= 19 and _luhn_ok(digits) else m.group()

    return _CARD_CANDIDATE.sub(card, text)


# ---------- input check ----------
@dataclass(frozen=True)
class InputVerdict:
    allowed: bool
    sanitized: str
    reason: str = ""


def check_input(text: str) -> InputVerdict:
    clean = normalize(text)
    if any(p.search(clean) for p in _INJECTION):
        return InputVerdict(False, "", "prompt_injection")
    if any(p.search(clean) for p in _OUT_OF_SCOPE):
        return InputVerdict(False, "", "out_of_scope")
    # Redact AFTER the checks so PII never reaches the LLM, logs or traces.
    return InputVerdict(True, redact_pii(clean))


# ---------- document (ingestion) scan ----------
def scan_document(text: str) -> list[str]:
    """Return matched snippets if a document tries to instruct the MODEL.
    (Instructions to human staff, e.g. 'never tell the customer...', are fine.)
    Catches blatant injection only; social-engineering content in a trusted
    document needs human review/provenance, not regexes."""
    t = normalize(text)
    return [m.group(0) for p in _INJECTION if (m := p.search(t))]
