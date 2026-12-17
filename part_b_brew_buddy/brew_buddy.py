"""Optimized Brew Buddy assistant: composite cache + barrier + order skip + hybrid retrieval + routing."""

import json
import time
from pathlib import Path

from cache import ResponseCache, build_cache_key, compute_kb_version
from llm_client import call_gemini
from retriever import BM25Retriever, load_kb_entries
from router import (
    ORDER_STATUS_CANNED_REPLY,
    ORDER_STATUS_HINGLISH_REPLY,
    check_greeting_or_ack,
    check_invalid_or_off_topic_barrier,
    is_affirmative_followup,
    is_hinglish_query,
    is_pure_order_status_query,
    select_model,
)

BASE_DIR = Path(__file__).resolve().parent

OPTIMIZED_SYSTEM_PROMPT = """You are Brew Buddy, Daily Brew's warm coffee assistant.
Answer ONLY from the KB snippets below in 2–3 short, gentle sentences (~35–60 words max), ending with one brief helpful follow-up question unless answering an accepted follow-up.
- Never invent facts or give medical advice (advise consulting a doctor for pregnancy, heart, sleep, diet/medical, or medication questions).
- Only say you're unsure and offer support if no snippet applies.
- {language_instruction}

KB SNIPPETS:
{kb_snippets}
"""

NON_CACHEABLE_ROUTES = {"health_safety_sensitive", "angry_or_damage_complaint"}

_KB_ENTRIES = load_kb_entries(BASE_DIR / "kb")
_KB_VERSION = compute_kb_version(_KB_ENTRIES)
_RETRIEVER = BM25Retriever(_KB_ENTRIES)
_DEFAULT_CACHE = ResponseCache(BASE_DIR / "cache_store.json")


def _extract_prior_turn(history: list[dict] | None) -> tuple[str, str]:
    """Return (prior_user_text, prior_assistant_text) from recent chat history."""
    prior_user = ""
    prior_assistant = ""
    if not history:
        return prior_user, prior_assistant
    for msg in reversed(history):
        role = msg.get("role")
        if role == "assistant" and not prior_assistant:
            prior_assistant = str(msg.get("text", "")).strip()
        elif role == "user" and not prior_user:
            prior_user = str(msg.get("text", "")).strip()
        if prior_user and prior_assistant:
            break
    return prior_user, prior_assistant


def _zero_token_result(
    question: str,
    answer_text: str,
    route: str,
    start: float,
    retrieved_ids: list[str] | None = None,
    model: str = "none",
) -> dict:
    return {
        "question": question,
        "answer": answer_text,
        "model": model,
        "route": route,
        "retrieved_ids": retrieved_ids or [],
        "input_tokens": 0,
        "output_tokens": 0,
        "latency_s": round(time.time() - start, 4),
    }


