"""Shared Gemini LLM client for baseline.py and brew_buddy.py."""

import os
from pathlib import Path
import re
import time
from dotenv import load_dotenv

# Load .env from part_b_brew_buddy/ or prototype-1/ root
_THIS_DIR = Path(__file__).resolve().parent
load_dotenv(_THIS_DIR / ".env")
load_dotenv(_THIS_DIR.parent / ".env")


# Approximate Gemini API pricing in USD per 1M tokens (Standard tier)
# Used for transparent cost estimation in evaluate.py
MODEL_PRICING_USD_PER_1M = {
    "gemini-3-flash-preview": {"input": 0.30, "output": 2.50},
    "gemini-3.8-flash": {"input": 0.30, "output": 2.50},
    "gemini-3.7-flash": {"input": 0.30, "output": 2.50},
    "gemini-3.5-flash": {"input": 0.30, "output": 2.50},
    "gemini-3.5-flash-lite": {"input": 0.10, "output": 0.40},
    "gemini-3.1-flash-lite": {"input": 0.10, "output": 0.40},
    "gemini-2.5-flash": {"input": 0.30, "output": 2.50},
    "gemini-2.5-flash-lite": {"input": 0.10, "output": 0.40},
    "gemini-2.0-flash": {"input": 0.10, "output": 0.40},
}


def estimate_cost_inr(
    model: str,
    input_tokens: int,
    output_tokens: int,
    usd_to_inr: float | None = None,
) -> float:
    """Compute estimated cost in INR for a single call given token counts."""
    if usd_to_inr is None:
        usd_to_inr = float(os.getenv("USD_TO_INR", "86.0"))
    pricing = MODEL_PRICING_USD_PER_1M.get(
        model, MODEL_PRICING_USD_PER_1M["gemini-3-flash-preview"]
    )
    usd = (input_tokens / 1_000_000) * pricing["input"] + (
        output_tokens / 1_000_000
    ) * pricing["output"]
    return usd * usd_to_inr


def call_gemini(
    system: str, user: str, model: str, max_output_tokens: int = 240
) -> tuple[str, int, int]:
    """Call Google Gemini via google-genai SDK and return (text, input_tokens, output_tokens)."""
    if os.getenv("MOCK_LLM") == "1":
        # Deterministic offline mode for unit/smoke testing without network or API spend
        approx_in = max(1, (len(system) + len(user)) // 4)
        text = f"[MOCK:{model}] Received query ({len(user)} chars) with {len(system)} system chars."
        approx_out = max(1, len(text) // 4)
        return text, approx_in, approx_out

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Copy .env.example to .env and add your key, "
            "or set MOCK_LLM=1 for offline testing."
        )

    from google import genai
    from google.genai import errors, types

    client = genai.Client(api_key=api_key)
    config_kwargs = dict(
        system_instruction=system,
        temperature=0.25,
        max_output_tokens=max_output_tokens,
    )
    if "flash" in model and "lite" not in model:
        config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)

    max_attempts = 4
    response = None
    for attempt in range(max_attempts):
        try:
            response = client.models.generate_content(
                model=model,
                contents=user,
                config=types.GenerateContentConfig(**config_kwargs),
            )
            break
        except (errors.ClientError, errors.ServerError) as exc:
            msg = str(exc)
            is_retryable = "429" in msg or "RESOURCE_EXHAUSTED" in msg or "503" in msg
            if not is_retryable or attempt == max_attempts - 1:
                raise
            # Abort early if daily quota (not per-minute) is exhausted
            if "PerDay" in msg or "hours" in msg:
                raise
            delay_match = re.search(r"retry in (\d+(?:\.\d+)?)s", msg, flags=re.IGNORECASE)
            wait_s = float(delay_match.group(1)) + 1.5 if delay_match else 15.0 * (attempt + 1)
            time.sleep(min(wait_s, 65.0))

    answer_text = (response.text or "").strip()
    usage = getattr(response, "usage_metadata", None)
    input_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
    output_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
    return answer_text, input_tokens, output_tokens
