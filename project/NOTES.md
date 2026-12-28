# Session notes

## Glossary (add new terms each session, in my own words)
- Tool: a normal Python function the LLM can choose to call.
- Ledger: stock and cash are not stored as one number; they are calculated by adding up
  all dated rows in the `transactions` table (stock_orders add, sales subtract).
- "As of" date: only transactions dated on or before that date are counted.
- Seed: a fixed starting number that makes "random" choices the same on every run.
- Docstring: the text in triple quotes under a function; smolagents shows it to the LLM.
- Shortfall: units wanted minus units available; what we must order from the supplier.
- Hold: stock set aside for one quote for 3 days, so it can't be promised to someone else.
- Available stock: stock on the shelf minus stock on active hold.
- NULL: SQL's "unknown / empty" value. `NULL != 'Rejected'` is not true, so such rows are
  dropped by the filter.
- Foreign key: a column that points to a row in another table (e.g. `quotes.hold_id` →
  `holds.hold_id`).
- Allow-list vs block-list: list what you accept (`IN (...)`) rather than what you refuse
  (`!=`); new or empty values stay out by default.
- Transaction: a group of database changes that are saved all together or not at all
  (`with db_engine.begin():`).

---

## Session 2026-12-05
**What we did:**
- Read the starter code (`project_starter.py`), the three CSV files and the README.
- Walked through each helper function and the empty agent/test sections.

**Decisions made and why:**
- **Item not carried → offer a similar in-stock item (option b).** Why: we don't turn the
  customer away and we sell stock we already have.
  - Never substitute silently: the quote must say "we don't carry X, we can offer Y".
  - "Similar" rule: same `category`, close price. If nothing is similar, say honestly we
    don't carry it.
  - The LLM suggests the substitute (judgment); code confirms the stock (exact logic).
- **Who handles substitutes:** Inventory agent *finds* in-stock alternatives (it owns the
  data); Orchestrator *offers* them to the customer (only it talks to the customer); Quote
  agent prices them. Why: each fact has one owner, so agents can't disagree about stock.
- Inventory's step-3 reply per item: `in stock` / `low stock` / `not carried` (with
  alternatives, no hold yet).

**New terms learned:** (also added to the glossary)
- Ledger, "as of" date, seed, docstring.

**I should be able to explain:**
- Stock is calculated from `transactions`, not stored. Example: +400 (Jan 1), −150 (Apr 3),
  −100 (Apr 10) → stock as of Apr 5 = **250**.
- `inventory` table = which items we carry, their price and min stock level (a Jan 1
  snapshot that is never updated). `transactions` / `get_stock_level` = how many we have
  on a date.
- Only ~40% of the catalog is stocked (`generate_sample_inventory`), so a catalog item may
  never have been carried at all. `get_all_inventory` also drops items whose stock is 0.
- Why `get_supplier_delivery_date` and `create_transaction` are plain code: same input
  gives same output, money and stock must be exact, and code can enforce rules (e.g. only
  `sales` / `stock_orders`).

**Starter-code issues found (fix later):**
1. ~~Line 669: `init_database()` is called without `db_engine` → will crash.~~ Fixed:
   now `init_database(db_engine)`.
2. Line 726: `response` is used before it is set → `NameError`.
3. `smolagents` is missing from `requirements.txt`.
4. Units: catalog prices are per sheet, but customers order reams (500 sheets). Some past
   quotes treat a ream as one sheet → treat past quotes as evidence, not truth.

**Open questions / confusions:**
- Why should Inventory *not* hold a substitute item right away? (Hint: step 7, customer
  rejects.)
- Restocking (option c) for items we don't carry: decide later.

**Next step:**
- Build step 2: first plain tool (stock lookup), with a test, run it and look at the output.

---

## Session 2026-12-16
**What we did:**
- Created `test_tools.py` (run with `python test_tools.py` from the `project` folder).
- Built `check_stock(item_name, as_of_date)`: returns status `in_stock` / `out_of_stock` /
  `not_carried`. Test passed all three cases.
- Started `list_carried_items` (my first attempt).

**Decisions made and why:**
- `check_stock` returns a dict, not a sentence: code can branch on `status` later.
- "Not carried" is different from 0: 0 = we sell it but ran out (ask supplier);
  not carried = we never sell it (look for a substitute).