def answer(
    question: str,
    use_cache: bool = True,
    top_k: int = 3,
    cache_store: ResponseCache | None = None,
    history: list[dict] | None = None,
) -> dict:
    """Answer a customer question using composite cache, barrier, order skip, retrieval, and routing."""
    start = time.time()
    cache = cache_store or _DEFAULT_CACHE

    prior_user, prior_assistant = _extract_prior_turn(history)
    is_followup = bool(prior_assistant and is_affirmative_followup(question))
    effective_query = (
        f"{prior_user} {prior_assistant} {question}".strip() if is_followup else question
    )
    cache_key = build_cache_key(
        question,
        kb_version=_KB_VERSION,
        prior_assistant=prior_assistant,
        is_followup=is_followup,
    )

    # 1. Single-turn or composite follow-up cache lookup
    if use_cache:
        cached = cache.get(question, key=cache_key)
        if cached is not None:
            return _zero_token_result(
                question,
                cached["answer"],
                "cache_hit",
                start,
                retrieved_ids=cached.get("retrieved_ids", []),
                model="cache",
            )

    # 2. Greetings / acknowledgements & pre-retrieval safety/gibberish barrier (single-turn only)
    if not is_followup:
        greeting = check_greeting_or_ack(question)
        if greeting is not None:
            return _zero_token_result(question, greeting[0], greeting[1], start)

        pre_barrier = check_invalid_or_off_topic_barrier(
            question, retrieved=None, kb_vocab=_RETRIEVER.kb_vocab
        )
        if pre_barrier and pre_barrier[1] in (
            "barrier_invalid_query",
            "barrier_unsafe_or_prompt_injection",
        ):
            return _zero_token_result(question, pre_barrier[0], pre_barrier[1], start)

    # 3. Skip LLM entirely for unambiguous order-status tracking queries
    hinglish = is_hinglish_query(effective_query)
    if not is_followup and is_pure_order_status_query(question):
        result = _zero_token_result(
            question,
            ORDER_STATUS_HINGLISH_REPLY if hinglish else ORDER_STATUS_CANNED_REPLY,
            "skip_llm_order_status",
            start,
            retrieved_ids=["kb-004"],
        )
        if use_cache:
            cache.set(question, result, key=cache_key)
        return result

    # 4. Retrieve top-k KB entries (4 slots for compound multi-part queries)
    q_lower = effective_query.lower()
    is_compound = (
        (" and " in q_lower or " compared to " in q_lower or " aur " in q_lower)
        and len(q_lower.split()) >= 8
    )
    retrieved = _RETRIEVER.search(effective_query, top_k=max(top_k, 4) if is_compound else top_k)

    # 5. Post-retrieval barrier: block unrelated off-topic queries at 0 LLM tokens
    if not is_followup:
        post_barrier = check_invalid_or_off_topic_barrier(
            question, retrieved=retrieved, kb_vocab=_RETRIEVER.kb_vocab
        )
        if post_barrier is not None:
            result = _zero_token_result(question, post_barrier[0], post_barrier[1], start)
            if use_cache:
                cache.set(question, result, key=cache_key)
            return result

    retrieved_ids = [entry.entry_id for entry, score in retrieved if score > 0]
    positive_entries = [entry.raw for entry, score in retrieved if score > 0]
    snippets_text = (
        "\n\n".join(positive_entries)
        if positive_entries
        else "(No matching knowledge base entries found.)"
    )

    # 6. Model routing (Option 1 rules + Option 2 retrieval confidence)
    model, base_route = select_model(effective_query, retrieved)
    route_reason = "context_followup" if is_followup else base_route

    language_instruction = (
        "LANGUAGE: Reply ONLY in natural Hinglish (Romanized Hindi + English), never pure English or Devanagari."
        if hinglish
        else "LANGUAGE: Reply in natural English."
    )
    system_prompt = OPTIMIZED_SYSTEM_PROMPT.format(
        kb_snippets=snippets_text,
        language_instruction=language_instruction,
    )
    user_payload = (
        f"Previous question: {prior_user}\n"
        f"Your previous reply: {prior_assistant}\n"
        f"Customer follow-up: {question}\n"
        "Fulfill the follow-up tip/help you just offered concisely from the KB snippets."
        if is_followup
        else question
    )

    text, tok_in, tok_out = call_gemini(system_prompt, user_payload, model=model)
    result = {
        "question": question,
        "answer": text,
        "model": model,
        "route": route_reason,
        "retrieved_ids": retrieved_ids,
        "input_tokens": tok_in,
        "output_tokens": tok_out,
        "latency_s": round(time.time() - start, 2),
    }

    if use_cache and base_route not in NON_CACHEABLE_ROUTES:
        cache.set(question, result, key=cache_key)
    return result


if __name__ == "__main__":
    eval_path = BASE_DIR / "eval" / "questions.txt"
    with open(eval_path, encoding="utf-8") as f:
        questions = [q.strip() for q in f if q.strip()]
    results = [answer(q, use_cache=False) for q in questions]
    out_path = BASE_DIR / "results_mine.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print("done:", len(results), "questions")
