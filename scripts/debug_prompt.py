"""Send the REAL /ask prompt straight to the LLM server and print the raw
reply, including Ollama's error message.
Usage:  python -m scripts.debug_prompt "what is the overdraft fee"
Local debugging only (prints the response body, which we never expose in the API)."""
import sys
from pathlib import Path

import httpx

from bankai_core.config import get_settings
from bankai_core.rag.answering import SYSTEM_PROMPT, build_user_prompt
from bankai_core.rag.chunking import load_corpus
from bankai_core.rag.retriever import Retriever

cfg = get_settings()
question = " ".join(sys.argv[1:]) or "what is the overdraft fee"

retriever = Retriever(load_corpus(Path("data/docs")))
hits = retriever.search(question, "customer", k=3)
user_prompt = build_user_prompt(question, hits)

body = {"model": cfg.llm_model, "temperature": 0, "max_tokens": 400,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": user_prompt}]}
if cfg.llm_json_mode:
    body["response_format"] = {"type": "json_object"}

url = cfg.llm_base_url.rstrip("/") + "/chat/completions"
print("url        :", url)
print("model      :", repr(cfg.llm_model))
print("json_mode  :", cfg.llm_json_mode)
print("hits       :", [(h.chunk.chunk_id, round(h.score, 2)) for h in hits])
print("prompt size:", len(SYSTEM_PROMPT) + len(user_prompt), "characters")

headers = {"Authorization": f"Bearer {cfg.llm_api_key}"} if cfg.llm_api_key else {}
r = httpx.post(url, json=body, headers=headers, timeout=cfg.llm_timeout_seconds)
print("\nSTATUS:", r.status_code)
print("rate-limit headers:", {k: v for k, v in r.headers.items()
                            if k.lower().startswith(("x-ratelimit", "retry-after"))})
print(r.text[:1500])
