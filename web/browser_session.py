"""Resume a signed-in tab after Streamlit reconnects."""

import hashlib
import os
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

import streamlit as st
from cryptography.fernet import Fernet, InvalidToken

_TTL = 86400


@contextmanager
def _sessions():
    path = os.getenv("TWIGGY_SESSION_DB") or Path(__file__).resolve().parents[1] / "web_sessions.db"
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS sessions "
            "(id BLOB PRIMARY KEY, ciphertext BLOB NOT NULL, expires INTEGER NOT NULL)"
        )
        yield db


def _key(handle: str) -> bytes:
    return hashlib.sha256(handle.encode()).digest()


def _save(token: str) -> str:
    # The tab holds the random key. The web process only persists ciphertext.
    handle = Fernet.generate_key().decode()
    encrypted = Fernet(handle.encode()).encrypt(token.encode())
    now = int(time.time())
    with _sessions() as db:
        db.execute("DELETE FROM sessions WHERE expires <= ?", (now,))
        db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (_key(handle), encrypted, now + _TTL))
    return handle


def _restore(handle: str) -> str | None:
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}=", handle):
        return None
    with _sessions() as db:
        row = db.execute(
            "SELECT ciphertext FROM sessions WHERE id = ? AND expires > ?",
            (_key(handle), time.time()),
        ).fetchone()
    if row:
        try:
            return Fernet(handle.encode()).decrypt(row[0], ttl=_TTL).decode()
        except InvalidToken:
            return None
    return None


_storage = st.components.v2.component(
    "twiggy_tab",
    js="""
    export default function({data, setTriggerValue}) {
      const key = "twiggy.tab.v1"
      try {
        if (data.clear) sessionStorage.removeItem(key)
        else if (data.handle) sessionStorage.setItem(key, data.handle)
        else {
          const id = sessionStorage.getItem(key)
          if (id) setTriggerValue("resume", id)
        }
      } catch { /* Storage blocked: the current Streamlit session still works. */ }
    }
    """,
)


def forget_session():
    if handle := st.session_state.get("tab_handle"):
        with _sessions() as db:
            db.execute("DELETE FROM sessions WHERE id = ?", (_key(handle),))
    st.session_state.clear()
    st.session_state.clear_tab = True


def sync_session():
    s = st.session_state
    if s.get("token") and not s.get("tab_handle"):
        s.tab_handle = _save(s.token)
        s.pop("clear_tab", None)
    handle = _storage(
        key="browser_session",
        data=dict(handle=s.get("tab_handle"), clear=s.get("clear_tab", False)),
        on_resume_change=lambda: None,
    ).resume
    if isinstance(handle, str) and not s.get("token") and not s.get("clear_tab"):
        saved = _restore(handle)
        if saved:
            s.tab_handle = handle
            s.token = saved
        else:
            s.clear_tab = True
        st.rerun()
