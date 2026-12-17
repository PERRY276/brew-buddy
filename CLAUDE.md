# Daily Brew Take-Home Assignment — Agent & Project Guide

## Project Overview
This repository (`prototype-1`) implements **Daily Brew**'s take-home assignment across all three parts:
- `part_b_brew_buddy/`: Mandatory AI customer assistant optimization (KB, baseline, optimized pipeline, eval suite).
- `part_a_product_page/`: Mobile-first JSON-driven product page template + date-gated offer banner.
- `part_c_support_tool/`: "Where is my order?" internal support tool backed by SQLite + 100,000 (1 lakh) generated orders & 500+ tickets.

## Conventions
- Keep API keys strictly in `.env` (never commit `.env`; document variables in `.env.example`).
- Do **not** delete or break `part_b_brew_buddy/baseline.py`; all optimizations must live alongside it so `evaluate.py` can compare `Baseline` vs `Mine` fairly.
- Always preserve the exact starter KB entries (`kb-001` through `kb-005`) and starter CSV rows (`DB10231`–`DB10234`, `T501`–`T502`).
- Use Python 3.10+ standard library + minimal dependencies (`google-genai`, `python-dotenv`, `pytest` optional) so the project runs in under 5 minutes.
- Prefer plain HTML/CSS/vanilla JS for frontend UIs (`part_a_product_page` and `part_c_support_tool`) so there is no heavy build step.

## How to Run
- **Part B:** `cd part_b_brew_buddy` -> `python evaluate.py` (uses `.env` for `GEMINI_API_KEY`, or `--mock` for offline structural verification).
- **Part A:** Serve `part_a_product_page/` via `python -m http.server 8080` (JSON fetch requires HTTP).
- **Part C:** `cd part_c_support_tool` -> `python generate_data.py` -> `python server.py` (runs web UI at `http://localhost:8000`).

## What Not To Do
- Never fabricate token counts, latency numbers, or LLM quality scores in `README.md` — always run `evaluate.py` with a live API key and record measured results.
- Never give medical advice in Brew Buddy prompts or hardcoded replies.
- Do not hardcode product copy or active promotions into HTML templates.
