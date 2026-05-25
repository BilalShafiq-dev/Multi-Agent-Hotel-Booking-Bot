"""SQLite data access layer."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from booking_agents.database import get_connection


def _dates_from_stay(check_in: str, check_out: str) -> list[str]:
    start = datetime.strptime(check_in, "%Y-%m-%d")
    end = datetime.strptime(check_out, "%Y-%m-%d")
    nights = (end - start).days
    return [(start + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(nights)]


def list_rooms() -> list[sqlite3.Row]:
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT room_id, type, price FROM rooms ORDER BY room_id"
        ).fetchall()
    finally:
        conn.close()


def get_room(room_id: str) -> sqlite3.Row | None:
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT room_id, type, price FROM rooms WHERE room_id = ?",
            (room_id,),
        ).fetchone()
    finally:
        conn.close()


def get_booked_dates(room_id: str) -> set[str]:
    """All nights blocked for this room (booked_dates + active bookings)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT date FROM booked_dates WHERE room_id = ?",
            (room_id,),
        ).fetchall()
        dates = {r["date"] for r in rows}

        bookings = conn.execute(
            "SELECT check_in, check_out FROM bookings WHERE room_id = ?",
            (room_id,),
        ).fetchall()
        for b in bookings:
            dates.update(_dates_from_stay(b["check_in"], b["check_out"]))
        return dates
    finally:
        conn.close()


def add_booked_dates(room_id: str, dates: list[str], booking_id: str) -> None:
    conn = get_connection()
    try:
        conn.executemany(
            "INSERT INTO booked_dates (room_id, date, booking_id) VALUES (?, ?, ?)",
            [(room_id, d, booking_id) for d in dates],
        )
        conn.commit()
    finally:
        conn.close()


def remove_booked_dates(room_id: str, dates: list[str]) -> None:
    conn = get_connection()
    try:
        conn.executemany(
            "DELETE FROM booked_dates WHERE room_id = ? AND date = ?",
            [(room_id, d) for d in dates],
        )
        conn.commit()
    finally:
        conn.close()


def insert_booking(record: dict) -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO bookings (
                booking_id, room_id, room_type, guest_name,
                check_in, check_out, nights, total_price, booked_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["booking_id"],
                record["room_id"],
                record["room_type"],
                record["guest_name"],
                record["check_in"],
                record["check_out"],
                record["nights"],
                record["total_price"],
                record["booked_at"],
            ),
        )
        conn.commit()
    finally:
        conn.close()


def get_booking(booking_id: str) -> dict | None:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM bookings WHERE booking_id = ?",
            (booking_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_bookings() -> list[dict]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM bookings ORDER BY booked_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def delete_booking(booking_id: str) -> dict | None:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM bookings WHERE booking_id = ?",
            (booking_id,),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "DELETE FROM bookings WHERE booking_id = ?",
            (booking_id,),
        )
        conn.commit()
        return dict(row)
    finally:
        conn.close()
