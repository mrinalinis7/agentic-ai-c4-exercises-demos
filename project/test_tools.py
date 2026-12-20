"""Tests for the plain tools. Run from the project folder with:  python test_tools.py"""

import pandas as pd
from project_starter import (
    db_engine,
    init_database,
    get_stock_level,
    create_transaction,
    check_stock,
    list_carried_items,
    get_delivery_date,
    reserve_stock,
    release_hold,
)


def test_database_setup():
    """Build the database once and look at what is inside."""
    print("=== Test: database setup ===")
    init_database(db_engine)

    # 1. Which tables exist?
    tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table'", db_engine)
    print("Tables:", list(tables["name"]))
    assert "holds" in list(tables["name"])
    assert "customer_quotes" in list(tables["name"])
    assert "quote_items" in list(tables["name"])

    # 1b. The new holds table: which columns, and is it empty?
    holds = pd.read_sql("SELECT * FROM holds", db_engine)
    print("Holds columns:", list(holds.columns), "| rows:", len(holds))

    # 2. Which items do we actually carry?
    inventory = pd.read_sql("SELECT * FROM inventory", db_engine)
    print(f"\nItems carried: {len(inventory)}")
    print(inventory.to_string(index=False))

    # 1c. The new customer_quotes table: which columns, and is it empty?
    customer_quotes = pd.read_sql("SELECT * FROM customer_quotes", db_engine)
    print("customer_quotes columns:", list(customer_quotes.columns), "| rows:", len(customer_quotes))

    # 1d. The new quote_items table: which columns, and is it empty?
    quote_items = pd.read_sql("SELECT * FROM quote_items", db_engine)
    print("quote_items columns:", list(quote_items.columns), "| rows:", len(quote_items))


def test_check_stock():
    """Cover the three statuses: in_stock, not_carried, out_of_stock."""
    print("\n=== Test: check_stock ===")
    init_database(db_engine)  # start from a clean database

    # Case 1: an item we carry
    print("A4 paper:", check_stock("A4 paper", "2025-04-01"))

    # Case 2: an item we do not carry, compared with the starter helper
    print("Glitter paper:", check_stock("Glitter paper", "2025-04-01"))
    starter = get_stock_level("Glitter paper", "2025-04-01")
    print("  starter get_stock_level says:", int(starter["current_stock"].iloc[0]))

    # Case 3: sell all A4 paper on Apr 2, then check before and after that date
    create_transaction("A4 paper", "sales", 272, 13.60, "2025-04-02")
    print("A4 paper on Apr 1:", check_stock("A4 paper", "2025-04-01"))
    print("A4 paper on Apr 5:", check_stock("A4 paper", "2025-04-05"))


def test_list_carried_items():
    """The LLM picks item names from this list, so it must be complete and correct."""
    print("\n=== Test: list_carried_items ===")
    init_database(db_engine)

    items = list_carried_items()
    names = [item["item_name"] for item in items]

    print(f"Items returned: {len(items)}")
    print("First item:", items[0])
    print("'A4 paper' in list:", "A4 paper" in names)
    print("'Glitter paper' in list:", "Glitter paper" in names)

    # assert = "this must be true, otherwise stop with an error"
    assert len(items) == 18
    assert "A4 paper" in names
    assert "Glitter paper" not in names
    print("All checks passed.")


def test_get_delivery_date():
    """We have 272 sheets of A4 paper. Request sent Apr 1."""
    print("\n=== Test: get_delivery_date ===")
    init_database(db_engine)

    # Customer A: 100 sheets, needed by Apr 3 -> enough on the shelf, same day
    a = get_delivery_date("A4 paper", "2025-04-01", 100, "2025-04-03")
    print("Customer A:", a)
    assert a["delivery_date"] == "2025-04-01" and a["late"] is False

    # Customer B: 500 sheets, needed by Apr 3 -> short 228, supplier takes 4 days
    b = get_delivery_date("A4 paper", "2025-04-01", 500, "2025-04-03")
    print("Customer B:", b)
    assert b["delivery_date"] == "2025-04-05" and b["late"] is True

    # Same as B, but needed by Apr 15 -> still Apr 5, now on time
    b2 = get_delivery_date("A4 paper", "2025-04-01", 500, "2025-04-15")
    print("Customer B (needed Apr 15):", b2)
    assert b2["late"] is False

    # Not carried -> no date
    g = get_delivery_date("Glitter paper", "2025-04-01", 100, "2025-04-15")
    print("Glitter paper:", g)
    assert g["delivery_date"] is None

    print("All checks passed.")


