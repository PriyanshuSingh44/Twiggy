import json
import os

import httpx
import streamlit as st
from browser_session import forget_session
from dotenv import load_dotenv

load_dotenv()
base = os.getenv("API_URL", "http://127.0.0.1:8765").rstrip("/") + "/api/"


def error_message(response):
    try:
        data = response.json()
    except ValueError:
        data = None
    detail = data.get("detail") if isinstance(data, dict) else None
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list):
        hints = {
            "email": "Enter a valid email address.",
            "password": "Use a password with 8 to 128 characters.",
            "address": "Enter a delivery address with 3 to 400 characters.",
            "allergens": "Use up to 40 allergies with 1 to 60 characters each.",
        }
        fields = {field for issue in detail for field in issue.get("loc", [])}
        messages = [hint for field, hint in hints.items() if field in fields]
        return " ".join(messages) or "Check the submitted values and try again."
    return "Twiggy could not complete the request. Please try again later."


def headers():
    if "token" not in st.session_state:
        return {}
    return {"Authorization": "Bearer " + st.session_state.get("token", "")}


@st.cache_resource(scope="session", on_release=lambda client: client.close())
def connection():
    return httpx.Client(timeout=15)


def api(path, body=None, method=None):
    try:
        r = connection().request(
            method or ("POST" if body is not None else "GET"),
            base + path,
            headers=headers(),
            json=body,
        )
        if r.status_code == 401 and st.session_state.get("token"):
            forget_session()
            st.rerun()
        if r.is_error:
            st.error(error_message(r))
            st.stop()
        return r.json()
    except httpx.HTTPError:
        st.error("Cannot reach Twiggy. Check the API URL and service.")
        st.stop()


def chat(text, dish_id=None, *, voice=False):
    with connection().stream(
        "POST",
        base + "chat",
        headers=headers(),
        json=dict(
            text=text,
            session_id=st.session_state.get("sid"),
            dish_id=dish_id,
            cards=True,
            defer_checkout=True,
            voice=voice,
        ),
        timeout=150,
    ) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if line.startswith("data: "):
                yield json.loads(line[6:])
