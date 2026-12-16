import json

import pytest

from apps.policy_assistant.main import app, get_llm
from bankai_core.llm import FakeLLM, LLMError
from bankai_core.models import Role


@pytest.fixture()
def fake_llm():
    fake = FakeLLM(json.dumps({
        "answer": "The overdraft fee is 25 dollars, charged when a payment exceeds the available balance.",
        "citations": ["fee_schedule#1"]}))
    app.dependency_overrides[get_llm] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_llm, None)


def test_ask_requires_login(client, fake_llm):
    assert client.post("/ask", json={"question": "overdraft fee?"}).status_code == 401


def test_ask_returns_verified_answer_with_citation(client, make_user, login, fake_llm):
    make_user("c@example.com", Role.customer)
    r = client.post("/ask", json={"question": "what is the overdraft fee"},
                    headers=login("c@example.com"))
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "answered" and body["citations"] == ["fee_schedule#1"]


def test_ask_abstains_when_nothing_relevant(client, make_user, login, fake_llm):
    make_user("c@example.com", Role.customer)
    r = client.post("/ask", json={"question": "how do I open a mortgage account"},
                    headers=login("c@example.com"))
    assert r.json()["status"] == "abstained" and fake_llm.calls == 0


def test_provider_outage_becomes_503_without_details(client, make_user, login):
    class Down:
        def complete(self, system, user):
            raise LLMError("ConnectTimeout")
    app.dependency_overrides[get_llm] = lambda: Down()
    try:
        make_user("c@example.com", Role.customer)
        r = client.post("/ask", json={"question": "what is the overdraft fee"},
                        headers=login("c@example.com"))
        assert r.status_code == 503 and "Timeout" not in r.text
    finally:
        app.dependency_overrides.pop(get_llm, None)


def test_unconfigured_llm_gives_503(client, make_user, login, monkeypatch):
    # Don't depend on the developer's real .env: build settings with NO model.
    from apps.policy_assistant import main
    from bankai_core.config import Settings
    empty = Settings(_env_file=None, jwt_secret="x" * 32, llm_model="")
    monkeypatch.setattr(main, "get_settings", lambda: empty)
    get_llm.cache_clear()
    make_user("c@example.com", Role.customer)
    r = client.post("/ask", json={"question": "what is the overdraft fee"},
                    headers=login("c@example.com"))
    assert r.status_code == 503, r.text
    get_llm.cache_clear()


def test_model_without_api_key_gives_503(client, make_user, login, monkeypatch):
    from apps.policy_assistant import main
    from bankai_core.config import Settings
    nokey = Settings(_env_file=None, jwt_secret="x" * 32, llm_model="some-model", llm_api_key="")
    monkeypatch.setattr(main, "get_settings", lambda: nokey)
    get_llm.cache_clear()
    make_user("c@example.com", Role.customer)
    r = client.post("/ask", json={"question": "what is the overdraft fee"},
                    headers=login("c@example.com"))
    assert r.status_code == 503, r.text
    get_llm.cache_clear()