def test_holds_reduce_availability():
    """Customer X has 200 A4 sheets on hold. Customer Y should only see 72 free."""
    print("\n=== Test: holds reduce availability ===")
    init_database(db_engine)

    # Put a hold in by hand (reserve_stock will do this for us later)
    pd.DataFrame([{
        "hold_id": 1, "item_name": "A4 paper", "quantity": 200,
        "hold_date": "2025-04-01", "hold_until": "2025-04-04", "status": "active",
    }]).to_sql("holds", db_engine, if_exists="append", index=False)

    y = check_stock("A4 paper", "2025-04-01")
    print("Customer Y sees:", y)
    assert y["stock"] == 272 and y["held"] == 200 and y["available"] == 72

    # Customer Y wants 200: short 128 -> supplier, 4 days
    d = get_delivery_date("A4 paper", "2025-04-01", 200, "2025-04-15")
    print("Customer Y delivery:", d)
    assert d["delivery_date"] == "2025-04-05"

    # After the hold ends (Apr 4), all 272 are free again
    later = check_stock("A4 paper", "2025-04-05")
    print("On Apr 5 (hold over):", later)
    assert later["available"] == 272

    print("All checks passed.")


def test_reserve_stock():
    """Customer X holds 200 A4; Customer Y then gets only the 72 left."""
    print("\n=== Test: reserve_stock ===")
    init_database(db_engine)

    # Customer X: 200 A4 paper + 100 Cardstock + 50 Glitter paper (not carried)
    x = reserve_stock([
        {"item_name": "A4 paper", "quantity": 200},
        {"item_name": "Cardstock", "quantity": 100},
        {"item_name": "Glitter paper", "quantity": 50},
    ], "2025-04-01")
    print("Customer X:", x)
    assert x["hold_id"] == 1 and x["hold_until"] == "2025-04-04"

    # Customer Y: 200 A4 paper, but only 72 are free
    y = reserve_stock([{"item_name": "A4 paper", "quantity": 200}], "2025-04-01")
    print("Customer Y:", y)
    assert y["hold_id"] == 2 and y["items"][0]["held"] == 72

    # Customer Z: A4 paper, nothing left to hold
    z = reserve_stock([{"item_name": "A4 paper", "quantity": 10}], "2025-04-01")
    print("Customer Z:", z)
    assert z["hold_id"] is None

    print("\nHolds table now:")
    print(pd.read_sql("SELECT * FROM holds", db_engine).to_string(index=False))
    print("All checks passed.")


def test_release_hold():
    """Customer X rejects: their sheets become free, and hold IDs are never reused."""
    print("\n=== Test: release_hold ===")
    init_database(db_engine)

    reserve_stock([{"item_name": "A4 paper", "quantity": 200},
                   {"item_name": "Cardstock", "quantity": 100}], "2025-04-01")   # hold 1
    reserve_stock([{"item_name": "A4 paper", "quantity": 72}], "2025-04-01")     # hold 2
    print("Before release:", check_stock("A4 paper", "2025-04-01"))

    # Customer X (hold 1) rejects
    r = release_hold(1)
    print("Release hold 1:", r)
    assert r["released_rows"] == 2

    after = check_stock("A4 paper", "2025-04-01")
    print("After release: ", after)
    assert after["held"] == 72 and after["available"] == 200

    # Releasing again does nothing
    again = release_hold(1)
    print("Release hold 1 again:", again)
    assert again["released_rows"] == 0

    # The next hold gets a new ID (3), not a reused one
    new = reserve_stock([{"item_name": "A4 paper", "quantity": 10}], "2025-04-02")
    print("Next hold ID:", new["hold_id"])
    assert new["hold_id"] == 3

    print("\nHolds table now:")
    print(pd.read_sql("SELECT * FROM holds", db_engine).to_string(index=False))
    print("All checks passed.")


