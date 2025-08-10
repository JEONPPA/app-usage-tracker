from __future__ import annotations
import sqlite3
from pathlib import Path
from typing import List, Tuple
from .utils import get_data_dir, parse_date

def get_db_path() -> Path:
    return get_data_dir() / "usage.db"

def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(get_db_path())
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn

def ensure_db():
    with connect() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS sessions(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            app_name TEXT NOT NULL,
            window_title TEXT,
            start_time TEXT NOT NULL,
            end_time   TEXT,
            duration_seconds REAL
        );
        """)
        conn.commit()

def start_session(app_name: str, window_title: str) -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO sessions(app_name, window_title, start_time) VALUES(?,?,datetime('now','localtime'))",
            (app_name, window_title[:200] if window_title else ""),
        )
        conn.commit()
        return int(cur.lastrowid)

def end_session(session_id: int):
    with connect() as conn:
        conn.execute(
            """UPDATE sessions
               SET end_time = datetime('now','localtime'),
                   duration_seconds = CAST((julianday(datetime('now','localtime')) - julianday(start_time)) * 86400.0 AS REAL)
               WHERE id = ? AND end_time IS NULL""",
            (session_id,),
        )
        conn.commit()

def summarize_range(start_d: str, end_d: str) -> List[Tuple[str, float]]:
    """
    [start_d, end_d] 날짜(YYYY-MM-DD) 범위에서 앱별 합계(초) 반환.
    """
    with connect() as conn:
        cur = conn.execute(
            """SELECT app_name, SUM(duration_seconds) AS total_sec
               FROM sessions
               WHERE date(start_time) BETWEEN ? AND ?
               GROUP BY app_name
               HAVING total_sec IS NOT NULL
               ORDER BY total_sec DESC""",
            (start_d, end_d),
        )
        return [(r[0], r[1] or 0.0) for r in cur.fetchall()]

def summarize_by_date(date_str: str) -> List[Tuple[str, float]]:
    d = parse_date(date_str).strftime("%Y-%m-%d")
    return summarize_range(d, d)
