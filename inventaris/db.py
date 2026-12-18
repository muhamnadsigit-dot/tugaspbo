"""Koneksi & inisialisasi SQLite. foreign_keys selalu ON; transaksi eksplisit & atomik."""
import sqlite3
from contextlib import contextmanager
from flask import g
from werkzeug.security import generate_password_hash
import config, utils

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  full_name TEXT NOT NULL,
  division TEXT NOT NULL DEFAULT '',
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','user')),
  is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS items(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  condition TEXT NOT NULL DEFAULT 'Baik',
  total_qty INTEGER NOT NULL CHECK(total_qty >= 0),
  available_qty INTEGER NOT NULL CHECK(available_qty >= 0),   -- stok minus mustahil
  damaged_qty INTEGER NOT NULL DEFAULT 0 CHECK(damaged_qty >= 0),
  lost_qty INTEGER NOT NULL DEFAULT 0 CHECK(lost_qty >= 0),
  is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS loan_requests(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ticket_no TEXT NOT NULL UNIQUE,
  user_id INTEGER NOT NULL REFERENCES users(id),
  purpose TEXT NOT NULL,
  division TEXT NOT NULL DEFAULT '',
  pic_name TEXT NOT NULL,
  loan_date TEXT NOT NULL,
  due_date TEXT NOT NULL,
  letter_text TEXT NOT NULL DEFAULT '',
  letter_file TEXT,
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK(status IN ('pending','approved','rejected','cancelled','returned')),
  admin_note TEXT NOT NULL DEFAULT '',
  decided_by INTEGER REFERENCES users(id),
  decided_at TEXT,
  returned_at TEXT,
  created_at TEXT NOT NULL,
  CHECK(due_date >= loan_date));

CREATE TABLE IF NOT EXISTS loan_items(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  loan_id INTEGER NOT NULL REFERENCES loan_requests(id) ON DELETE CASCADE,
  item_id INTEGER NOT NULL REFERENCES items(id),
  qty INTEGER NOT NULL CHECK(qty > 0),
  returned_qty INTEGER NOT NULL DEFAULT 0 CHECK(returned_qty >= 0 AND returned_qty <= qty),
  UNIQUE(loan_id, item_id));

CREATE TABLE IF NOT EXISTS return_logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  loan_id INTEGER NOT NULL REFERENCES loan_requests(id),
  loan_item_id INTEGER NOT NULL REFERENCES loan_items(id),
  item_id INTEGER NOT NULL REFERENCES items(id),
  qty INTEGER NOT NULL CHECK(qty > 0),
  condition TEXT NOT NULL CHECK(condition IN ('baik','rusak_ringan','rusak_berat','hilang')),
  note TEXT NOT NULL DEFAULT '',
  processed_by INTEGER NOT NULL REFERENCES users(id),
  returned_at TEXT NOT NULL);

CREATE INDEX IF NOT EXISTS ix_loans_status ON loan_requests(status, due_date);
CREATE INDEX IF NOT EXISTS ix_loans_user ON loan_requests(user_id);
"""


def connect():
    conn = sqlite3.connect(config.DB_PATH, isolation_level=None, timeout=10)  # autocommit; transaksi manual
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")      # wajib di setiap koneksi
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 8000")
    return conn


def get_db():
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(_=None):
    d = g.pop("db", None)
    if d is not None:
        d.close()


@contextmanager
def transaction(conn):
    """Atomik: COMMIT bila sukses, ROLLBACK bila ada error apa pun."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def init_db():
    config.ensure_dirs()
    conn = connect()
    conn.executescript(SCHEMA)
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        _seed(conn)
    conn.close()


def _seed(conn):
    import barcodes
    t = utils.now_str()
    with transaction(conn):
        for u, n, d, p, r in [("admin", "Administrator", "Sekretariat", "admin123", "admin"),
                              ("user", "Budi Santoso", "Divisi Acara", "user123", "user")]:
            conn.execute("INSERT INTO users(username,full_name,division,password_hash,role,created_at) VALUES(?,?,?,?,?,?)",
                         (u, n, d, generate_password_hash(p), r, t))
        for code, name, cat, qty in [("ITM-0001", "Proyektor Epson", "Elektronik", 2),
                                     ("ITM-0002", "Kabel HDMI 5m", "Elektronik", 5),
                                     ("ITM-0003", "Sound System Portable", "Audio", 1),
                                     ("ITM-0004", "Kursi Lipat", "Perabot", 30),
                                     ("ITM-0005", "Tenda Lipat 3x3", "Perlengkapan", 4)]:
            conn.execute("INSERT INTO items(code,name,category,total_qty,available_qty,created_at) VALUES(?,?,?,?,?,?)",
                         (code, name, cat, qty, qty, t))
    for (code,) in conn.execute("SELECT code FROM items"):
        barcodes.save(code)
