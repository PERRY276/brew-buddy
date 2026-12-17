# Daily Brew — Tech Intern Take-Home Assignment (Prototype 1)

This repository implements **Part B (Mandatory)** plus **Part A** and **Part C** for the fictional D2C coffee brand **Daily Brew**.

---

## Quick Start (< 5 Minutes)

### 1. One-Command Setup & Run (Any Device)
```bash
cd prototype-1
pip install -r requirements.txt
cp .env.example .env   # Windows PowerShell: Copy-Item .env.example .env (add your GEMINI_API_KEY)
python start.py        # Runs all test suites + launches unified Daily Brew app on http://127.0.0.1:8000
```
Once started, all three connected modules share one Daily Brew design language & navigation bar:
- **Store (Part A):** `http://127.0.0.1:8000/store/` (`?product=classic`, `?product=hazelnut`, `?date=2027-01-10`)
- **Brew Buddy AI (Part B):** `http://127.0.0.1:8000/assistant/` (live chat + route/token telemetry + `token_cost_report.csv` viewer)
- **Support Ops (Part C):** `http://127.0.0.1:8000/support/` (1 lakh orders SQLite search, ticket filters, pagination, Brew Buddy policy lookup)

Useful flags:
- `python start.py --check-only` — run all test suites & asset checks without starting the web server (also runs in GitHub Actions CI).
- `python start.py --skip-tests --port 8000` — launch immediately.

### 2. Re-run Part B Live Evaluation (Optional)
```bash
cd part_b_brew_buddy
python evaluate.py --judge
```
> **Offline check (no API key needed):** `MOCK_LLM=1 python evaluate.py` or `pytest -v`.

---

## Part B: Brew Buddy Results & Architecture

### Optimizations Implemented
1. **Invalid & Off-Topic Barrier (`router.py`):** Blocks empty/gibberish inputs (`barrier_invalid_query`) and irrelevant non-coffee/non-order queries (`barrier_off_topic`, e.g., *"Who won the IPL?"*) before calling any LLM (**0 tokens**), returning a polite default reply instead of wasting API spend.
2. **BM25 + Hinglish-Aware Retrieval (`retriever.py`):** Instead of pasting all 40 KB entries into every prompt, retrieves only the top-3 relevant entries (`kb/*.txt`) with Hinglish synonym expansion (e.g. `kitne din chalega` -> `days finish within shelf life`, `kaise banate` -> `make prepare mix`).
3. **LLM-Skip for Pure Order Status (`router.py`):** Unambiguous tracking queries (e.g. *"My order hasn't arrived yet, where is it?"*) skip the LLM entirely and return the `kb-004` support-handover reply at **0 tokens**. Compound queries (e.g. *"leaked and refund"*) bypass the skip so they still get a tailored response.
4. **Option 1 + Option 2 Model Routing (`router.py`):** Combines deterministic rules (medical/safety, angry/damage complaints, multi-part queries) with retrieval-confidence & cross-topic ambiguity checks: simple single-fact lookups go to `gemini-3.5-flash-lite`, while high-stakes, ambiguous, or low-confidence domain queries go to full Flash (`gemini-3-flash-preview` / `gemini-3.7-flash`).
5. **Normalized Response Cache (`cache.py`):** Normalizes punctuation/casing/whitespace so repeat questions serve in ~0 ms with 0 tokens (kept cold during the 15-question eval so token savings reflect real uncached traffic).

**Why we chose this combination:**
- **BM25 + Hinglish synonyms** directly eliminates the 3,000+ token prompt bloat on every request without needing a heavy vector DB or embedding API calls.
- **Pre-LLM barriers & order-status skip** eliminate 100% of API spend on zero-value or deterministic tracking queries (`Q5`, `Q10`).
- **Two-tier routing** preserves full-model accuracy on sensitive medical/safety and angry complaint tickets while cutting per-token rates by 3×–6× on routine FAQ lookups.
- **Normalized caching** makes repeated customer questions (and typos/punctuation variants) free and instant in production.

### Cost Formula
Using Google Gemini Standard tier rates (`USD_TO_INR = 86`):
- Full Flash (`gemini-3-flash-preview` / `gemini-3.8-flash` / `gemini-3.7-flash`): `$0.30 / 1M` input tokens (`₹25.80 / 1M`), `$2.50 / 1M` output tokens (`₹215.00 / 1M`)
- Lite Flash (`gemini-3.5-flash-lite` / `gemini-3.1-flash-lite`): `$0.10 / 1M` input tokens (`₹8.60 / 1M`), `$0.40 / 1M` output tokens (`₹34.40 / 1M`)

$$\text{Cost per 1,000 questions (₹)} = \frac{1000}{N} \sum_{i=1}^{N} \left(\frac{\text{in}_i}{10^6} \cdot P_{\text{in}}(m_i) + \frac{\text{out}_i}{10^6} \cdot P_{\text{out}}(m_i)\right) \times 86$$

