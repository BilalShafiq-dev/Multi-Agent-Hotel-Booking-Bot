"""LangChain tools used by specialist agents."""

import json

from langchain_core.tools import ToolException, tool

from booking_agents.dates import normalize_tool_dates
from booking_agents.services import (
    book_room,
    cancel_booking,
    check_availability,
    validate_guest_name,
)


@tool
def check_room_availability(
    check_in: str,
    check_out: str,
    room_type: str = "",
) -> str:
    """
    Check hotel room availability.
    check_in/check_out format: YYYY-MM-DD.
    room_type optional: Single, Double, Suite (empty = any type).
    Prices in the JSON are Pakistani Rupees (PKR); use price_*_display fields (Rs.) in replies.
    """
    check_in, check_out, err = normalize_tool_dates(check_in, check_out)
    if err:
        raise ToolException(err)

    result = check_availability(
        check_in=check_in,
        check_out=check_out,
        room_type=room_type or None,
    )
    return json.dumps(result, ensure_ascii=False)


@tool
def create_room_booking(
    check_in: str,
    check_out: str,
    guest_name: str,
    room_id: str = "",
    room_type: str = "",
) -> str:
    """
    Book a hotel room. room_id is optional — if omitted, the first available room is used.
    Dates must be YYYY-MM-DD. guest_name is required — the guest's real full name (never a placeholder).
    Do not call this tool until the user has provided their full name.
    """
    name_error = validate_guest_name(guest_name)
    if name_error:
        raise ToolException(
            f"{name_error} Ask the user for their full name before calling this tool again."
        )

    check_in, check_out, err = normalize_tool_dates(check_in, check_out)
    if err:
        raise ToolException(err)

    avail = check_availability(
        check_in=check_in,
        check_out=check_out,
        room_type=room_type or None,
    )

    chosen_room = room_id.strip()
    if not chosen_room:
        if not avail["available_rooms"]:
            return json.dumps(
                {"status": "error", "message": "No rooms available for these dates"},
                ensure_ascii=False,
            )
        chosen_room = avail["available_rooms"][0]["room_id"]

    result = book_room(
        room_id=chosen_room,
        check_in=check_in,
        check_out=check_out,
        guest_name=guest_name,
    )
    return json.dumps(result, ensure_ascii=False)


@tool
def cancel_room_booking(booking_id: str) -> str:
    """Cancel a booking. booking_id format: BK-XXXXXX."""
    result = cancel_booking(booking_id=booking_id)
    return json.dumps(result, ensure_ascii=False)


AVAILABILITY_TOOLS = [check_room_availability]
BOOKING_TOOLS = [create_room_booking, cancel_room_booking]
ALL_TOOLS = AVAILABILITY_TOOLS + BOOKING_TOOLS
