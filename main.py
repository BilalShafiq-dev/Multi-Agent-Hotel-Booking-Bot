"""
Multi-Agent Hotel Booking — LangChain project entry point.

Usage:
  python main.py --demo
  python main.py --chat
  python main.py --chat --provider groq
  python main.py --chat --provider ollama
"""

import argparse
import os
import sys

from dotenv import load_dotenv

from booking_agents import BookingOrchestrator
from booking_agents.database import get_db_path, init_db, reset_db
from booking_agents.llm_factory import provider_label, validate_chat_config


def setup_database(reset: bool = False) -> None:
    if reset:
        reset_db()
    else:
        init_db()
    print(f"  Database: {get_db_path()}")


def run_demo(provider: str | None):
    print("\n" + "=" * 55)
    print("   MULTI-AGENT HOTEL BOOKING (LangChain + SQLite)  ")
    print("=" * 55)
    setup_database(reset=True)

    orchestrator = BookingOrchestrator(provider=provider)

    print("\n\nDEMO 1: Availability Check")
    print("-" * 40)
    orchestrator.run(
        {
            "intent": "check_availability",
            "check_in": "2025-12-20",
            "check_out": "2025-12-23",
            "room_type": "Double",
        }
    )

    print("\n\nDEMO 2: Room Book Karein")
    print("-" * 40)
    result = orchestrator.run(
        {
            "intent": "book_room",
            "check_in": "2025-12-20",
            "check_out": "2025-12-23",
            "room_type": "Double",
            "guest_name": "Ali Hassan",
        }
    )

    print("\n\nDEMO 3: Dusri Booking")
    print("-" * 40)
    orchestrator.run(
        {
            "intent": "book_room",
            "check_in": "2025-12-24",
            "check_out": "2025-12-26",
            "room_id": "201",
            "guest_name": "Sara Khan",
        }
    )

    if result.get("status") == "ok":
        booking_id = result["booking"]["booking_id"]
        print(f"\n\nDEMO 4: Booking Cancel ({booking_id})")
        print("-" * 40)
        orchestrator.run(
            {
                "intent": "cancel_booking",
                "booking_id": booking_id,
            }
        )

    print("\n\nDEMO 5: Same Dates pe Dobara Book (Error case)")
    print("-" * 40)
    orchestrator.run(
        {
            "intent": "book_room",
            "check_in": "2025-12-24",
            "check_out": "2025-12-26",
            "room_id": "201",
            "guest_name": "Usman Ahmed",
        }
    )

    print("\n\n" + "=" * 55)
    print("   DEMO COMPLETE")
    print("=" * 55 + "\n")


def run_chat(provider: str | None):
    setup_database(reset=False)
    if provider:
        os.environ["LLM_PROVIDER"] = provider

    validate_chat_config(provider)
    orchestrator = BookingOrchestrator(provider=provider)

    print(f"\nLangChain Chat | {provider_label(provider)}")
    print("(type 'exit' to quit)\n")

    chat_history: list[dict[str, str]] = []
    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit", "q"}:
            print("Bye!")
            break

        try:
            reply, chat_history = orchestrator.chat(
                user_input, history=chat_history or None
            )
            print(f"\nAgent: {reply}\n")
        except Exception as exc:
            print(f"\nError: {exc}\n", file=sys.stderr)


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description="LangChain Multi-Agent Booking")
    parser.add_argument("--demo", action="store_true", help="Structured demo (default)")
    parser.add_argument("--chat", action="store_true", help="Natural language chat")
    parser.add_argument(
        "--provider",
        choices=["openai", "groq", "ollama", "local"],
        help="LLM provider (default: LLM_PROVIDER env ya openai)",
    )
    parser.add_argument(
        "--reset-db",
        action="store_true",
        help="SQLite database reset karein (demo auto-reset karta hai)",
    )
    args = parser.parse_args()

    if args.reset_db and not args.chat:
        setup_database(reset=True)
        print("Database reset complete.")
        return

    provider = args.provider
    if provider == "local":
        provider = "ollama"

    if args.chat:
        run_chat(provider)
    else:
        run_demo(provider)


if __name__ == "__main__":
    main()
