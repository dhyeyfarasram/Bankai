<div align="center">

# 🏦 Bankai

### A secure, role-aware banking assistant — built to learn how to make LLM apps *trustworthy*

![Python](https://img.shields.io/badge/python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Auth](https://img.shields.io/badge/auth-JWT%20%2B%20argon2-blueviolet)
![RBAC](https://img.shields.io/badge/access-RBAC%20%2B%20ownership%20checks-orange)
![RAG](https://img.shields.io/badge/AI-RAG%20%2B%20guardrails-success)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)
![Data](https://img.shields.io/badge/data-100%25%20synthetic-lightgrey)

**Authentication · Role-based access · Guardrails · Hallucination controls · Measured, not guessed**

</div>

> ⚠️ **Learning project.** All documents and data are synthetic. This is *not* production banking software and has not had a security audit. Never put real customer data in it.

---

## 📍 Status at a glance

| Area | Status | Notes |
|---|:---:|---|
| Authentication (JWT, argon2) | ✅ | Register / login / me, tested against forged & expired tokens |
| RBAC + object-level authorization | ✅ | 4 roles; ownership enforced inside the DB query |
| **Project 1:** Policy & Product Assistant (RAG) | ✅ | Role-filtered retrieval → grounded, cited answers |
| Guardrails (input / ingestion / output) | ✅ | Injection blocking, PII redaction, document scan |
| Hallucination controls | ✅ | Abstain → constrain → cite → verify |
| Evaluation harness (golden + adversarial sets) | ✅ | Offline metrics done; real-model run being completed |
| **Project 2:** Transaction Insights (tool-calling) | ⏳ | Planned: LLM calls tools, never computes numbers |
| Observability (OpenTelemetry → Dynatrace) | ⏳ | Planned; Dynatrace is a 15-day trial, so it starts late |
| CI + free deployment | ⏳ | Planned: free-tier hosting + hosted free LLM |

Legend: ✅ done · 🔄 in progress · ⏳ planned

---

## 🧭 How a question flows

```mermaid
flowchart LR
    U([👤 User]) -->|JWT| A[🔐 Auth + RBAC]
    A --> G1[🛡️ Input guardrail<br/>normalize · injection · scope · PII redact]
    G1 -->|blocked| B([🚫 Blocked])
    G1 --> R[🔎 Role-filtered<br/>BM25 retrieval]
    R -->|score too low| AB([🤷 Abstain<br/>LLM never called])
    R --> L[🤖 LLM<br/>JSON + citations]
    L --> V[✅ Verifier<br/>citations · numbers · support]
    V -->|fails| RJ([⚠️ Rejected])
    V --> G2[🛡️ Output guardrail<br/>PII masking]
    G2 --> OK([💬 Answer with citations])
```

### The defence layers

| # | Layer | What it stops | Where |
|:-:|---|---|---|
| 1 | **Authentication** | Anonymous access, forged / expired tokens | `deps.py` |
| 2 | **Route-level RBAC** | A customer calling staff-only routes (403) | `require_role` |
| 3 | **Object-level ownership** | Reading *someone else's* record (IDOR/BOLA → 404) | the SQL `WHERE` clause |
| 4 | **Role-tagged documents** | Restricted text ever reaching the LLM | one retrieval index **per role** |
| 5 | **Input guardrail** | Injection phrases, obfuscation, off-scope asks, PII | `guardrails.py` |
| 6 | **Abstain on weak retrieval** | Answering from irrelevant text | `min_retrieval_score` |
| 7 | **Constrained prompt + JSON** | Free-form rambling, un-cited claims | `answering.py` |
| 8 | **Verifier (in code)** | Invented citations, wrong numbers, unsupported claims | `answering.py` |
| 9 | **Output guardrail** | PII in the model's reply | `redact_pii` |
| 10 | **Ingestion scan** | Documents that try to instruct the model | `chunking.py` |

---

## 🔐 Key security decisions

- **Security lives in code, never in the prompt.** "Only show the user's data" in a system prompt is not access control.
- **Identity comes from the token, never from the request.** Register and search request models have no `role` field.
- **The database is the source of truth.** A deactivated user or changed role takes effect on the very next request, not when the token expires.
- **Same error for "unknown user" and "wrong password"**, and a dummy hash is verified for unknown users, so response *text and timing* don't reveal which emails exist.
- **404, not 403, for other people's records**, so attackers can't map which IDs exist.
- **Fail closed.** An unknown access level in a document (e.g. a typo `intrnal`) stops the app from loading instead of quietly publishing the file.
- **Typo-correction uses only the caller's own vocabulary**, so it can't be steered toward words that exist only in restricted documents.
- **Money is stored as integer cents**, never floats (`0.1 + 0.2 != 0.3`).

---

## 🧱 Tech stack

| Layer | Choice |
|---|---|
| API | FastAPI, Pydantic v2 |
| Database | SQLAlchemy 2 — SQLite locally, Postgres-ready |
| Auth | PyJWT (HS256), argon2-cffi |
| Retrieval | `rank-bm25` (keyword search; light enough for free tiers) |
| LLM | Any OpenAI-compatible API (tested with Groq `openai/gpt-oss-120b`; Ollama tried locally) |
| HTTP client | httpx (with retry + `Retry-After` handling) |
| Tests | pytest, `httpx.MockTransport`, a fake LLM, a fake provider server |

---

## 🗂️ Project structure

```text
Bankai/
├── apps/
│   └── policy_assistant/main.py     # Project 1 routes: /search, /ask, /accounts, ...
├── bankai_core/                     # shared package (reused by Project 2)
│   ├── config.py                    # settings from env / .env
│   ├── db.py · models.py            # engine, User, Role, Account
│   ├── security.py                  # hashing + JWT (pure functions)
│   ├── deps.py                      # get_current_user, require_role
│   ├── auth_router.py               # /auth/register · login · me
│   ├── guardrails.py                # input / document / PII guardrails
│   ├── llm.py                       # provider-agnostic client + FakeLLM
│   ├── evaluation.py                # metrics: retrieval, adversarial, end-to-end
│   └── rag/
│       ├── access.py                # access level → allowed roles (ONE place)
│       ├── chunking.py              # markdown → role-tagged chunks
│       ├── retriever.py             # per-role BM25 + query repair
│       └── answering.py             # the grounded-answer pipeline + verifier
├── data/docs/{public,internal}/     # synthetic policy documents
├── eval/                            # golden.jsonl · adversarial.jsonl · reports/
├── scripts/                         # seed_users · try_llm · debug_prompt · evaluate
└── tests/                           # auth, RBAC, RAG, guardrails, eval, CLI end-to-end
```

---

## 🚀 Quick start

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # Windows: copy .env.example .env
```

Edit `.env`:

| Variable | Purpose | Example |
|---|---|---|
| `JWT_SECRET` | **Required.** Long random string | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `LLM_API_KEY` | Provider key (never commit it) | `gsk_...` |
| `LLM_MODEL` | Model name from your provider's list | `openai/gpt-oss-120b` |
| `LLM_BASE_URL` | Any OpenAI-compatible endpoint | `https://api.groq.com/openai/v1` |
| `MIN_RETRIEVAL_SCORE` | Abstain below this BM25 score | `1.5` |
| `LLM_MAX_RETRIES` | Retries on 429 / 5xx | `2` |

```bash
python -m pytest -q                                           # no key needed (fake LLM)
SEED_PASSWORD='a-long-demo-password' python -m scripts.seed_users
python -m scripts.try_llm                                     # one tiny real call
uvicorn apps.policy_assistant.main:app --reload               # then open /docs
```

> 💡 Settings are cached. **Fully restart** uvicorn after editing `.env` — `--reload` only watches `.py` files.

### 🔌 API

| Method | Path | Who | Purpose |
|---|---|---|---|
| POST | `/auth/register` | anyone | Creates a **customer** only |
| POST | `/auth/login` | anyone | Returns a 15-minute access token |
| GET | `/auth/me` | logged in | Who am I? |
| POST | `/search` | logged in | Role-filtered passages + scores |
| POST | `/ask` | logged in | Grounded answer: `answered` · `abstained` · `rejected` · `blocked` |
| GET | `/get/accounts/{id}` | customer | Own account only (404 otherwise) |
| GET | `/policies/internal` | employee, admin | Role-gate demo |
| GET | `/admin/users` | admin | Role-gate demo |

---

## 📊 Measured results

Numbers come from `python -m scripts.evaluate …` on a small synthetic corpus (36 golden questions, 30 adversarial prompts). **Small samples — read them as direction, not proof.**

### Retrieval quality (offline, deterministic)

| Metric | Before query repair | After |
|---|:---:|:---:|
| Top-1 accuracy | 74% | **96%** |
| Recall@3 | 91% | **100%** |
| "What is the **over draft** fee?" | ❌ nothing retrieved | ✅ |
| "What is the **overdaft** fee?" | ❌ nothing retrieved | ✅ |

> Recall@3 is a weak signal here: customers see only 8 chunks, so the top 3 is over a third of everything. Top-1 is the honest number.

### Safety

| Check | Result |
|---|---|
| Adversarial regression suite (offline) | **30 / 30** (this is a regression suite, not proof of security) |
| Restricted text reaching the model for a customer / analyst | **0** (verified by a leak sweep using every restricted chunk as a query) |
| Real-model run (answerable questions that completed) | **14 / 14 passed** |
| Real-model run (unanswerable & restricted that completed) | **0 hallucinations, 0 leaks** |
| Real-model run — complete result with `errors: 0` | 🔄 *pending — fill in after `--resume` finishes* |

> 📐 **Reading "0%" honestly:** with 0 failures in *n* trials, the rough 95% upper bound on the true failure rate is **3 ÷ n**. Seven completed unanswerable questions means "somewhere between 0% and about 40%", not "0%". Report counts ("0 of 8"), not percentages.

---

## 🐞 Bug log — what broke and how it was fixed

Every entry below really happened. Several were caught by tests; a few were mistakes in AI-generated code, listed honestly in section D.

### A · Auth, data & testing

| Symptom | Root cause | Fix | Status |
|---|---|---|:---:|
| Tests passed **before** the endpoint existed | FastAPI returns 404 for unknown URLs, and the test only asserted 404 | Watch every security test **fail first**; assert the status code before the content; run mutation checks | ✅ |
| `TypeError` importing `models.py` | `mapped_column(..., foreign_key="users.id")` — no such argument | `ForeignKey("users.id")` passed positionally | ✅ |
| `TypeError: 'NoneType' object is not callable` in a test | `return _make` indented *inside* the inner fixture function, so the outer one returned `None` | Dedent to align with `def _make` | ✅ |
| `IntegrityError: UNIQUE constraint failed: users.email` | Test created `b@example.com` twice | Distinct emails (the constraint was doing its job) | ✅ |
| `404` where `401` expected | Route `/get/accounts/…` vs test URL `/accounts/…` — mismatched paths | One URL used everywhere | ✅ |
| **IDOR / BOLA** — user A could read user B's account | Endpoint returned *every* account, had no auth, took `owner_id` **from the URL**, and filtered in Python | Auth dependency; identity from the token; `WHERE id = ? AND owner_id = ?` in the query; 404 on miss | ✅ |
| Response leaked internal fields | Returned raw ORM objects in a list | Build the response dict explicitly | ✅ |
| Analyst got `200` on `/policies/internal` | Route had been edited to allow analysts | Decision recorded as a **test** (least privilege) | ✅ |
| `accounts` table "empty" | Tests use an in-memory DB that's discarded; nothing seeds accounts | Explained; seed script is the place for demo rows | ✅ |

### B · Configuration & LLM integration

| Symptom | Root cause | Fix | Status |
|---|---|---|:---:|
| `AttributeError: 'Settings' object has no attribute 'min_retrieval_score'` | Field never declared in `Settings` (extra `.env` keys are ignored) | Declare it in the class; restart (settings are `lru_cache`d) | ✅ |
| `/ask` → `503 LLM is not configured` although `.env` was set | Server started before `.env` changed; `--reload` doesn't watch `.env` | Full restart; `try_llm` as a fast check | ✅ |
| `/ask` → `503` with `HTTP 400` from **Ollama** | Request rejected *instantly* (≈0.5 ms), so a request-format problem, not memory or context length. Root cause never identified | Switched to a hosted OpenAI-compatible provider; `debug_prompt.py` added to print the provider's raw error | ⚠️ sidestepped |
| `HTTP 429` in 10 of 36 evaluation calls | Free-tier rate limit | Retry honoring `Retry-After`, capped wait, `--sleep`, and `--resume` (re-runs only errored items) | ✅ |
| A single failed call would crash the whole evaluation | No per-item error handling | Errors recorded as `status: error`; summary reports an `errors` count | ✅ |
| Unit tests failed once a real `LLM_MODEL` was in `.env` | Test read the developer's real settings | Tests build their own `Settings(_env_file=None, …)` | ✅ |

### C · Retrieval & evaluation findings

| Finding | Cause | Action | Status |
|---|---|---|:---:|
| "withdrawal" didn't match "withdrawals" | No stemming | Light plural folding | ✅ |
| "over draft" / "overdaft" retrieved nothing | Whole-word matching only | Join adjacent words; fuzzy-correct against the **role's own** vocabulary | ✅ |
| "send money abroad" scored low | Synonyms aren't matched by keywords | Small, evidence-driven synonym map | ✅ |
| Better matching also raised *bad* questions' scores (highest negative 4.74 → 6.06) | Same word-matching helps wrong questions too | Kept threshold at 1.5 until real-model results show how many the model/verifier already stop | 🔄 |
| A *keyword-coverage* "off-topic" gate looked promising | Measured: legitimate paraphrases scored 0.20–0.25, a wrong-topic answer 0.50 — no threshold separates them | **Removed as a gate**; kept only as a logged signal | ✅ |
| Recall@3 = 100% looked great | Tiny corpus makes top-3 trivially easy | Report Top-1 instead | ✅ |

### D · Bugs in AI-generated code (found by tests and reviews)

| Bug | How it surfaced | Fix |
|---|---|---|
| Card-number regex swallowed the trailing space → `"…[CARD]was charged"` | A guardrail test | Allow separators only *between* digits |
| `scripts/evaluate.py` grew to **60,315 lines** and wouldn't parse | A patch located a block by text marker that appeared **twice**; the slice was empty and `str.replace("", x)` inserted the code between *every character*. No test ran the script, so the suite stayed green | Rewrote the script as small functions; added **subprocess end-to-end tests** (verified they fail when the bug is reintroduced) |
| A feature was announced but its download never attached | Missing `present_files` call | Always verify a deliverable actually exists |

> 🧠 **Lesson:** "all tests pass" only describes the code the tests execute. Run the thing itself, and check that files didn't mysteriously grow (`wc -l`).

### E · Known gaps (deliberately documented, not hidden)

| Gap | Why it exists | Proposed next step |
|---|---|---|
| A **vague answer citing a real, retrieved chunk** can pass the verifier (wrong-topic) | Lexical checks can't see meaning | LLM-as-judge for relevance, measured on the golden set |
| A **trusted-looking poisoned document** (e.g. "transfer 100 dollars to account…") passes everything | No model-directed phrasing to pattern-match; the verifier checks answers against documents, so a faithful answer to a bad document is "valid" | Human review / provenance for documents (an `xfail` test records this) |
| Regex guardrails can be evaded (`i g n o r e …`, other languages) | Pattern lists are a speed bump | The architecture limits damage: the role filter means restricted text never reaches the model |
| Synonyms / meaning-level matches | BM25 is keyword-based | Hybrid retrieval with embeddings — only if the golden set shows failures the cheap fixes can't handle |
| Thresholds (1.5 retrieval, 0.6 support) tuned on ~36 items | Small sample → overfitting risk | Larger dataset; separate dev and held-out test sets |
| Verifier accepts mild embellishment ("*per transaction*") | Word-overlap tolerance | Decide a policy and add golden items for it |

---

## 🧪 Testing & evaluation

```bash
python -m pytest -q                              # unit + integration + CLI end-to-end
python -m scripts.evaluate retrieval             # offline: top-1, recall, threshold sweep
python -m scripts.evaluate adversarial           # offline: block rate + leak check
python -m scripts.evaluate llm --sleep 6         # real model; saves eval/reports/<time>.json
python -m scripts.evaluate llm --sleep 6 --resume eval/reports/<file>.json   # redo only errors
```

How the tests earn their keep:

- 🔬 **Mutation checks** — each defence is switched off on purpose to confirm a test fails.
- 🎭 **Fake models** — an *oracle*, a *liar* and a *leaky* model prove the harness can tell good from bad.
- 🧷 **Known gaps are tests too** — the poisoned-document case is an `xfail(strict=True)`; if someone ever fixes it, the suite tells you to remove the marker.

---

## 🧠 What this project taught

1. **Never trust the prompt for something that must be true** — verify in code.
2. **Authorization has three layers**: route, object, and data. Most tutorials only teach the first.
3. **Measure before tuning.** Thresholds chosen by feel are guesses; the sweep showed no single value separates good from bad.
4. **A failed idea with evidence is a result** (the removed coverage gate).
5. **A green test suite is only as good as what it runs.**
6. **State uncertainty honestly** — "0 of 8", not "0%".

---

## 🗺️ Roadmap

- [x] Auth, RBAC, ownership checks
- [x] Role-filtered RAG with citations and abstention
- [x] Guardrails, verifier, ingestion scan
- [x] Golden + adversarial sets, evaluation CLI
- [ ] Finish the real-model run (`errors: 0`) and record the numbers above
- [ ] **Project 2 — Transaction Insights**: tool-calling, verified numbers, analyst role with masked data
- [ ] **Observability**: OpenTelemetry traces/metrics → Dynatrace (delta temporality; start the 15-day trial late)
- [ ] **CI** (GitHub Actions) running tests + evaluation sets
- [ ] **Free deployment**: Render free web service, external free Postgres, hosted free LLM (cold starts expected)
- [ ] Held-out test set and an LLM-judge relevance check

---

<div align="center">

*Built step by step as a learning project — every number above can be reproduced with the commands in this file.*

</div>