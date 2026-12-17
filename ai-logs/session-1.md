# AI Coding & Verification Session Log (`session-1.md`)

> Sanitized session transcript covering architecture verification, assignment-rubric audit, bug fixes, and automated test validation for Daily Brew (`prototype-1`).

---

## 1. Initial Context & Guardrails Provided (`CLAUDE.md` / `AGENTS.md`)
- Instructed the AI coding assistant to preserve `part_b_brew_buddy/baseline.py`, starter KB entries (`kb-001`..`kb-005`), and starter CSV seed rows (`DB10231`–`DB10234`, `T501`–`T502`).
- Required keeping all API secrets strictly in `.env` (gitignored) and avoiding heavy JS/Python frameworks so the project runs in under 5 minutes via `python start.py`.

## 2. Automated Verification Run (`python start.py --check-only`)
Executed `python start.py --check-only` in `prototype-1/`:
- `[1/4] Checking Python & dependencies... OK: Python 3.13.7 with dotenv, google-genai, pytest`
- `[2/4] Validating Part A JSON configs & JS syntax... OK`
- `[3/4] Running Part B and Part C pytest suites... 15 passed in 0.94s`
- `[4/4] Running offline Part B smoke check (MOCK_LLM=1)... OK: baseline_in=2841 -> mine_in=335, skip=0, barrier=0`

## 3. Rubric Audit & Bugs Caught During Visual Inspection

### Bug 1: CSS `display` rules overrode HTML `[hidden]` in Part A and Part C
- **Prompt / Check:** Audited the live rendered views of `/store/?product=classic` and `/support/` (`Delayed (>7d)` tab) via headless Chrome DevTools frames.
- **Observation:**
  - On `/store/?product=classic`, `#store-catalog-view` had `display: flex` in `part_a_product_page/styles.css`, overriding the HTML `hidden` attribute and leaving an empty catalog hero block visible above the product page.
  - On `/support/`, clicking the `Delayed (>7d)` tab set `hidden = true` on `#tickets-list`, `#ticket-filters-bar`, and `#tickets-pagination`, but `.filters-bar` (`display: grid`) and `.tickets-stack` (`display: flex`) kept them visible above the delayed orders table.
- **Fix Applied:** Added `[hidden] { display: none !important; }` to both `shared/theme.css` and `part_a_product_page/styles.css`.

### Bug 2: Documentation alignment against rubric & code
- Updated `README.md` to match the exact model names in `part_b_brew_buddy/router.py` (`gemini-3.5-flash-lite` / `gemini-3-flash-preview` / `gemini-3.7-flash`) and added the explicit rationale for why each Part B optimization was selected.
- Updated `CLAUDE.md` to reflect the 100,000-row (1 lakh) SQLite dataset in `part_c_support_tool/`.
- Cleaned up placeholder guidance in `AI_NOTES.md` and exported this session log to `/ai-logs`.

## 4. Key Measured Results Confirmed (`token_cost_report.csv`)
- **Part B (15-Question Live Gemini + LLM-as-a-Judge):**
  - Baseline: `3151.2` avg input tokens, `72.7` avg output tokens, `₹96.92` est. cost / 1,000 questions, `46.89s` avg latency, `15/15` good answers.
  - Optimized (`brew_buddy.py`): `252.1` avg input tokens (**-92.0%**), `52.9` avg output tokens, `₹10.30` est. cost / 1,000 questions (**-89.4%**), `33.00s` avg latency, `15/15` good answers.
- **Part C (1 Lakh Orders SQLite Scaling):**
  - Indexed `order_id`, `awb`, and `(customer_phone, created_at DESC)` B-tree lookups verified via `EXPLAIN QUERY PLAN` (`SEARCH orders USING INDEX`).
