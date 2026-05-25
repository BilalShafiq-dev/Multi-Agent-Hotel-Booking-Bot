# Multi-Agent Hotel Booking (LangChain + LangGraph)

**Grand Azure Hotel** — a 4-agent hotel booking system with **SQLite persistence**, **LangChain tools**, **LangGraph ReAct chat**, and **Groq** LLM. Includes a **FastAPI** REST backend and a **single-page web UI**.

## LLM (Groq)

Chat mode (`--chat`, web **AI Assistant**, `POST /api/chat`) uses **Groq** — configured from `.env` via the factory in `booking_agents/llm_factory.py`.

| Setting | Value |
|---------|--------|
| **Provider** | `groq` |
| **Model** | `llama-3.3-70b-versatile` |
| **LangChain** | `ChatGroq` |

The structured demo (`python main.py`) and REST search/book **do not use the LLM**.

## Overview

| Mode | How it works | Groq required? |
|------|----------------|----------------|
| **Structured demo** (`python main.py`) | `BookingOrchestrator` routes intents to availability → booking → notifier | No |
| **CLI chat** (`python main.py --chat`) | LangGraph `create_react_agent` + 3 LangChain tools | Yes |
| **Web UI** (`python run_web.py`) | REST for search/book/list; chat via `/api/chat` | Chat tab only |

### 4-agent flow (structured)

```
User / API intent
       │
       ▼
┌──────────────────┐
│  Orchestrator    │  routes by intent: check_availability | book_room | cancel_booking
└────────┬─────────┘
         │
    ┌────┴────┐
    ▼         ▼
┌─────────┐ ┌─────────┐
│Availability│ │ Booking │  LangChain @tool → services → SQLite
│  Agent   │ │  Agent  │
└────┬────┘ └────┬────┘
     │           │
     └─────┬─────┘
           ▼
    ┌─────────────┐
    │  Notifier   │  formatted console / API responses
    └─────────────┘
```

### Chat mode (natural language)

LangGraph **ReAct agent** (`create_react_agent`) with the same three tools:

- `check_room_availability`
- `create_room_booking`
- `cancel_room_booking`

Replies are **English only** (see `booking_agents/prompts.py`).

## Features

- **SQLite** — rooms, per-night blocks, and bookings persist in `data/hotel.db`
- **5 seeded rooms** — Single, Double, Suite (PKR pricing)
- **LangChain tools** — shared between orchestrator, ReAct agent, and REST layer
- **Groq** — `llama-3.3-70b-versatile` via free-tier API key
- **Web frontend** — Search & Book, My Bookings, AI Assistant
- **FastAPI** — JSON REST + static frontend on port `8000`

## Requirements

- Python 3.10+
- See `requirements.txt`: LangChain, LangGraph, langchain-groq, FastAPI, Uvicorn, python-dotenv
- Groq API key (for chat / AI Assistant)

## Setup

```bash
pip install -r requirements.txt
copy .env.example .env
```

Set your `GROQ_API_KEY` in `.env`.

### Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_PROVIDER` | `groq` | Groq only in this project |
| `GROQ_API_KEY` | — | Required for chat |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Groq model name |
| `DATABASE_PATH` | `data/hotel.db` | SQLite file path |

### `.env` example

```
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_your-key-here
GROQ_MODEL=llama-3.3-70b-versatile
```

Free key: https://console.groq.com/keys

## Web frontend

```bash
python run_web.py
```

Browser: **http://127.0.0.1:8000** (Uvicorn with hot reload)

| Tab | Function |
|-----|----------|
| **Search & Book** | Check availability, pick a room, confirm guest name |
| **My Bookings** | List all reservations, cancel with confirmation modal |
| **AI Assistant** | Natural-language chat (Groq) |

The Groq model label in the header comes from `GET /api/health`.

