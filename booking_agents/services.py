"""Core booking business logic — SQLite repository use karta hai."""

import random
import string
from datetime import datetime, timedelta

from booking_agents import repository as repo
from booking_agents.currency import format_rs

_PLACEHOLDER_GUEST_NAMES = frozenset(
    {
        "guest",
        "user",
        "unknown",
        "n/a",
        "na",
        "tbd",
        "test",
        "me",
        "myself",
        "anonymous",
        "customer",
        "client",
        "name",
        "your name",
        "full name",
    }
)


def validate_guest_name(guest_name: str | None) -> str | None:
    """Return an error message if guest_name is missing or a placeholder; else None."""
    name = (guest_name or "").strip()
    if len(name) < 2:
        return "Guest full name is required (at least 2 characters)."
    if name.lower() in _PLACEHOLDER_GUEST_NAMES:
        return "Please provide the guest's real full name, not a placeholder."
    return None


def date_range(check_in: str, check_out: str) -> list[str]:
    start = datetime.strptime(check_in, "%Y-%m-%d")
    end = datetime.strptime(check_out, "%Y-%m-%d")
    delta = (end - start).days
    return [(start + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(delta)]


def check_availability(check_in: str, check_out: str, room_type: str | None = None) -> dict:
    requested_dates = date_range(check_in, check_out)
    available = []

    for row in repo.list_rooms():
        if room_type and row["type"].lower() != room_type.lower():
            continue
        booked = repo.get_booked_dates(row["room_id"])
        if not any(d in booked for d in requested_dates):
            nights = len(requested_dates)
            per_night = row["price"]
            total = per_night * nights
            available.append(
                {
                    "room_id": row["room_id"],
                    "type": row["type"],
                    "price_per_night": per_night,
                    "total_price": total,
                    "currency": "PKR",
                    "price_per_night_display": format_rs(per_night),
                    "total_price_display": format_rs(total),
                }
            )

    return {
        "status": "ok",
        "available_rooms": available,
        "nights": len(requested_dates),
        "check_in": check_in,
        "check_out": check_out,
    }


def book_room(
    room_id: str,
    check_in: str,
    check_out: str,
    guest_name: str = "",
) -> dict:
    name_error = validate_guest_name(guest_name)
    if name_error:
        return {"status": "error", "message": name_error}

    guest_name = guest_name.strip()
    room = repo.get_room(room_id)
    if not room:
        return {"status": "error", "message": f"Room {room_id} does not exist"}

    dates = date_range(check_in, check_out)
    booked = repo.get_booked_dates(room_id)

    if any(d in booked for d in dates):
        return {"status": "error", "message": f"Room {room_id} is already booked for these dates"}

    booking_id = "BK-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    nights = len(dates)
    total = room["price"] * nights
    booked_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    record = {
        "booking_id": booking_id,
        "room_id": room_id,
        "room_type": room["type"],
        "guest_name": guest_name,
        "check_in": check_in,
        "check_out": check_out,
        "nights": nights,
        "total_price": total,
        "booked_at": booked_at,
    }

    from booking_agents.database import get_connection

    conn = get_connection()
    try:
        conn.execute("BEGIN")
        for d in dates:
            conn.execute(
                "INSERT INTO booked_dates (room_id, date, booking_id) VALUES (?, ?, ?)",
                (room_id, d, booking_id),
            )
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
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return {"status": "ok", "booking": record}


def cancel_booking(booking_id: str) -> dict:
    if not booking_id:
        return {"status": "error", "message": f"Booking ID '{booking_id}' not found"}

    b = repo.delete_booking(booking_id)
    if not b:
        return {"status": "error", "message": f"Booking ID '{booking_id}' not found"}

    dates = date_range(b["check_in"], b["check_out"])
    repo.remove_booked_dates(b["room_id"], dates)

    return {"status": "ok", "cancelled_booking": b}


def format_notification(event: str, payload: dict) -> str:
    if event == "booking_confirmed":
        b = payload
        return (
            f"\n{'=' * 55}\n"
            f"  BOOKING CONFIRMED\n"
            f"{'=' * 55}\n"
            f"  Booking ID  : {b['booking_id']}\n"
            f"  Guest       : {b['guest_name']}\n"
            f"  Room        : {b['room_id']} ({b['room_type']})\n"
            f"  Check-in    : {b['check_in']}\n"
            f"  Check-out   : {b['check_out']}\n"
            f"  Nights      : {b['nights']}\n"
            f"  Total Price : Rs. {b['total_price']:,}\n"
            f"  Booked At   : {b['booked_at']}\n"
            f"{'=' * 55}"
        )

    if event == "booking_cancelled":
        b = payload
        return (
            f"\n{'=' * 55}\n"
            f"  BOOKING CANCELLED\n"
            f"{'=' * 55}\n"
            f"  Booking ID  : {b['booking_id']}\n"
            f"  Guest       : {b['guest_name']}\n"
            f"  Room        : {b['room_id']} ({b['room_type']})\n"
            f"  Dates       : {b['check_in']} -> {b['check_out']}\n"
            f"{'=' * 55}"
        )

    if event == "no_availability":
        return (
            f"\n{'=' * 55}\n"
            f"  KOI ROOM AVAILABLE NAHI\n"
            f"{'=' * 55}\n"
            f"  In dates pe koi room nahi mila.\n"
            f"  Dates ya room type change karke dobara try karein.\n"
            f"{'=' * 55}"
        )

    if event == "available_rooms":
        rooms = payload.get("rooms", [])
        nights = payload.get("nights", 1)
        lines = [
            f"\n{'=' * 55}",
            f"  AVAILABLE ROOMS ({len(rooms)} mile)",
            f"{'=' * 55}",
        ]
        for r in rooms:
            lines.append(
                f"  Room {r['room_id']} | {r['type']:<8} | "
                f"Rs.{r['price_per_night']:,}/night | "
                f"Total: Rs.{r['total_price']:,} ({nights} nights)"
            )
        lines.append("=" * 55)
        return "\n".join(lines)

    return f"[Notifier] Unknown event: {event}"
