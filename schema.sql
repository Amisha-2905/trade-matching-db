-- ============================================================
-- Trade Matching Engine Database
-- Normalized (3NF) schema for a simplified stock order-matching system
-- ============================================================
PRAGMA foreign_keys = ON;

-- Users who can place orders
CREATE TABLE users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- One cash account per user, holding available balance
CREATE TABLE accounts (
    account_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(user_id),
    balance NUMERIC NOT NULL DEFAULT 0 CHECK (balance >= 0)
);

-- Tradable instruments (stocks)
CREATE TABLE instruments (
    instrument_id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL UNIQUE,
    company_name TEXT NOT NULL
);

-- A user's holdings of a given instrument
CREATE TABLE holdings (
    holding_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(account_id),
    instrument_id INTEGER NOT NULL REFERENCES instruments(instrument_id),
    quantity INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    UNIQUE (account_id, instrument_id)
);

-- Orders placed into the book (BUY or SELL, still-open or filled/cancelled)
CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(account_id),
    instrument_id INTEGER NOT NULL REFERENCES instruments(instrument_id),
    side TEXT NOT NULL CHECK (side IN ('BUY', 'SELL')),
    price NUMERIC NOT NULL CHECK (price > 0),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    remaining_qty INTEGER NOT NULL CHECK (remaining_qty >= 0),
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (
        status IN ('OPEN', 'PARTIAL', 'FILLED', 'CANCELLED')
    ),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Executed trades, each linking exactly one buy order and one sell order
CREATE TABLE trades (
    trade_id INTEGER PRIMARY KEY AUTOINCREMENT,
    buy_order_id INTEGER NOT NULL REFERENCES orders(order_id),
    sell_order_id INTEGER NOT NULL REFERENCES orders(order_id),
    instrument_id INTEGER NOT NULL REFERENCES instruments(instrument_id),
    price NUMERIC NOT NULL CHECK (price > 0),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    executed_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ============================================================
-- Indexing strategy
-- The matching engine's hottest read path is:
--   "find the best-priced OPEN/PARTIAL orders on the opposite side
--    for a given instrument, oldest first (price-time priority)"
-- This composite index lets that lookup use an index range scan
-- instead of a full table scan as the orders table grows.
-- ============================================================
CREATE INDEX idx_orders_book_lookup ON orders (instrument_id, side, status, price, created_at);

-- Speeds up "all trades for an instrument" / trade history queries
CREATE INDEX idx_trades_instrument_time ON trades (instrument_id, executed_at);

-- Speeds up "all orders placed by this account" (portfolio view)
CREATE INDEX idx_orders_account ON orders (account_id);