### Evaluation Table (15 Questions — Live Gemini Run + LLM-as-a-Judge)
Measured via `python evaluate.py --judge` against the 40-entry KB (`eval/questions.txt` vs `eval/expected.md`, cold cache):

| Version | Avg input tokens | Avg output tokens | Est. cost per 1,000 questions (₹) | Avg latency (s) | Good answers (out of 15) |
|---|---:|---:|---:|---:|---:|
| Baseline | 3151.2 | 72.7 | ₹96.92 | 46.89 | 15 / 15 |
| Mine | 252.1 | 52.9 | ₹10.30 | 33.00 | 15 / 15 |

- **92.0% input token reduction** (`3151.2` → `252.1`) and **89.4% cost reduction** (`₹96.92` → `₹10.30` per 1,000 questions) with **identical 15/15 quality**.
- **Zero-token routes:** Q5 (*"Who won the IPL?"*) stopped at `barrier_off_topic` (`0` tokens, `0.001s`); Q10 (*"My order hasn't arrived yet..."*) handled by `skip_llm_order_status` (`0` tokens, `0.0001s`); repeat query check (*"Cold brew kitne din chalega??"*) hit `cache_hit` (`0` tokens).
- *Note on free-tier model rotation during the live run:* Because Google AI Studio's free tier enforces a 20 requests/day cap per Flash model (`gemini-3-flash-preview`, `gemini-3.8-flash`/`3.7-flash`), `Baseline` ran across `gemini-3-flash-preview` (Q1–10) and `gemini-3.8-flash` (Q11–15), while `Mine` routed simple lookups to `gemini-3.5-flash-lite` (5 calls, `2.5–8.5s`), complex/safety queries to `gemini-3.7-flash` (5 calls) / `gemini-3.1-flash-lite` (3 calls after `3.8/3.7` hit the 20 RPD bucket), and barrier/skip queries to `none` (2 calls).

### Bonus: Multi-Country Support (Dubai / UAE)
Handled via a lightweight market overlay (`part_b_brew_buddy/config_countries.json` + `country_config.py`). Instead of duplicating all 40 KB files, universal coffee/brewing/safety entries stay shared once, and only country-specific facts (AED pricing, same-day Dubai delivery SLA, COD fee, English/Arabic response instruction) are injected via `load_market_context("AE")`.

---

## Part A: Product Page + Offer Banner
- Pure HTML/CSS/JS mobile-first layout tested for `375px` viewports (`part_a_product_page/`).
- Zero hardcoded copy: `app.js` renders any product JSON (`data/classic_cold_brew.json`, `data/hazelnut_cold_brew.json`).
- Offer banner reads `config/offers.json` and auto-hides whenever today's date is outside `[start_date, end_date]`.
- Safe live release notes: see [part_a_product_page/RELEASE_PLAN.md](part_a_product_page/RELEASE_PLAN.md).

---

## Part C: "Where is my order?" Tool & Scaling to 1 Lakh (100,000) Orders
- Uses **SQLite** (`part_c_support_tool/db.py`) instead of linear CSV scanning.
- **Would search still be fast at 1 lakh (100,000) orders?** **Yes.** Searching a flat CSV is $O(N)$ per request (~100k row parses), whereas in SQLite every lookup (`order_id`, `awb`, `customer_phone`) uses a **B-tree index** ($O(\log N)$):
  - `order_id` (`PRIMARY KEY`) & `idx_orders_awb ON orders(awb)` — point lookups in $O(\log N)$.
  - `idx_orders_phone_created ON orders(customer_phone, created_at DESC)` — resolves all of a customer's orders newest-first in $O(\log N + k)$ without a separate sort step (`EXPLAIN QUERY PLAN` confirms `SEARCH orders USING INDEX idx_orders_phone_created`; benchmarked at **0.176 ms** on 100,000 rows).
  - `idx_orders_status_created ON orders(status, created_at)` — isolates delayed (`shipped` >7 days) orders without scanning delivered rows.
  - `idx_tickets_phone_status ON tickets(customer_phone, status)` — counts open tickets per customer in index order.

---

## What I'd Do Next With Another Week
1. **Part B:** Add embedding/hybrid reranking for misspelled Hinglish queries, log production misses to grow `eval/questions.txt` to 100+ golden cases, and run automated regression evals on every KB edit.
2. **Part A:** Add JSON Schema validation in CI, server-side/CDN edge rendering for SEO, and real cart/checkout state.
3. **Part C:** Integrate live courier webhook tracking (Delhivery/BlueDart APIs) to distinguish *"in transit"* from *"stuck at hub"*, plus role-based auth and audit logs for support actions.
