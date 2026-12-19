"""LLM access behind a tiny interface, so the rest of the app (and the tests)
never depends on a specific provider."""
from typing import Protocol

import time

import httpx


class LLMError(Exception):
    """Provider unreachable, rate-limited, or returned something unusable."""


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class OpenAICompatClient:
    """Works with any server exposing POST {base_url}/chat/completions
    (Ollama, Groq, Gemini's compat endpoint, OpenRouter, ...)."""

    def __init__(self, base_url: str, api_key: str, model: str,
                 timeout: float = 20.0, json_mode: bool = False,
                 http_client: httpx.Client | None = None,
                 max_retries: int = 2, max_wait: float = 20.0, sleep_fn=time.sleep):
        self._url = base_url.rstrip("/") + "/chat/completions"
        # Local servers (Ollama) need no key; only send the header if set.
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._model = model
        self._json_mode = json_mode
        # Injectable so tests can use httpx.MockTransport (no network).
        self._http = http_client or httpx.Client(timeout=timeout)
        self._max_retries = max_retries
        self._max_wait = max_wait        # never make a caller wait longer than this
        self._sleep = sleep_fn

    @staticmethod
    def _wait_seconds(response: httpx.Response, attempt: int) -> float:
        """Honor the server's Retry-After when it sends one, else back off 1s, 2s, 4s..."""
        header = response.headers.get("retry-after", "")
        try:
            return float(header)
        except ValueError:
            return float(2 ** attempt)

    def complete(self, system: str, user: str) -> str:
        body = {
            "model": self._model,
            "temperature": 0,          # same input -> (nearly) same output
            "max_tokens": 400,         # cap cost and rambling
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
        }
        if self._json_mode:
            body["response_format"] = {"type": "json_object"}
        attempt = 0
        while True:
            try:
                r = self._http.post(self._url, json=body, headers=self._headers)
                r.raise_for_status()
                return r.json()["choices"][0]["message"]["content"] or ""
            except httpx.HTTPStatusError as exc:
                code = exc.response.status_code
                if code in RETRYABLE_STATUS and attempt < self._max_retries:
                    wait = self._wait_seconds(exc.response, attempt)
                    if wait <= self._max_wait:      # a 2-minute wait is not worth it
                        self._sleep(wait)
                        attempt += 1
                        continue
                # status code is safe and useful; never include the body or headers
                raise LLMError(f"HTTP {code}") from exc
            except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
                raise LLMError(type(exc).__name__) from exc


class FakeLLM:
    """For tests: returns a scripted reply and records what it was sent."""

    def __init__(self, reply: str = '{"answer": null, "citations": []}'):
        self.reply = reply
        self.calls = 0
        self.last_system = ""
        self.last_user = ""

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        self.last_system, self.last_user = system, user
        return self.reply
