"""Send one tiny request through our client. Usage:  python -m scripts.try_llm"""
import sys
import time

from bankai_core.config import get_settings
from bankai_core.llm import LLMError, OpenAICompatClient

cfg = get_settings()
if not cfg.llm_model or not cfg.llm_api_key:
    sys.exit("Set LLM_API_KEY and LLM_MODEL in .env (see README / provider console).")

client = OpenAICompatClient(cfg.llm_base_url, cfg.llm_api_key, cfg.llm_model,
                            cfg.llm_timeout_seconds, json_mode=cfg.llm_json_mode)
start = time.time()
try:
    out = client.complete('Reply with JSON only, like {"ok": true}.', "Say ok.")
except LLMError as exc:
    sys.exit(f"LLM call failed ({exc}).\n"
             "  - HTTP 401/403 -> API key wrong or missing\n"
             "  - HTTP 404     -> model name wrong (copy it from the provider's model list)\n"
             "  - HTTP 400     -> run `python -m scripts.debug_prompt` to see the provider's message\n"
             "  - HTTP 429     -> free-tier rate limit; wait a minute\n"
             "  - timeout / connection -> network issue or wrong LLM_BASE_URL")
print(out)
print(f"({time.time() - start:.1f}s)")
