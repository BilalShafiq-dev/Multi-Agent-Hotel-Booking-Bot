"""Backward compatibility — ab data SQLite mein hai."""

from booking_agents.database import get_db_path, init_db, reset_db

__all__ = ["get_db_path", "init_db", "reset_db"]
