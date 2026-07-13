"""
Builds the database from schema.sql, seeds sample users/instruments,
and runs a handful of orders through the matching engine to show
partial fills, full fills, and resulting trade history.
"""

import sqlite3
import os
from matching_engine import get_conn, place_order, DB_PATH

if os.path.exists(DB_PATH):
    os.remove(DB_PATH)

conn = get_conn()
with open("schema.sql") as f:
    conn.executescript(f.read())

cur = conn.cursor()

# --- Seed users, accounts, instruments ---
users = ["alice", "bob", "carol"]
for u in users:
    cur.execute("INSERT INTO users (username, email) VALUES (?, ?)", (u, f"{u}@example.com"))
    cur.execute("INSERT INTO accounts (user_id, balance) VALUES (last_insert_rowid(), 100000)")

cur.execute("INSERT INTO instruments (symbol, company_name) VALUES ('DESH', 'D. E. Shaw Demo Corp')")
conn.commit()

# Give Bob and Carol starting share holdings so they can actually sell
cur.execute("INSERT INTO holdings (account_id, instrument_id, quantity) VALUES (2, 1, 200)")
cur.execute("INSERT INTO holdings (account_id, instrument_id, quantity) VALUES (3, 1, 200)")
conn.commit()

alice_acc, bob_acc, carol_acc = 1, 2, 3
instrument_id = 1

print("=== Placing orders ===")
# Carol wants to sell 100 shares at 50
o1 = place_order(conn, carol_acc, instrument_id, "SELL", 50, 100)
print(f"Order {o1}: Carol SELL 100 @ 50")

# Bob wants to sell 50 shares at 49 (better price, should fill first)
o2 = place_order(conn, bob_acc, instrument_id, "SELL", 49, 50)
print(f"Order {o2}: Bob SELL 50 @ 49")

# Alice buys 120 at 51 -> should match Bob's 50 @49 first, then Carol's 70 @50
o3 = place_order(conn, alice_acc, instrument_id, "BUY", 51, 120)
print(f"Order {o3}: Alice BUY 120 @ 51 (crosses the book)")

print("\n=== Resulting order book state ===")
for row in cur.execute("SELECT order_id, account_id, side, price, quantity, remaining_qty, status FROM orders"):
    print(dict(row))

print("\n=== Executed trades ===")
for row in cur.execute("SELECT * FROM trades"):
    print(dict(row))

print("\n=== Account balances after settlement ===")
for row in cur.execute("""
    SELECT u.username, a.balance
    FROM accounts a JOIN users u ON u.user_id = a.user_id
"""):
    print(dict(row))

print("\n=== Holdings after settlement ===")
for row in cur.execute("""
    SELECT u.username, i.symbol, h.quantity
    FROM holdings h
    JOIN accounts a ON a.account_id = h.account_id
    JOIN users u ON u.user_id = a.user_id
    JOIN instruments i ON i.instrument_id = h.instrument_id
"""):
    print(dict(row))

conn.close()
print("\nDatabase written to trading.db")