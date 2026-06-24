"""SQLite storage for aggregated token usage and per-model prices."""

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS usage (
    day TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, model)
);

CREATE TABLE IF NOT EXISTS prices (
    model TEXT PRIMARY KEY,
    input_per_mtok REAL NOT NULL,
    output_per_mtok REAL NOT NULL
);
"""


def connect(path):
    """Open a connection and make sure the schema exists."""
    if path != ":memory:":
        Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def replace_prices(conn, prices):
    """Swap the price table for the given model to rate mapping."""
    rows = [
        (model, float(rates["input_per_mtok"]), float(rates["output_per_mtok"]))
        for model, rates in prices.items()
    ]
    with conn:
        conn.execute("DELETE FROM prices")
        conn.executemany(
            "INSERT INTO prices (model, input_per_mtok, output_per_mtok) VALUES (?, ?, ?)",
            rows,
        )
    return len(rows)


def add_usage(conn, records):
    """Merge usage records into the daily per-model totals."""
    rows = [
        (record["day"], record["model"], int(record["input_tokens"]), int(record["output_tokens"]))
        for record in records
    ]
    with conn:
        conn.executemany(
            """
            INSERT INTO usage (day, model, input_tokens, output_tokens)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (day, model) DO UPDATE SET
                input_tokens = input_tokens + excluded.input_tokens,
                output_tokens = output_tokens + excluded.output_tokens
            """,
            rows,
        )
    return len(rows)


def fetch_usage(conn, since=None):
    """Return usage rows ordered by day, optionally filtered by ISO date."""
    query = "SELECT day, model, input_tokens, output_tokens FROM usage"
    params = ()
    if since:
        query += " WHERE day >= ?"
        params = (since,)
    query += " ORDER BY day, model"
    return [dict(row) for row in conn.execute(query, params)]


def fetch_prices(conn):
    """Return the price table as a nested mapping."""
    return {
        row["model"]: {
            "input_per_mtok": row["input_per_mtok"],
            "output_per_mtok": row["output_per_mtok"],
        }
        for row in conn.execute("SELECT model, input_per_mtok, output_per_mtok FROM prices")
    }