- **Item-name matching is done by the LLM** (Inventory agent), using `list_carried_items`.
  `check_stock` still needs the exact name, so a wrong LLM guess shows up as `not_carried`
  (LLM suggests, code checks).
- Three matching cases:
  1. Clear match ("a4 paper" → `A4 paper`): use it, nothing to mention.
  2. Close match with an unclear detail ("A4 glossy paper" → `Glossy paper`,
     "heavy cardstock" → `Cardstock`): use the closest item and state the assumption in the quote.
  3. No match ("Glitter paper"): offer a substitute and say so, or say we don't carry it.
- The customer's original words travel with the match (`requested`, `matched`, `note`), so
  the Quote agent can mention the assumption.

**I should be able to explain:**
- Why the starter `get_stock_level("Glitter paper")` returns 0 (SUM of no rows is NULL,
  `COALESCE` turns NULL into 0) and how `check_stock` fixes that.
- Required vs. optional function parameters (`seed=137` has a default; `db_engine` doesn't).
- How to read an error: last line first (type and message), traceback above shows where.

**Open questions / confusions:**
- Should `check_stock` also ignore upper/lower case? (Not decided.)

**Next step:**
- Fix and test `list_carried_items`.

---

## Session 2026-12-19
**What we did:**
- Finished `list_carried_items()` (my code): returns name, category, unit_price for all
  18 carried items. No date input, because it doesn't need one.
- Built `get_delivery_date(item_name, request_date, quantity, needed_by)` together.
- Added a `holds` table (created inside `init_database`, so every reset clears it).
- Made `check_stock` hold-aware: returns `stock`, `held` and `available`.
- Built `reserve_stock(items, request_date)` and `release_hold(hold_id)`.
- All tests in `test_tools.py` pass.

**Decisions made and why:**
- **Delivery date uses the shortfall**, not the full quantity:
  `shortfall = max(quantity − available, 0)`. Shortfall 0 → same-day from the shelf;
  otherwise the supplier lead time is counted on the shortfall only.
- **Two dates, two jobs:** `request_date` (day the request was sent) is where counting
  starts; `needed_by` (customer's deadline, pulled from the text by the Orchestrator) is
  what we compare against. `late = delivery_date > needed_by`.
  Example: 500 A4, 272 on shelf, asked Apr 1 → short 228 → 4 days → Apr 5.
  Late if needed by Apr 3, on time if needed by Apr 15.
- **Holds** stop us quoting the same sheets to two customers:
  `available = stock − active holds`.
- If not enough is free, **hold what we have** (e.g. 72 of 200); the supplier covers the rest.
- **One hold ID per quote**, one row per item we could hold (option a). Why: one
  `release_hold(id)` frees everything; matches flow step 3 ("hold ID").
- Holds table columns: `hold_id`, `item_name`, `quantity`, `hold_date`, `hold_until`
  (hold_date + 3 days), `status` (`active` / `released` / `sold`).
- **Release = set status to `released`, don't delete.** Why: deleting lets hold IDs be
  reused (next ID = MAX + 1), so an old quote could release a new customer's hold. Keeping
  rows also keeps history for the report.
- `release_hold` only touches `active` holds, so a `sold` hold can't be undone by mistake.
- A hold stops counting after `hold_until` even if nobody has released it yet (protects us
  if the expiry job runs late).

**New terms learned:** (add to the glossary)
- Shortfall, hold, available stock, list comprehension, `assert`, `UnboundLocalError`,
  `with db_engine.begin()` (opens a connection and saves the change when the block ends).

**I should be able to explain:**
- Why the function needs `needed_by` as an input: a function only knows what is passed
  in or what it can look up, and the deadline is not in the database.
- Why my first version crashed with `UnboundLocalError` (`delivery_date` was used in a
  branch where it was never set) and why moving `late = ...` below the if/else fixed it.
- Why deleting hold rows would cause reused hold IDs.

**Open questions / confusions:**
- Should `check_stock` also ignore upper/lower case? (Still not decided.)
- Numbers in the holds table show as decimals (`1.0`, `200.0`) because the empty table was
  created without column types. Works, but could tidy later.

**Next step:**
- `deduct_stock` (customer accepts: hold → sale) and `restock_if_needed` (never let cash go
  negative).

---

## Session 2026-12-20
**What we did:**
- Compared the `quote_requests` table (what customers asked, free text) with the `quotes`
  table (what we answered: `total_amount`, `quote_explanation`). They are linked by
  `quotes.request_id = quote_requests.id`, which is how `search_quote_history` joins them.
- Discussed how to store new quotes and how `deduct_stock` finds a quote's hold.

**Decisions made and why:**
- **New table `customer_quotes` for live quotes; copy to `quotes` on acceptance.**
  - `customer_quotes` holds every quote our system makes, with `status`
    (`pending` / `accepted` / `rejected` / `expired`) and `hold_id`.
  - `quotes` stays history only: the 100 original rows plus quotes customers accepted.
  - Why: `quotes` needs no `status` column, so no NULL problem, no search filter, and no
    change to the original data. Search stays as it is: "history = quotes that were actually
    accepted".
  - *Replaced an earlier idea from today:* add `status` to `quotes` and filter with an
    allow-list (`historical` / `accepted`). Dropped because it changed the history table and
    needed NULL handling (tested: SQL drops NULL rows from a `status != ...` filter).
- **Only proven quotes are searched.** Why: we search to copy how similar orders were
  treated, so rejected, pending and expired quotes don't count. With the new design this
  happens automatically, because only accepted quotes are copied into `quotes`.
- **On acceptance, copy two things with matching IDs (101, 102, ...):** the customer's
  request text into `quote_requests` and the quote into `quotes`. Why:
  `search_quote_history` joins `quotes` to `quote_requests`, and the join drops a quote that
  has no matching request.
- **Acceptance is one transaction** (one `with db_engine.begin():` block): mark the quote
  `accepted`, do the copies, create the order. Why: either all of it is saved or none of it,
  so history never shows an "accepted" quote that never became a sale.
- The total is stored twice (`customer_quotes` and `quotes`). Acceptable, because an accepted
  quote never changes.
- **`customer_quotes` columns** (each with the part that needs it):
  - `quote_id`: its own ID (101, 102, ...), separate from the historical numbering.
  - `customer_id`: from step 4; an order must belong to someone.
  - `request_text`: copied to `quote_requests` on acceptance so the search join works.
  - `hold_id`: link to the hold, for `deduct_stock` and for release on reject.
  - `delivery_date`: Sales only *reads* the date from the quote (Inventory computes it).
  - `quote_date`, `expiry_date`: the expiry check at step 8.1 and the expiry job.
  - `total_amount`, `quote_explanation`, `job_type`, `order_size`, `event_type`: same as
    `quotes`, so the copy is a straight move.
  - `status`: see below.
- **Status values:** `pending` (sent, waiting for reply) / `accepted` / `rejected` / `expired`.
  Why `pending`: the expiry job looks for *pending* quotes past `expiry_date`; without it,
  waiting quotes can't be told apart from finished ones. All rows are kept for auditing.
- **The Quote agent owns quote status changes** (one function, e.g.
  `update_quote_status(quote_id, status)`). Why: Quote created the row, so it owns it, and
  one function can set every status.
  - `rejected`: Orchestrator asks the Quote agent (step 8.2), then Inventory releases the hold.
  - `expired`: the expiry job (plain code) calls the same function directly; no LLM needed.
  - `accepted`: Sales' create-order tool calls the same plain `update_quote_status`
    function inside its own transaction (option a).
- **Sales does the copy on acceptance** (to `quotes` and `quote_requests`) as part of
  creating the order. Why: it is the final step, when the sale really happens.
- **Acceptance = one transaction inside Sales' create-order tool:** set `accepted`, copy to
  `quotes` and `quote_requests`, create the order. Why: all saved or none saved, so a crash
  can't leave an "accepted" quote with no order.
  - Sales calls a Python *function*, not the Quote *agent*, so agents still never call each
    other.
  - *Rejected option (b):* Orchestrator calls Quote (set `accepted`), then Sales. Two
    separate saves, so a crash in between leaves the tables disagreeing.
- **Each quote in `customer_quotes` stores its `hold_id` as a separate column** (a link),
  instead of making the quote ID equal the hold ID. Why:
  - Hold and quote IDs come from separate counters (holds start at 1, historical quotes use
    1–100), so the numbers would not match.
  - The hold is created (step 3) before the quote (step 5).
  - Some quotes have no hold (`hold_id` is None when nothing is in stock).
  - Each agent keeps its own numbering.

**Starter-code issues found (fix later):**
- `deduct_stock` assumes quote ID = hold ID (`WHERE hold_id = :quote_id`, line 832). With
  quote 101 and hold 1 it finds nothing and silently records no sale. Fix: read `hold_id`
  and `total_amount` from the quote's row in `customer_quotes`, then mark that hold `sold`.

**Open questions / confusions:**
- CLAUDE.md role table: update the Quote row (owns status changes) and the Sales row
  (copies accepted quotes into history)? (Not decided.)

**New terms learned:** (also added to the glossary)
- NULL, foreign key, allow-list vs block-list, transaction.

**I should be able to explain:**
- The difference between `quote_requests` and `quotes`, and how they join.
- Why live quotes live in `customer_quotes` and only accepted ones are copied to `quotes`.
- Why the copy needs a `quote_requests` row too (the join).
- Why acceptance must be one transaction.
- Why `deduct_stock(101)` would silently do nothing today.
- Why storing a link beats matching ID numbers.

**Next step:**
- Create the `customer_quotes` table in `init_database` and test it.

### Later on 2026-12-20
**What we did:**
- Built and tested `restock_if_needed(item_name, date)`.
- Created `customer_quotes` (block 1c) and `quote_items` (block 1d) in `init_database`;
  the setup test checks both exist.

**Decisions made and why:**
- **Restock rule:** if stock < `min_stock_level`, order back up to 2 × min if cash allows,
  else only up to min, else buy nothing (`not_enough_cash`). Cash never goes negative.
  Simplification: the purchase is recorded today, not on the supplier's arrival date.
- **The `inventory` table is never updated.** It is the catalog (names, prices, min levels).
  Stock = sum of `transactions`; available = stock − active holds.
- **Holds don't touch `transactions`.** A hold is a promise; a sale is a real event. Recording
  the sale at reserve time would raise cash for a sale that may never happen.
- **Money travels through the database, not LLM text.** `deduct_stock` takes a quote ID and
  reads prices from the saved quote, instead of an LLM retyping amounts.
- **`quote_items` table** (`quote_id`, `item_name`, `quantity`, `qty_price`): one row per item
  *offered* in a quote. Why not take prices from `holds`: holds only cover what we set aside
  (e.g. 587 of 700), not supplier-covered units, and quotes with no hold would have no items.
  Prices belong to Quote; holds belong to Inventory.
- `qty_price` = **total price for that line after discount** (same meaning as
  `transactions.price`), so `deduct_stock` can copy it straight into a `sales` row.
- **No primary keys** (same as every other table; `to_sql` can't declare them). `save_quote`
  combines repeated items so a quote never lists the same item twice. Future improvement:
  add a composite key `(quote_id, item_name)` so the database enforces it too.

**New terms learned:**
- Primary key, composite key, decorator (`@tool`).

**I should be able to explain:**
- The two-item scenario: what each of `holds`, `customer_quotes` and `quote_items` holds,
  and why the Glossy row says 587 in `holds` but 700 in `quote_items`.
- Why `@tool` isn't on the functions yet (plain functions are tested first; `@tool` is added
  when the agent is wired).

**Known gap (future improvement):**
- Supplier-covered units are only ordered after the sale (via restock), so stock can briefly
  go negative (e.g. Glossy 587 − 700 = −113). Better: order the shortfall when the quote is
  accepted.

**Next step:**
- `calculate_quote`: LLM picks the discount rate, code computes line prices and total, with a
  maximum-discount guardrail.

### Design simplified to fit the rubric (2026-12-20)
**What we did:**
- Built `calculate_quote`: discount capped at 15% (cap, not refuse), and the result says
  `capped: True` so the quote can be honest about it.
- Committed the full design first (commit `3af2dcd`), then removed what the rubric doesn't need.

**Why we simplified:**
- The rubric asks for: an Orchestrator plus Inventory, Quote and Sales agents matching the
  diagram; smolagents tools; and all 7 starter helpers used in at least one tool.
- The test loop sends **one message per customer**, so there is no chance to accept or reject.
  Each request is "quote and sell in one go".

**Removed (kept in git history, listed as future improvements in the report):**
- Tables `holds`, `customer_quotes`, `quote_items`.
- Functions `get_held_quantity`, `reserve_stock`, `release_hold`, `deduct_stock` (my draft).
- `check_stock` no longer returns `held` / `available`; `get_delivery_date` uses `stock`.
- The expiry job, accept/reject, copying accepted quotes to history.

**Tools, and the starter helper each one uses:**
| Agent | Tool | Helper | Status |
|---|---|---|---|
| Inventory | `check_stock` | `get_stock_level` | done |
| Inventory | `get_inventory_snapshot` | `get_all_inventory` | done (2026-12-29) |
| Inventory | `list_carried_items` | — | done |
| Inventory | `get_delivery_date` | `get_supplier_delivery_date` | done |
| Inventory | `restock_if_needed` | `create_transaction`, `get_cash_balance` | done |
| Quote | `search_past_quotes` | `search_quote_history` | to build |
| Quote | `calculate_quote` | — | done |
| Sales | `create_order` | `create_transaction` | to build |
| Sales | `get_financial_summary` | `generate_financial_report` | to build |

**Future improvements (for the report):**
- 3-day stock holds, so two customers can't be quoted the same sheets.
- Accept/reject with quote expiry and an expiry job.
- Separate per-item quote lines (`quote_items`) so the sale uses exactly the quoted prices.
- Record restocks on the supplier's arrival date instead of today.

**Next step:**
- Build the 4 small tools left, then add `@tool` and build the agents.

---

## Session 2026-12-29
**What we did:**
- Fixed and tested `get_inventory_snapshot(as_of_date)`. It returns
  `{"as_of_date": ..., "items": [{"item_name": ..., "stock": <int>}, ...]}` and leaves out
  items with zero stock. VS Code's first draft crashed (`.iterrows()` on a dict) and added
  fields we don't need.
- Added `test_get_inventory_snapshot` to `test_tools.py`; all 7 tests pass. Sample output:
  18 items on Apr 1; after selling all 272 A4 on Apr 2, A4 is gone from the snapshot and
  `check_stock` says `out_of_stock`.

**Decisions made and why:**
- **Snapshot returns only in-stock items.** Why: `check_stock` already tells "out of stock"
  from "not carried", so the snapshot only answers "what can I sell right now?".
- **No prices or stock value in the snapshot.** Why: Inventory doesn't own pricing (Quote
  does), and stock value will come from Sales' `get_financial_summary`
  (`generate_financial_report`). One owner per fact.
- **Return the date with the items (option b).** Why: stock depends on the date, so the LLM
  always knows which day the numbers are for.
- **The system is a hybrid: a workflow at the top, agents inside.**
  - The Orchestrator is plain Python that runs the fixed steps in order (Inventory → Quote →
    Sales → restock → reply). The LLM is used only to read the request (step 1) and write
    the reply (step 9).
  - Inventory, Quote and Sales are smolagents `ToolCallingAgent`s that choose their own tools.
  - Why: the flow is already fixed, guardrails belong in code, and it is predictable and
    testable.
  - Rejected: Orchestrator as an LLM agent with the workers as managed agents (it could skip
    or reorder steps, e.g. sell without checking stock).

**New terms learned:** (add to the glossary)
- Workflow: code decides the order of steps.
- Agent: an LLM decides the next step in a loop (pick a tool, read the result, decide again).
- `ToolCallingAgent`: the smolagents class that runs that loop.
- Managed agents: agents handed to another agent so it can call them like tools.
- Dict comprehension: `{k: v for ... in ...}` builds a dictionary in one line.
- `isinstance(x, int)`: asks "is x a whole number?".
- Autocomplete is fine, but treat its code as someone else's draft: check every line.

**I should be able to explain:**
- Why the snapshot exists: vague requests ("whatever you have"), offering in-stock
  substitutes, and the rubric's use of `get_all_inventory`.
- How it differs from `list_carried_items` (what we *sell*) and `check_stock` (how many of
  *one* item).
- Why the first draft crashed: `get_all_inventory` returns a dict, not a DataFrame.
- Workflow vs agent, with a paper example.

**Open questions / confusions:**
- The starter `Orchestrator(ToolCallingAgent)` skeleton (`project_starter.py:805`) will be
  replaced by plain Python at build step 4. If the rubric strictly requires an orchestrator
  *agent*, revisit.

**Next step:**
- I fix the `get_inventory_snapshot` docstring (it still mentions value), and Claude reviews it.
- Then `search_past_quotes`.