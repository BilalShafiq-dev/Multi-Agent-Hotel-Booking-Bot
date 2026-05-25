"""REST API + static frontend for multi-agent hotel booking."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from booking_agents import BookingOrchestrator
from booking_agents.database import get_db_path, init_db
from booking_agents.llm_factory import get_provider, provider_label, validate_chat_config
from booking_agents import repository as repo
from booking_agents.currency import normalize_currency_in_text
from booking_agents.services import book_room, cancel_booking, check_availability

load_dotenv()

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

_orchestrators: dict[str, BookingOrchestrator] = {}


@asynccontextmanager
async def lifespan(application: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Multi-Agent Hotel Booking",
    description="LangChain 4-agent booking system with SQLite",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_orchestrator(provider: str | None = None) -> BookingOrchestrator:
    p = (provider or get_provider()).lower()
    if p == "local":
        p = "ollama"
    if p not in _orchestrators:
        _orchestrators[p] = BookingOrchestrator(provider=p)
    return _orchestrators[p]


# ── Request models ─────────────────────────────────────────


class AvailabilityRequest(BaseModel):
    check_in: str = Field(..., examples=["2025-12-20"])
    check_out: str = Field(..., examples=["2025-12-23"])
    room_type: str | None = None


class BookRequest(BaseModel):
    check_in: str
    check_out: str
    guest_name: str
    room_id: str | None = None
    room_type: str | None = None


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str
    provider: str | None = None
    history: list[ChatMessage] | None = None


# ── API routes ─────────────────────────────────────────────


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "database": str(get_db_path()),
        "llm_provider": provider_label(),
    }


@app.get("/api/rooms")
def list_rooms():
    rooms = []
    for row in repo.list_rooms():
        rooms.append(
            {
                "room_id": row["room_id"],
                "type": row["type"],
                "price": row["price"],
                "booked_dates_count": len(repo.get_booked_dates(row["room_id"])),
            }
        )
    return {"rooms": rooms}


@app.get("/api/bookings")
def list_bookings():
    return {"bookings": repo.list_bookings()}


@app.post("/api/availability")
def availability(body: AvailabilityRequest):
    if body.check_out <= body.check_in:
        raise HTTPException(400, "check_out must be after check_in")
    result = check_availability(
        check_in=body.check_in,
        check_out=body.check_out,
        room_type=body.room_type or None,
    )
    return result


@app.post("/api/book")
def create_booking(body: BookRequest):
    if body.check_out <= body.check_in:
        raise HTTPException(400, "Invalid dates")

    avail = check_availability(
        check_in=body.check_in,
        check_out=body.check_out,
        room_type=body.room_type or None,
    )

    room_id = body.room_id
    if not room_id:
        if not avail["available_rooms"]:
            raise HTTPException(409, "No rooms available")
        room_id = avail["available_rooms"][0]["room_id"]

    result = book_room(
        room_id=room_id,
        check_in=body.check_in,
        check_out=body.check_out,
        guest_name=body.guest_name,
    )
    if result["status"] != "ok":
        raise HTTPException(409, result.get("message", "Booking failed"))
    return result


@app.delete("/api/bookings/{booking_id}")
def remove_booking(booking_id: str):
    result = cancel_booking(booking_id)
    if result["status"] != "ok":
        raise HTTPException(404, result.get("message", "Not found"))
    return result


@app.post("/api/chat")
def chat(body: ChatRequest):
    provider = body.provider
    if provider == "local":
        provider = "ollama"
    if provider:
        os.environ["LLM_PROVIDER"] = provider

    try:
        validate_chat_config(provider)
    except RuntimeError as exc:
        raise HTTPException(400, str(exc)) from exc

    try:
        history = (
            [{"role": m.role, "content": m.content} for m in body.history]
            if body.history
            else None
        )
        reply, updated_history = get_orchestrator(provider).chat(
            body.message, history=history
        )
    except Exception as exc:
        msg = str(exc)
        if "invalid_api_key" in msg.lower() or "401" in msg:
            raise HTTPException(
                401,
                "Invalid Groq API key. Create a new key at console.groq.com, "
                "update .env, then restart the server (Ctrl+C → python run_web.py).",
            ) from exc
        raise HTTPException(500, msg) from exc

    return {
        "reply": normalize_currency_in_text(reply),
        "provider": provider_label(provider),
        "history": updated_history,
    }


# ── Frontend static files ──────────────────────────────────


@app.get("/")
def serve_index():
    return FileResponse(FRONTEND_DIR / "index.html")


app.mount("/css", StaticFiles(directory=FRONTEND_DIR / "css"), name="css")
app.mount("/js", StaticFiles(directory=FRONTEND_DIR / "js"), name="js")
