"""SQLite database — rooms, booked dates, bookings."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "hotel.db"

SEED_ROOMS = [
    ("101", "Single", 3500),
    ("102", "Double", 5500),
    ("201", "Suite", 12000),
    ("202", "Double", 5500),
    ("301", "Single", 3500),
]


def get_db_path() -> Path:
    path = os.getenv("DATABASE_PATH", str(DEFAULT_DB_PATH))
    return Path(path)


def get_connection() -> sqlite3.Connection:
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection | None = None) -> None:
    own_conn = conn is None
    conn = conn or get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS rooms (
                room_id TEXT PRIMARY KEY,
                type TEXT NOT NULL,
                price INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS booked_dates (
                room_id TEXT NOT NULL,
                date TEXT NOT NULL,
                booking_id TEXT,
                PRIMARY KEY (room_id, date),
                FOREIGN KEY (room_id) REFERENCES rooms(room_id)
            );

            CREATE TABLE IF NOT EXISTS bookings (
                booking_id TEXT PRIMARY KEY,
                room_id TEXT NOT NULL,
                room_type TEXT NOT NULL,
                guest_name TEXT NOT NULL,
                check_in TEXT NOT NULL,
                check_out TEXT NOT NULL,
                nights INTEGER NOT NULL,
                total_price INTEGER NOT NULL,
                booked_at TEXT NOT NULL,
                FOREIGN KEY (room_id) REFERENCES rooms(room_id)
            );
            """
        )
        conn.commit()

        count = conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
        if count == 0:
            seed_rooms(conn)

        sync_booked_dates_from_bookings(conn)
    finally:
        if own_conn:
            conn.close()


def sync_booked_dates_from_bookings(conn: sqlite3.Connection) -> None:
    """Keep booked_dates aligned with active bookings (fixes stale search results)."""
    from datetime import datetime, timedelta

    conn.execute(
        """
        DELETE FROM booked_dates
        WHERE booking_id IS NOT NULL
          AND booking_id NOT IN (SELECT booking_id FROM bookings)
        """
    )
    rows = conn.execute(
        "SELECT booking_id, room_id, check_in, check_out FROM bookings"
    ).fetchall()
    for row in rows:
        start = datetime.strptime(row["check_in"], "%Y-%m-%d")
        end = datetime.strptime(row["check_out"], "%Y-%m-%d")
        for i in range((end - start).days):
            night = (start + timedelta(days=i)).strftime("%Y-%m-%d")
            conn.execute(
                """
                INSERT OR IGNORE INTO booked_dates (room_id, date, booking_id)
                VALUES (?, ?, ?)
                """,
                (row["room_id"], night, row["booking_id"]),
            )
    conn.commit()


def seed_rooms(conn: sqlite3.Connection) -> None:
    conn.executemany(
        "INSERT INTO rooms (room_id, type, price) VALUES (?, ?, ?)",
        SEED_ROOMS,
    )
    conn.commit()


def reset_db() -> None:
    """Demo ke liye — saari bookings aur dates clear, rooms re-seed."""
    conn = get_connection()
    try:
        init_db(conn)
        conn.executescript(
            """
            DELETE FROM booked_dates;
            DELETE FROM bookings;
            DELETE FROM rooms;
            """
        )
        seed_rooms(conn)
        conn.commit()
    finally:
        conn.close()
