"""
LangChain + LangGraph integration.

Demo: BookingOrchestrator structured tasks (SQLite).
Chat: create_react_agent + LLM (OpenAI / Groq / Ollama).
"""

from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.prebuilt import create_react_agent

from booking_agents.guest_name import (
    ASK_GUEST_NAME_REPLY,
    audit_agent_messages,
    needs_guest_name_before_agent,
)
from booking_agents.llm_factory import get_llm, provider_label, validate_chat_config
from booking_agents.currency import (
    extract_ai_text,
    normalize_currency_in_text,
    reply_from_tool_messages,
)
from booking_agents.dates import build_date_context_for_user, set_user_date_hints, date_range_from_message
from booking_agents.prompts import CHAT_AGENT_PROMPT
from booking_agents.services import (
    book_room,
    cancel_booking,
    check_availability,
    format_notification,
    validate_guest_name,
)
from booking_agents.tools import ALL_TOOLS


def build_chat_agent(provider: str | None = None):
    """LangChain ReAct agent — saare booking tools ke saath."""
    return create_react_agent(
        get_llm(provider),
        ALL_TOOLS,
        prompt=SystemMessage(content=CHAT_AGENT_PROMPT),
    )


class BookingOrchestrator:
    """
    4-agent flow (structured):
      Orchestrator -> Availability / Booking -> Notifier
    """

    def __init__(self, name: str = "OrchestratorAgent", provider: str | None = None):
        self.name = name
        self.provider = provider
        self._chat_agent = None

    def log(self, msg: str):
        print(f"  [{self.name}] {msg}")

    def run(self, task: dict) -> dict:
        intent = task.get("intent", "").lower()
        self.log(f"Intent received -> '{intent}'")

        if intent == "check_availability":
            return self._check_availability(task)
        if intent == "book_room":
            return self._book_room(task)
        if intent == "cancel_booking":
            return self._cancel_booking(task)
        return {"status": "error", "message": f"Unknown intent: {intent}"}

    def _check_availability(self, task: dict) -> dict:
        self.log("Delegating -> AvailabilityAgent [LangChain tool: check_room_availability]")
        result = check_availability(
            check_in=task["check_in"],
            check_out=task["check_out"],
            room_type=task.get("room_type"),
        )
        self._notify_availability(result)
        return result

    def _book_room(self, task: dict) -> dict:
        self.log("Step 1 -> AvailabilityAgent")
        avail = check_availability(
            check_in=task["check_in"],
            check_out=task["check_out"],
            room_type=task.get("room_type"),
        )

        room_id = task.get("room_id")
        if not room_id:
            if not avail["available_rooms"]:
                print(format_notification("no_availability", {}))
                return {"status": "error", "message": "No rooms available"}
            room_id = avail["available_rooms"][0]["room_id"]
            self.log(f"Auto-selected room: {room_id}")

        guest_name = task.get("guest_name", "")
        name_error = validate_guest_name(guest_name)
        if name_error:
            return {"status": "error", "message": name_error}

        self.log("Step 2 -> BookingAgent [LangChain tool: create_room_booking]")
        result = book_room(
            room_id=room_id,
            check_in=task["check_in"],
            check_out=task["check_out"],
            guest_name=guest_name.strip(),
        )

        if result["status"] == "ok":
            self.log("Step 3 -> NotifierAgent")
            print(format_notification("booking_confirmed", result["booking"]))
        else:
            print(f"\n  Error: {result['message']}")
        return result

    def _cancel_booking(self, task: dict) -> dict:
        self.log("Delegating -> BookingAgent [LangChain tool: cancel_room_booking]")
        result = cancel_booking(booking_id=task.get("booking_id", ""))

        if result["status"] == "ok":
            self.log("NotifierAgent")
            print(format_notification("booking_cancelled", result["cancelled_booking"]))
        else:
            print(f"\n  Error: {result['message']}")
        return result

    def _notify_availability(self, result: dict):
        self.log("NotifierAgent")
        if result["available_rooms"]:
            print(
                format_notification(
                    "available_rooms",
                    {"rooms": result["available_rooms"], "nights": result["nights"]},
                )
            )
        else:
            print(format_notification("no_availability", {}))

    def chat(
        self,
        user_message: str,
        history: list | None = None,
    ) -> tuple[str, list]:
        """Natural language — LangChain ReAct agent. Returns (reply, updated history)."""
        validate_chat_config(self.provider)

        conv_history: list[dict[str, str]] = list(history or [])

        if needs_guest_name_before_agent(user_message, conv_history):
            self.log("Blocked booking — guest name not provided yet")
            reply = ASK_GUEST_NAME_REPLY
            updated = conv_history + [
                {"role": "user", "content": user_message},
                {"role": "assistant", "content": reply},
            ]
            return reply, updated

        date_hints = date_range_from_message(user_message)
        set_user_date_hints(date_hints)

        if self._chat_agent is None:
            self._chat_agent = build_chat_agent(self.provider)

        messages: list = [
            SystemMessage(content=build_date_context_for_user(user_message)),
        ]
        for item in conv_history:
            role = item.get("role", "")
            content = item.get("content", "")
            if not content:
                continue
            if role == "user":
                messages.append(HumanMessage(content=content))
            elif role == "assistant":
                messages.append(AIMessage(content=content))
        messages.append(HumanMessage(content=user_message))

        self.log(f"LangChain ReAct ({provider_label(self.provider)})...")
        try:
            result = self._chat_agent.invoke({"messages": messages})
        finally:
            set_user_date_hints(None)

        audit_history = conv_history + [{"role": "user", "content": user_message}]
        override = audit_agent_messages(result["messages"], audit_history)

        tool_reply = reply_from_tool_messages(result["messages"])
        last = result["messages"][-1]
        fallback = override or (
            extract_ai_text(last) if isinstance(last, AIMessage) else str(last)
        )
        reply = normalize_currency_in_text(tool_reply or fallback)

        updated = conv_history + [
            {"role": "user", "content": user_message},
            {"role": "assistant", "content": reply},
        ]
        return reply, updated
