# Trade Matching Engine Database

A small SQLite-backed order-matching database that demonstrates schema design, ACID transactions, and query optimization for a simplified stock exchange.

## Schema (3NF)

`users` → `accounts` → `orders` → `trades`, plus `instruments` and `holdings`. Foreign keys and CHECK constraints enforce referential and domain integrity (e.g. `balance >= 0`, `quantity > 0`).

See [`schema.sql`](schema.sql) for full DDL.

## Matching engine

[`matching_engine.py`](matching_engine.py) implements price-time-priority matching: a new order is matched against the best-priced, oldest resting orders on the opposite side. Each `place_order()` call — inserting the order, generating trades, and updating balances/holdings — runs inside a **single transaction**, so a failure mid-match rolls back cleanly instead of leaving the book or account balances inconsistent.

Run the demo:
```
python3 seed_and_demo.py
```

## Indexing & query optimization

`orders` carries a composite index `(instrument_id, side, status, price, created_at)` matching the matching engine's hottest read path: "best-priced open orders on the opposite side for this instrument, oldest first."

[`analytical_queries.py`](analytical_queries.py) includes a VWAP report, a running-volume window function, an order-book depth query, and an `EXPLAIN QUERY PLAN` comparison showing the index turning a full table scan + temp B-tree sort into a direct index search:

```
WITH index:    SEARCH orders USING INDEX idx_orders_book_lookup (instrument_id=? AND side=? AND status=?)
WITHOUT index: SCAN orders
               USE TEMP B-TREE FOR ORDER BY
```

Run it:
```
python3 analytical_queries.py
```

## Why this design

- **Transactions** guarantee that partial fills, balance updates, and holdings updates are atomic — no order can be "half matched."
- **Composite indexing** is chosen to match the actual query pattern the application issues, not indexed blindly on every column.
- **Normalization to 3NF** avoids duplicating price/quantity data across tables while keeping joins shallow for the hot read path.