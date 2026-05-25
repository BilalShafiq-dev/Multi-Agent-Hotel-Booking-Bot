"""Pakistani Rupee (Rs.) formatting for agent replies and tool output."""

from __future__ import annotations

import json
import re

# $ ASCII, fullwidth ＄, and suffix forms like 3500$
_DOLLAR_PREFIX = re.compile(r"[$\uFF04\uFFE5]\s*([\d,]+(?:\.\d+)?)")
_DOLLAR_SUFFIX = re.compile(r"([\d,]+(?:\.\d+)?)\s*[$\uFF04]")
_US_DOLLAR = re.compile(r"\bUS\s*[$\uFF04]\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)
_AMOUNT_USD = re.compile(r"([\d,]+(?:\.\d+)?)\s*(?:USD|dollars?)\b", re.IGNORECASE)
_USD_WORD = re.compile(r"\bUSD\b", re.IGNORECASE)


def format_rs(amount: int | float) -> str:
    n = int(round(amount))
    return f"Rs. {n:,}"


def _amount_repl(match: re.Match[str]) -> str:
    raw = match.group(1).replace(",", "")
    try:
        return format_rs(float(raw))
    except ValueError:
        return match.group(0)


def normalize_currency_in_text(text: str) -> str:
    """Replace $ / USD amounts with Rs. (PKR) in assistant messages."""
    if not text:
        return text or ""
    if not isinstance(text, str):
        text = str(text)

    # US$ before plain $ so "US$500" does not become "USRs. 500"
    for pattern in (_US_DOLLAR, _DOLLAR_PREFIX, _DOLLAR_SUFFIX, _AMOUNT_USD):
        text = pattern.sub(_amount_repl, text)
    text = _USD_WORD.sub("PKR", text)
    return text


def format_availability_chat_reply(data: dict) -> str:
    """Deterministic room list — always Rs., never LLM $ formatting."""
    rooms = data.get("available_rooms") or []
    check_in = data.get("check_in", "")
    check_out = data.get("check_out", "")
    nights = data.get("nights", 1)

    if not rooms:
        return (
            f"No rooms are available for {check_in} to {check_out}. "
            "Try different dates or another room type."
        )

    if nights <= 1:
        when = f"the night of {check_in}"
    else:
        when = f"{check_in} to {check_out} ({nights} nights)"

    lines = [f"Here are the available rooms for {when}:", ""]
    for r in rooms:
        per = r.get("price_per_night_display") or format_rs(r["price_per_night"])
        total = r.get("total_price_display") or format_rs(r["total_price"])
        lines.append(
            f"* Room {r['room_id']}: {r['type']} — {per} per night (total {total})"
        )
    lines.extend(
        [
            "",
            "If you would like to book, please provide the guest's full name for the reservation.",
        ]
    )
    return "\n".join(lines)


def reply_from_tool_messages(agent_messages: list) -> str | None:
    """
    Build a formatted reply from the latest availability tool result
    so prices are always shown in Rs. Only tools from the current turn
    (after the last HumanMessage) are considered.
    """
    from langchain_core.messages import HumanMessage, ToolMessage

    last_human_idx = -1
    for i, msg in enumerate(agent_messages):
        if isinstance(msg, HumanMessage):
            last_human_idx = i

    latest_avail: dict | None = None
    for msg in agent_messages[last_human_idx + 1 :]:
        if not isinstance(msg, ToolMessage):
            continue
        if msg.name in {"create_room_booking", "cancel_room_booking"}:
            return None
        if msg.name == "check_room_availability":
            try:
                latest_avail = json.loads(msg.content)
            except (json.JSONDecodeError, TypeError):
                continue

    if latest_avail and latest_avail.get("status") == "ok":
        return format_availability_chat_reply(latest_avail)
    return None


def extract_ai_text(message) -> str:
    """AIMessage content can be a string or a list of blocks."""
    from langchain_core.messages import AIMessage

    if not isinstance(message, AIMessage):
        return str(message)
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "\n".join(p for p in parts if p)
    return str(content or "")
