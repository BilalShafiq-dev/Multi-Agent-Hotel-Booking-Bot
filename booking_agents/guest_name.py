"""Detect booking intent and guest names from chat — enforced before/after the LLM."""

from __future__ import annotations

import json
import re

from booking_agents.services import validate_guest_name

ASK_GUEST_NAME_REPLY = (
    "Before I can complete your reservation, I need the guest's full name "
    "as it should appear on the booking (for example: Ali Hassan).\n\n"
    "Please reply with your full name."
)

BOOKING_INTENT_RE = re.compile(
    r"\b(book|reserve|reservation|booking)\b",
    re.IGNORECASE,
)
CONFIRM_BOOKING_RE = re.compile(
    r"\b(yes|confirm|proceed|go ahead|book it|please book)\b",
    re.IGNORECASE,
)
NAME_PATTERNS = [
    re.compile(
        r"(?:my name is|i am|i'm|im|name is|guest name is|for)\s+"
        r"([A-Za-z][A-Za-z\s'.-]{1,50})",
        re.IGNORECASE,
    ),
    re.compile(r"^([A-Z][a-z]+(?:\s+[A-Z][a-z'.-]+)+)$"),
    re.compile(r"^([A-Z][a-z]{2,30})$"),
]


def _clean_name(candidate: str) -> str | None:
    name = candidate.strip().strip(".,!?")
    if validate_guest_name(name):
        return None
    return name


def extract_names_from_text(text: str) -> list[str]:
    found: list[str] = []
    for pattern in NAME_PATTERNS:
        for match in pattern.finditer(text):
            name = _clean_name(match.group(1))
            if name and name not in found:
                found.append(name)

    stripped = text.strip()
    if stripped and not BOOKING_INTENT_RE.search(stripped) and len(stripped.split()) <= 4:
        name = _clean_name(stripped)
        if name and name not in found:
            found.append(name)
    return found


def conversation_has_guest_name(history: list[dict]) -> bool:
    for item in history:
        if item.get("role") != "user":
            continue
        if extract_names_from_text(item.get("content", "")):
            return True
    return False


def guest_name_approved_for_conversation(history: list[dict], guest_name: str) -> bool:
    target = guest_name.strip().lower()
    for item in history:
        if item.get("role") != "user":
            continue
        content = item.get("content", "")
        if target in content.lower():
            return True
        for name in extract_names_from_text(content):
            if name.lower() == target:
                return True
    return False


def user_requests_booking(text: str) -> bool:
    return bool(BOOKING_INTENT_RE.search(text))


def user_advances_booking(text: str, history: list[dict]) -> bool:
    if user_requests_booking(text):
        return True
    if not CONFIRM_BOOKING_RE.search(text):
        return False
    for item in history:
        if item.get("role") != "user":
            continue
        if user_requests_booking(item.get("content", "")):
            return True
    return False


def needs_guest_name_before_agent(user_message: str, history: list[dict] | None) -> bool:
    """True when the user is trying to book but has not supplied a valid name yet."""
    full = list(history or [])
    full.append({"role": "user", "content": user_message})
    if conversation_has_guest_name(full):
        return False
    return user_advances_booking(user_message, history or [])


def audit_agent_messages(
    agent_messages: list,
    conversation_history: list[dict],
) -> str | None:
    """
    Cancel bookings made without a user-provided name, or when the model
    claims success without a real tool booking. Returns a replacement reply.
    """
    from langchain_core.messages import AIMessage, ToolMessage

    from booking_agents.services import cancel_booking

    had_booking_tool = False
    for msg in agent_messages:
        if not isinstance(msg, ToolMessage) or msg.name != "create_room_booking":
            continue
        had_booking_tool = True
        try:
            data = json.loads(msg.content)
        except (json.JSONDecodeError, TypeError):
            continue

        if data.get("status") != "ok":
            continue

        booking = data.get("booking") or {}
        guest = booking.get("guest_name", "")
        booking_id = booking.get("booking_id", "")
        if validate_guest_name(guest) or not guest_name_approved_for_conversation(
            conversation_history, guest
        ):
            if booking_id:
                cancel_booking(booking_id)
            return ASK_GUEST_NAME_REPLY

    last = agent_messages[-1] if agent_messages else None
    if isinstance(last, AIMessage):
        text = (last.content or "").lower()
        claims_booking = "bk-" in text or (
            "booking" in text
            and any(w in text for w in ("confirmed", "created", "success", "completed"))
        )
        if claims_booking and not had_booking_tool:
            return ASK_GUEST_NAME_REPLY

    return None
