"""Normalized single-turn and composite follow-up response cache for Brew Buddy."""

import hashlib
import json
from pathlib import Path
import re


def normalize_query(text: str) -> str:
    """Normalize whitespace, casing, and trailing punctuation for cache keys."""
    cleaned = re.sub(r"[^\w\s]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def compute_kb_version(entries: list) -> str:
    """Compute a short deterministic hash of KB contents so KB edits auto-invalidate stale cache."""
    h = hashlib.sha256()
    for e in entries:
        h.update(f"{e.entry_id}:{e.topic}:{e.text}\n".encode("utf-8"))
    return h.hexdigest()[:8]


def build_cache_key(
    question: str,
    kb_version: str = "v1",
    prior_assistant: str = "",
    is_followup: bool = False,
) -> str:
    """Build single-turn or composite follow-up cache key."""
    if is_followup and prior_assistant:
        return f"{kb_version}::followup::{normalize_query(prior_assistant)}::affirmative"
    return f"{kb_version}::{normalize_query(question)}"


class ResponseCache:
    """JSON-backed cache for repeated questions and affirmative follow-ups."""

    def __init__(self, cache_path: Path):
        self.cache_path = cache_path
        self._data: dict[str, dict] = {}
        if cache_path.exists():
            try:
                with open(cache_path, encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    self._data = loaded
            except (json.JSONDecodeError, OSError):
                self._data = {}

    def get(self, question: str, key: str | None = None) -> dict | None:
        lookup_key = key if key is not None else normalize_query(question)
        return self._data.get(lookup_key)

    def set(self, question: str, payload: dict, key: str | None = None) -> None:
        store_key = key if key is not None else normalize_query(question)
        self._data[store_key] = payload
        with open(self.cache_path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2, ensure_ascii=False)
