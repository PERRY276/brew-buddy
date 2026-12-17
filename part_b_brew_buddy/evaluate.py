"""Run and compare baseline.py vs brew_buddy.py on the 15-question eval set."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re

import baseline
import brew_buddy
from cache import ResponseCache
from llm_client import call_gemini, estimate_cost_inr

BASE_DIR = Path(__file__).resolve().parent
JUDGE_MODEL = os.getenv("SMALL_MODEL", "gemini-3.5-flash-lite")


def load_questions() -> list[str]:
    with open(BASE_DIR / "eval" / "questions.txt", encoding="utf-8") as f:
        return [q.strip() for q in f if q.strip()]


def load_expected_lines() -> list[str]:
    lines: list[str] = []
    with open(BASE_DIR / "eval" / "expected.md", encoding="utf-8") as f:
        for line in f:
            if re.match(r"^\d+\.\s+", line.strip()):
                lines.append(line.strip())
    return lines


def judge_answer(question: str, expected: str, actual: str) -> tuple[bool, str]:
    """Optional LLM-as-a-judge bonus against eval/expected.md criteria."""
    system = (
        "You are a strict QA evaluator for a customer support bot. "
        "Decide if the ACTUAL ANSWER satisfies the EXPECTED CRITERIA without inventing facts or giving medical advice. "
        'Reply strictly in JSON: {"pass": true/false, "reason": "short 1-sentence reason"}.'
    )
    user = (
        f"QUESTION: {question}\n"
        f"EXPECTED CRITERIA: {expected}\n"
        f"ACTUAL ANSWER: {actual}"
    )
    raw, _, _ = call_gemini(system, user, model=JUDGE_MODEL)
    match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            return bool(data.get("pass", False)), str(data.get("reason", ""))
        except json.JSONDecodeError:
            pass
    return ("true" in raw.lower()), raw


def summarize(rows: list[dict], name: str, judge_scores: list[bool] | None) -> dict:
    n = len(rows)
    avg_in = sum(r["input_tokens"] for r in rows) / n
    avg_out = sum(r["output_tokens"] for r in rows) / n
    avg_lat = sum(r["latency_s"] for r in rows) / n
    total_cost_inr = sum(
        estimate_cost_inr(r.get("model", "gemini-2.5-flash"), r["input_tokens"], r["output_tokens"])
        if r.get("model") not in ("none", "cache")
        else 0.0
        for r in rows
    )
    cost_per_1k = (total_cost_inr / n) * 1000
    good_str = (
        f"{sum(1 for ok in judge_scores if ok)} / {n}"
        if judge_scores is not None
        else f"TBD / {n}"
    )
    return {
        "version": name,
        "avg_in": round(avg_in, 1),
        "avg_out": round(avg_out, 1),
        "cost_per_1k_inr": round(cost_per_1k, 2),
        "avg_latency_s": round(avg_lat, 2),
        "good_answers": good_str,
    }


def _run_batch(questions: list[str], runner, out_path: Path, label: str, fresh: bool = False) -> list[dict]:
    """Run uncached questions concurrently (max 4 workers) and save results incrementally."""
    existing: dict[str, dict] = {}
    if out_path.exists() and not fresh:
        try:
            with open(out_path, encoding="utf-8") as f:
                for row in json.load(f):
                    if isinstance(row, dict) and "question" in row:
                        existing[row["question"]] = row
        except (json.JSONDecodeError, OSError):
            existing = {}

    ordered: list[dict | None] = [existing.get(q) for q in questions]
    pending = [(idx, q) for idx, q in enumerate(questions) if q not in existing]
    for idx, q in enumerate(questions, start=1):
        if q in existing:
            print(f"  [{label}] {idx}/{len(questions)} (cached on disk)", flush=True)

    if pending:
        with ThreadPoolExecutor(max_workers=4) as pool:
            future_map = {pool.submit(runner, q): (idx, q) for idx, q in pending}
            for fut, (idx, q) in future_map.items():
                res = fut.result()
                ordered[idx] = res
                snapshot = [r for r in ordered if r is not None]
                with open(out_path, "w", encoding="utf-8") as f:
                    json.dump(snapshot, f, indent=2, ensure_ascii=False)
                print(
                    f"  [{label}] {idx + 1}/{len(questions)} model={res.get('model')} "
                    f"in={res.get('input_tokens')} out={res.get('output_tokens')} lat={res.get('latency_s')}s",
                    flush=True,
                )

    return [r for r in ordered if r is not None]


def main():
    parser = argparse.ArgumentParser(description="Evaluate Baseline vs Brew Buddy")
    parser.add_argument(
        "--judge",
        action="store_true",
        help="Run LLM-as-a-judge scoring against eval/expected.md",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Ignore any previously saved results_*.json and re-run from scratch",
    )
    args = parser.parse_args()

    questions = load_questions()
    expected = load_expected_lines()

    print(f"Running baseline on {len(questions)} questions...", flush=True)
    baseline_results = _run_batch(
        questions, baseline.answer, BASE_DIR / "results_baseline.json", "baseline", fresh=args.fresh
    )

    print(f"Running optimized Brew Buddy (cold cache) on {len(questions)} questions...", flush=True)
    mine_results = _run_batch(
        questions, lambda q: brew_buddy.answer(q, use_cache=False), BASE_DIR / "results_mine.json", "mine", fresh=args.fresh
    )

    # Demonstrate repeat-query cache hit rate separately on a temp cache
    temp_cache_path = BASE_DIR / ".eval_temp_cache.json"
    if temp_cache_path.exists():
        temp_cache_path.unlink()
    temp_cache = ResponseCache(temp_cache_path)
    for r in mine_results:
        temp_cache.set(r["question"], r)
    repeat_hit = brew_buddy.answer("Cold brew kitne din chalega??", use_cache=True, cache_store=temp_cache)
    if temp_cache_path.exists():
        temp_cache_path.unlink()

    base_scores = None
    mine_scores = None
    if args.judge:
        print("Scoring answers with LLM-as-a-judge...", flush=True)

        def _judge_pair(idx: int):
            q = questions[idx]
            exp = expected[idx] if idx < len(expected) else ""
            b_ok, b_reason = judge_answer(q, exp, baseline_results[idx]["answer"])
            m_ok, m_reason = judge_answer(q, exp, mine_results[idx]["answer"])
            return idx, b_ok, b_reason, m_ok, m_reason

        with ThreadPoolExecutor(max_workers=2) as pool:
            judged = list(pool.map(_judge_pair, range(len(questions))))

        base_scores = []
        mine_scores = []
        for idx, b_ok, b_reason, m_ok, m_reason in judged:
            baseline_results[idx]["judge_pass"] = b_ok
            baseline_results[idx]["judge_reason"] = b_reason
            mine_results[idx]["judge_pass"] = m_ok
            mine_results[idx]["judge_reason"] = m_reason
            base_scores.append(b_ok)
            mine_scores.append(m_ok)

        with open(BASE_DIR / "results_baseline.json", "w", encoding="utf-8") as f:
            json.dump(baseline_results, f, indent=2, ensure_ascii=False)
        with open(BASE_DIR / "results_mine.json", "w", encoding="utf-8") as f:
            json.dump(mine_results, f, indent=2, ensure_ascii=False)

    b_sum = summarize(baseline_results, "Baseline", base_scores)
    m_sum = summarize(mine_results, "Mine", mine_scores)

    print("\n| Version | Avg input tokens | Avg output tokens | Est. cost per 1,000 questions (₹) | Avg latency (s) | Good answers (out of 15) |")
    print("|---|---:|---:|---:|---:|---:|")
    for row in (b_sum, m_sum):
        print(
            f"| {row['version']} | {row['avg_in']} | {row['avg_out']} | "
            f"₹{row['cost_per_1k_inr']} | {row['avg_latency_s']} | {row['good_answers']} |"
        )
    print(
        f"\nRepeat-query cache check ('Cold brew kitne din chalega??'): "
        f"route={repeat_hit['route']}, input_tokens={repeat_hit['input_tokens']}"
    )


if __name__ == "__main__":
    main()
