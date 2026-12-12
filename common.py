"""Shared DB + helpers (SQLite). Embeddings = L2-normalized 512-D ArcFace float32."""
import sqlite3
from datetime import datetime

import numpy as np

DB_FILE = "attendance.db"
LATE_AFTER = "09:15"   # HH:MM; later arrivals are marked Late
EMB_DIM = 512


def connect():
    c = sqlite3.connect(DB_FILE)
    c.execute("PRAGMA foreign_keys=ON")
    c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS faces(
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            enc BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS attendance(
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            date TEXT NOT NULL, time TEXT NOT NULL, status TEXT NOT NULL,
            UNIQUE(user_id, date));
    """)
    return c


def l2(v):
    v = np.asarray(v, dtype=np.float32)
    return v / (np.linalg.norm(v) + 1e-10)


def add_embedding(c, name, emb):
    c.execute("INSERT OR IGNORE INTO users(name) VALUES(?)", (name,))
    uid = c.execute("SELECT id FROM users WHERE name=?", (name,)).fetchone()[0]
    c.execute("INSERT INTO faces(user_id, enc) VALUES(?,?)",
              (uid, l2(emb).astype(np.float32).tobytes()))
    c.commit()


def load_known(c):
    """Returns (names per embedding, matrix N x 512). Skips legacy non-512-D rows."""
    names, vecs = [], []
    for name, blob in c.execute(
            "SELECT u.name, f.enc FROM faces f JOIN users u ON u.id=f.user_id"):
        v = np.frombuffer(blob, dtype=np.float32)
        if v.shape[0] == EMB_DIM:
            names.append(name)
            vecs.append(v)
    return names, (np.stack(vecs) if vecs else np.empty((0, EMB_DIM), np.float32))


def marked_today(c):
    today = datetime.now().strftime("%Y-%m-%d")
    return {r[0] for r in c.execute(
        "SELECT u.name FROM attendance a JOIN users u ON u.id=a.user_id WHERE a.date=?",
        (today,))}


def mark(c, name):
    now = datetime.now()
    status = "Late" if now.strftime("%H:%M") > LATE_AFTER else "Present"
    uid = c.execute("SELECT id FROM users WHERE name=?", (name,)).fetchone()[0]
    cur = c.execute(
        "INSERT OR IGNORE INTO attendance(user_id,date,time,status) VALUES(?,?,?,?)",
        (uid, now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S"), status))
    c.commit()
    if cur.rowcount:
        print(f"[{now:%H:%M:%S}] {name}: {status}")
