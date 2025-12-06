import sqlite3
import os


DB_PATH = "database.db"


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY,
            balance REAL DEFAULT 0,
            name TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS keys(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_code TEXT,
            key TEXT,
            sold INTEGER DEFAULT 0
        )
    """)

    conn.commit()
    conn.close()


# ---------- USERS ----------
def get_user(user_id):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("SELECT user_id, balance, name FROM users WHERE user_id = ?", (user_id,))
    row = cur.fetchone()

    if row is None:
        cur.execute(
            "INSERT INTO users (user_id, balance, name) VALUES (?, ?, ?)",
            (user_id, 0, "")
        )
        conn.commit()
        cur.execute("SELECT user_id, balance, name FROM users WHERE user_id = ?", (user_id,))
        row = cur.fetchone()

    conn.close()
    return row


def update_balance(user_id, amount):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

# ---------- GET STOCK ----------
def get_stock(product_code):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute(
        "SELECT COUNT(*) FROM keys WHERE product_code = ? AND sold = 0",
        (product_code,)
    )
    count = cur.fetchone()[0]

    conn.close()
    return count