"""
Analytical / reporting queries against the trading database, plus a
before/after look at query plans to demonstrate the impact of indexing.
"""

import sqlite3

conn = sqlite3.connect("trading.db")
conn.row_factory = sqlite3.Row
cur = conn.cursor()

print("=" * 70)
print("1. VWAP (volume-weighted average price) per instrument")
print("   -- aggregation + join")
print("=" * 70)
for row in cur.execute("""
    SELECT i.symbol,
           ROUND(SUM(t.price * t.quantity) * 1.0 / SUM(t.quantity), 2) AS vwap,
           SUM(t.quantity) AS total_volume
    FROM trades t
    JOIN instruments i ON i.instrument_id = t.instrument_id
    GROUP BY i.symbol
"""):
    print(dict(row))

print()
print("=" * 70)
print("2. Running trade volume over time per instrument")
print("   -- window function")
print("=" * 70)
for row in cur.execute("""
    SELECT trade_id, instrument_id, quantity,
           SUM(quantity) OVER (PARTITION BY instrument_id ORDER BY trade_id) AS running_volume
    FROM trades
"""):
    print(dict(row))

print()
print("=" * 70)
print("3. Current open order book depth per instrument/side")
print("   -- filtered aggregation, drives the matching engine's book view")
print("=" * 70)
for row in cur.execute("""
    SELECT instrument_id, side, price, SUM(remaining_qty) AS depth
    FROM orders
    WHERE status IN ('OPEN', 'PARTIAL')
    GROUP BY instrument_id, side, price
    ORDER BY side, price
"""):
    print(dict(row))

print()
print("=" * 70)
print("4. Query plan WITH the composite index (idx_orders_book_lookup)")
print("=" * 70)
plan = cur.execute("""
    EXPLAIN QUERY PLAN
    SELECT * FROM orders
    WHERE instrument_id = 1 AND side = 'SELL' AND status = 'OPEN'
    ORDER BY price ASC, created_at ASC
""").fetchall()
for row in plan:
    print(dict(row))

print()
print("=" * 70)
print("5. Same query plan WITHOUT the index (simulated via NOT INDEXED)")
print("=" * 70)
plan_no_index = cur.execute("""
    EXPLAIN QUERY PLAN
    SELECT * FROM orders NOT INDEXED
    WHERE instrument_id = 1 AND side = 'SELL' AND status = 'OPEN'
    ORDER BY price ASC, created_at ASC
""").fetchall()
for row in plan_no_index:
    print(dict(row))

conn.close()