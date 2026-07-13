"""
Trade Matching Engine
----------------------
A minimal price-time-priority order matching engine on top of SQLite.

Core DBMS concept demonstrated: every match (order insert + fills + balance/
holding updates) runs inside a single ACID transaction, so a crash mid-match
can never leave the book, balances, or holdings inconsistent.
"""

import sqlite3
from contextlib import contextmanager

DB_PATH = "trading.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def transaction(conn):
    """Explicit transaction boundary: commit on success, rollback on any error."""
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def place_order(conn, account_id, instrument_id, side, price, quantity):
    """
    Inserts a new order, then attempts to match it immediately against
    resting orders on the opposite side (price-time priority).
    Entire operation is one transaction.
    """
    with transaction(conn):
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO orders (account_id, instrument_id, side, price, quantity, remaining_qty)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (account_id, instrument_id, side, price, quantity, quantity),
        )
        new_order_id = cur.lastrowid
        _match(conn, new_order_id)
        return new_order_id


def _match(conn, order_id):
    cur = conn.cursor()
    order = cur.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    opposite_side = "SELL" if order["side"] == "BUY" else "BUY"

    # Price-time priority: best price first, then oldest first.
    # Uses idx_orders_book_lookup for this range scan.
    price_cmp = "<=" if order["side"] == "BUY" else ">="
    order_by = "price ASC" if order["side"] == "BUY" else "price DESC"

    resting_orders = cur.execute(
        f"""SELECT * FROM orders
            WHERE instrument_id = ? AND side = ? AND status IN ('OPEN','PARTIAL')
              AND price {price_cmp} ?
            ORDER BY {order_by}, created_at ASC""",
        (order["instrument_id"], opposite_side, order["price"]),
    ).fetchall()

    remaining = order["remaining_qty"]

    for resting in resting_orders:
        if remaining <= 0:
            break

        fill_qty = min(remaining, resting["remaining_qty"])
        fill_price = resting["price"]  # resting order sets the execution price

        buy_id = order_id if order["side"] == "BUY" else resting["order_id"]
        sell_id = resting["order_id"] if order["side"] == "BUY" else order_id

        cur.execute(
            """INSERT INTO trades (buy_order_id, sell_order_id, instrument_id, price, quantity)
               VALUES (?, ?, ?, ?, ?)""",
            (buy_id, sell_id, order["instrument_id"], fill_price, fill_qty),
        )

        _settle(cur, order["instrument_id"], buy_id, sell_id, fill_price, fill_qty)

        new_resting_remaining = resting["remaining_qty"] - fill_qty
        _update_order_status(cur, resting["order_id"], new_resting_remaining)

        remaining -= fill_qty

    _update_order_status(cur, order_id, remaining)


def _settle(cur, instrument_id, buy_order_id, sell_order_id, price, qty):
    """Moves cash and holdings between the two parties for a fill."""
    total = price * qty

    buyer_account = cur.execute(
        "SELECT account_id FROM orders WHERE order_id = ?", (buy_order_id,)
    ).fetchone()["account_id"]
    seller_account = cur.execute(
        "SELECT account_id FROM orders WHERE order_id = ?", (sell_order_id,)
    ).fetchone()["account_id"]

    cur.execute("UPDATE accounts SET balance = balance - ? WHERE account_id = ?", (total, buyer_account))
    cur.execute("UPDATE accounts SET balance = balance + ? WHERE account_id = ?", (total, seller_account))

    cur.execute(
        """INSERT INTO holdings (account_id, instrument_id, quantity)
           VALUES (?, ?, ?)
           ON CONFLICT(account_id, instrument_id) DO UPDATE SET quantity = quantity + excluded.quantity""",
        (buyer_account, instrument_id, qty),
    )
    cur.execute(
        "UPDATE holdings SET quantity = quantity - ? WHERE account_id = ? AND instrument_id = ?",
        (qty, seller_account, instrument_id),
    )


def _update_order_status(cur, order_id, remaining_qty):
    status = "FILLED" if remaining_qty == 0 else "PARTIAL"
    original_qty = cur.execute("SELECT quantity FROM orders WHERE order_id = ?", (order_id,)).fetchone()["quantity"]
    if remaining_qty == original_qty:
        status = "OPEN"
    cur.execute(
        "UPDATE orders SET remaining_qty = ?, status = ? WHERE order_id = ?",
        (remaining_qty, status, order_id),
    )