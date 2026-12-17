# AI Collaboration Notes (`AI_NOTES.md`)

> Documented engineering observations while building and verifying Prototype 1 with AI coding assistance (see session transcripts in [ai-logs/](ai-logs/)).

## 3 Places Where the AI Got Something Wrong or Sub-Optimal (and How We Caught & Fixed It)

1. **`UPPER(order_id)` in SQLite `WHERE` clause disabled B-tree index usage (`part_c_support_tool/db.py`)**
   - **What happened:** The initial search query wrote `WHERE UPPER(order_id) = UPPER(?) OR UPPER(awb) = UPPER(?)`. Wrapping an indexed column in `UPPER(...)` forces SQLite into a full table scan instead of using the primary key / `idx_orders_awb` B-tree index.
   - **How we caught & fixed it:** Reviewed the query plan logic against the 1-lakh-orders scaling requirement, normalized the search input once in Python (`q_upper = q.upper()`), and queried `WHERE order_id = ? OR awb = ? OR customer_phone = ?` directly so B-tree indexes are used.

2. **Random order generator overwrote seed customer `Asha R`'s latest order status (`part_c_support_tool/generate_data.py`)**
   - **What happened:** When expanding `orders.csv` to 1,000 rows, picking randomly from the full `customers` list generated a newer December order for `9876500011` (`Asha R`), overriding her starter latest order `DB10233` (`packed`) and breaking `test_flags_and_suggested_replies`.
   - **How we caught & fixed it:** Caught immediately by `pytest` (`AssertionError: assert 'DB10724' == 'DB10233'`), and fixed by sampling synthetic orders only from `customers[3:]` so the 3 starter customer timelines remain deterministic.

3. **Empty retrieval fallback in `brew_buddy.py` could leave the prompt ambiguous on off-topic queries**
   - **What happened:** For out-of-scope questions like `"Who won the IPL?"`, all BM25 scores are `0.0`, yet the initial code concatenated top-3 zero-score entries into `RETRIEVED KNOWLEDGE BASE`, adding ~180 irrelevant tokens and risking confusion.
   - **How we caught & fixed it:** Inspected the diagnostic output of `evaluate.py` across all 15 questions and updated `brew_buddy.py` to filter to `score > 0` entries and explicitly inject `"(No matching knowledge base entries found.)"` when nothing matches.

---

## 1 Decision Made Against the AI's Suggestion (and Why)

- **Chose plain Python stdlib (`http.server` + `sqlite3`) + vanilla HTML/CSS/JS over FastAPI + React/Vite**
  - **Why:** The assignment explicitly values running in under 5 minutes with minimal setup friction and zero build bloat. Using Python's built-in `http.server` + `sqlite3` for Part C and plain HTML/CSS/JS for Part A eliminates `node_modules` / bundler issues while remaining easy to read, test, and extend live in a 60-minute interview round.