def test_restock_if_needed():
    """Restock to 2 x min if cash allows, else to min, else nothing. Cash never negative."""
    print("\n=== Test: restock_if_needed ===")
    from project_starter import restock_if_needed, get_cash_balance

    # Case 1: Cardstock has 595, min 148 -> no restock needed
    init_database(db_engine)
    r = restock_if_needed("Cardstock", "2025-04-02")
    print("Cardstock (595, min 148):", r)
    assert r["action"] == "not_needed"

    # Case 2: sell 200 A4 (272 -> 72, min 135) -> plenty of cash -> back to 2 x 135 = 270
    create_transaction("A4 paper", "sales", 200, 10.00, "2025-04-02")
    r = restock_if_needed("A4 paper", "2025-04-02")
    print("A4 after selling 200, lots of cash:", r)
    assert r["action"] == "restocked" and r["units_ordered"] == 198
    print("  A4 stock now:", check_stock("A4 paper", "2025-04-02")["stock"])

    # Cases 3 and 4: little cash left
    init_database(db_engine)
    create_transaction("A4 paper", "sales", 200, 10.00, "2025-04-02")        # A4: 72 left
    create_transaction("Table covers", "sales", 700, 1050.00, "2025-04-02")  # 36 left, min 77
    cash = get_cash_balance("2025-04-02")
    create_transaction(None, "stock_orders", 0, cash - 5.00, "2025-04-02")   # spend all but $5
    print("Cash left:", round(get_cash_balance("2025-04-02"), 2))

    # Case 3: A4 target costs 198 x 0.05 = $9.90 (too much); minimum 63 x 0.05 = $3.15 (OK)
    r = restock_if_needed("A4 paper", "2025-04-02")
    print("A4 with $5 cash:", r)
    assert r["action"] == "restocked" and r["units_ordered"] == 63

    # Case 4: Table covers minimum = 41 x 1.50 = $61.50, but only $1.85 left
    r = restock_if_needed("Table covers", "2025-04-02")
    print("Table covers with $1.85 cash:", r)
    assert r["action"] == "not_enough_cash"

    final_cash = get_cash_balance("2025-04-02")
    print("Cash at the end:", round(final_cash, 2))
    assert final_cash >= 0
    print("All checks passed.")


def test_calculate_quote():
    """Discount applied by code, capped at 15%, lines add up to the total."""
    print("\n=== Test: calculate_quote ===")
    from project_starter import calculate_quote
    init_database(db_engine)
    items = [{"item_name": "A4 paper", "quantity": 200},
             {"item_name": "Glossy paper", "quantity": 700}]

    # Case 1: 10% -> A4 200 x 0.05 x 0.9 = 9.00, Glossy 700 x 0.20 x 0.9 = 126.00
    q = calculate_quote(items, 0.10)
    print("10%:", q)
    assert q["total"] == 135.00 and q["capped"] is False

    # Case 2: LLM asks for 25% -> capped at 15%
    q = calculate_quote(items, 0.25)
    print("25% asked:", q["discount_applied"], "| capped:", q["capped"], "| total:", q["total"])
    assert q["discount_applied"] == 0.15 and q["capped"] is True and q["total"] == 127.50

    # Case 3: LLM writes 10 instead of 0.10 -> read as 10%
    q = calculate_quote(items, 10)
    print("'10' read as:", q["discount_applied"], "| total:", q["total"])
    assert q["total"] == 135.00

    # Case 4: an item we don't carry is listed, not priced
    q = calculate_quote([{"item_name": "Glitter paper", "quantity": 50}] + items, 0)
    print("With Glitter paper:", q["not_carried"], "| total:", q["total"])
    assert q["not_carried"] == ["Glitter paper"] and q["total"] == 150.00
    print("All checks passed.")


if __name__ == "__main__":
    test_database_setup()
    test_check_stock()
    test_list_carried_items()
    test_get_delivery_date()
    test_holds_reduce_availability()
    test_reserve_stock()
    test_release_hold()
    test_restock_if_needed()
    test_calculate_quote()
