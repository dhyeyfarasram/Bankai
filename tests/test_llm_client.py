import json

import httpx
import pytest

from bankai_core.llm import LLMError, OpenAICompatClient


def make_client(handler, api_key="", **kw):
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return OpenAICompatClient("http://localhost:11434/v1/", api_key, "my-model",
                              http_client=http, **kw)


def ok_handler(seen):
    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "hello"}}]})
    return handler


def test_request_shape_and_response_parsing():
    seen = {}
    out = make_client(ok_handler(seen)).complete("SYS", "USR")
    assert out == "hello"
    assert seen["url"] == "http://localhost:11434/v1/chat/completions"
    assert seen["body"]["model"] == "my-model" and seen["body"]["temperature"] == 0
    assert seen["body"]["messages"] == [{"role": "system", "content": "SYS"},
                                        {"role": "user", "content": "USR"}]
    assert "response_format" not in seen["body"]


def test_no_auth_header_when_no_key_but_present_when_set():
    seen = {}
    make_client(ok_handler(seen)).complete("s", "u")
    assert "authorization" not in seen["headers"]
    make_client(ok_handler(seen), api_key="sekret").complete("s", "u")
    assert seen["headers"]["authorization"] == "Bearer sekret"


def test_json_mode_adds_response_format():
    seen = {}
    make_client(ok_handler(seen), json_mode=True).complete("s", "u")
    assert seen["body"]["response_format"] == {"type": "json_object"}


def test_http_error_becomes_llmerror_with_status_only():
    c = make_client(lambda r: httpx.Response(404, text="model 'x' not found SECRETBODY"),
                    api_key="sekret")
    with pytest.raises(LLMError) as e:
        c.complete("s", "u")
    assert "404" in str(e.value)
    assert "SECRETBODY" not in str(e.value) and "sekret" not in str(e.value)


def test_timeout_and_connection_errors_become_llmerror():
    def boom(request):
        raise httpx.ReadTimeout("slow", request=request)
    with pytest.raises(LLMError):
        make_client(boom).complete("s", "u")


@pytest.mark.parametrize("payload", [{}, {"choices": []}, {"choices": [{"message": {}}]}])
def test_unexpected_response_shapes_become_llmerror(payload):
    c = make_client(lambda r: httpx.Response(200, json=payload))
    with pytest.raises(LLMError):
        c.complete("s", "u")


def test_non_json_body_becomes_llmerror():
    with pytest.raises(LLMError):
        make_client(lambda r: httpx.Response(200, text="<html>oops</html>")).complete("s", "u")


# ---------------- retry behaviour ----------------
def retry_client(responses, **kw):
    calls, sleeps = [], []
    it = iter(responses)

    def handler(request):
        calls.append(1)
        return next(it)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    c = OpenAICompatClient("http://x/v1", "", "m", http_client=http,
                           sleep_fn=sleeps.append, **kw)
    return c, calls, sleeps


OK = httpx.Response(200, json={"choices": [{"message": {"content": "done"}}]})


def test_429_is_retried_and_retry_after_is_honored():
    c, calls, sleeps = retry_client([httpx.Response(429, headers={"retry-after": "3"}), OK])
    assert c.complete("s", "u") == "done"
    assert len(calls) == 2 and sleeps == [3.0]


def test_backoff_when_no_retry_after_header():
    c, calls, sleeps = retry_client([httpx.Response(429)] * 3, max_retries=2)
    with pytest.raises(LLMError, match="429"):
        c.complete("s", "u")
    assert len(calls) == 3 and sleeps == [1.0, 2.0]


def test_client_errors_like_400_are_not_retried():
    c, calls, sleeps = retry_client([httpx.Response(400)])
    with pytest.raises(LLMError, match="400"):
        c.complete("s", "u")
    assert len(calls) == 1 and sleeps == []


def test_wait_longer_than_cap_is_not_waited():
    c, calls, sleeps = retry_client([httpx.Response(429, headers={"retry-after": "120"})],
                                    max_wait=20.0)
    with pytest.raises(LLMError, match="429"):
        c.complete("s", "u")
    assert len(calls) == 1 and sleeps == []