## REST API

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/health` | Server status, DB path, Groq model label |
| `GET` | `/api/rooms` | All rooms + booked-date counts |
| `GET` | `/api/bookings` | All bookings (newest first) |
| `POST` | `/api/availability` | Body: `check_in`, `check_out`, optional `room_type` |
| `POST` | `/api/book` | Body: dates, `guest_name`, optional `room_id` / `room_type` |
| `DELETE` | `/api/bookings/{booking_id}` | Cancel booking |
| `POST` | `/api/chat` | Body: `message` (Groq) |

Date format: **`YYYY-MM-DD`**. `check_out` must be after `check_in`.

Interactive docs: **http://127.0.0.1:8000/docs**

## CLI

```bash
# Structured demo — SQLite reset + 5 scenarios (no API key)
python main.py
python main.py --demo

# Natural-language chat (Groq)
python main.py --chat

# Reset database only
python main.py --reset-db

# Legacy entry (runs demo, no argparse)
python multi_agent_booking.py
```

### Demo scenarios

1. Availability check (Double, 20–23 Dec 2025)
2. Book room for Ali Hassan
3. Second booking (room 201)
4. Cancel first booking
5. Re-book same dates on 201 (conflict / error case)

## Project structure

```
multi agent/
├── main.py                 # CLI: --demo, --chat, --reset-db
├── multi_agent_booking.py  # Legacy shim → main.run_demo()
├── run_web.py              # Uvicorn → api.server:app
├── requirements.txt
├── .env.example
│
├── api/
│   └── server.py           # FastAPI REST + static frontend
│
├── frontend/
│   ├── index.html          # Grand Azure Hotel UI
│   ├── css/style.css
│   └── js/app.js           # API client
│
├── booking_agents/
│   ├── __init__.py         # exports BookingOrchestrator
│   ├── graph.py            # Orchestrator + LangGraph ReAct agent
│   ├── tools.py            # LangChain @tool definitions
│   ├── services.py         # Business logic (availability, book, cancel)
│   ├── repository.py       # SQLite queries
│   ├── database.py         # Schema, seed, reset
│   ├── llm_factory.py      # Groq ChatGroq factory
│   ├── prompts.py          # Agent system prompts
│   └── store.py            # Backward-compat re-exports (database helpers)
│
└── data/
    └── hotel.db            # Auto-created on first run
```

## Database

### Tables

| Table | Purpose |
|-------|---------|
| `rooms` | `room_id`, `type`, `price` (PKR per night) |
| `booked_dates` | One row per blocked night per room |
| `bookings` | Confirmed reservations (`BK-XXXXXX` IDs) |

### Seed inventory

| Room | Type | Price/night |
|------|------|-------------|
| 101 | Single | Rs. 3,500 |
| 102 | Double | Rs. 5,500 |
| 201 | Suite | Rs. 12,000 |
| 202 | Double | Rs. 5,500 |
| 301 | Single | Rs. 3,500 |

`python main.py --demo` calls `reset_db()` — clears bookings and re-seeds rooms.

## Chat examples (English)

```
Check availability for a Double room from 2025-12-20 to 2025-12-23
Book a Double room for Ali Hassan, check-in 2025-12-20, check-out 2025-12-23
Cancel booking BK-A1B2C3
What rooms are free next weekend?
```

The system can understand Roman Urdu in demo/CLI context as well, but the **web chat agent replies in English only**.

## Tech stack

- **LangChain + langchain-groq** — tools, `ChatGroq`
- **LangGraph** — `create_react_agent` for conversational booking
- **FastAPI + Uvicorn** — HTTP API and static files
- **SQLite** — embedded persistence

## Troubleshooting

| Issue | Fix |
|-------|-----|
| Groq `401` / invalid key | New key at console.groq.com → update `.env` → restart `run_web.py` |
| No rooms available | Dates overlap existing booking; try `--reset-db` or demo reset |
| Chat works in CLI but not web | Restart server after `.env` changes |

---

*Grand Azure Hotel · LangChain · LangGraph · Groq · SQLite*
