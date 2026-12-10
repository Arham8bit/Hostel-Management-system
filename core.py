"""Shared web helpers: templates, flash messages, login guard."""
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.templating import Jinja2Templates

import db

BASE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

HOME = {"student": "/student", "warden": "/warden", "staff": "/staff"}


def flash(request: Request, text: str, kind: str = "info"):
    """Queue a one-time message (kind: info / success / error)."""
    request.session.setdefault("flashes", []).append({"text": text, "kind": kind})


def render(request: Request, name: str, **context):
    context["user"] = request.session.get("user")
    context["flashes"] = request.session.pop("flashes", [])
    return templates.TemplateResponse(request, name, context)


def require_role(*roles):
    """FastAPI dependency: only logged-in users with one of `roles` may open the page."""
    def checker(request: Request):
        user = request.session.get("user")
        if not user:
            raise HTTPException(status_code=303, headers={"Location": "/login"})
        if user["role"] not in roles:
            raise HTTPException(status_code=303, headers={"Location": HOME[user["role"]]})
        return user
    return checker


# ---- friendly database error messages (used by the warden screens) -------------------------------
CONSTRAINT_MESSAGES = {
    "room_hostel_id_room_number_key": "That room number already exists in this hostel.",
    "student_pkey": "A student with this ERP number already exists.",
    "student_cnic_key": "A student with this CNIC already exists.",
    "student_email_key": "That email is already used by another student.",
    "staff_cnic_key": "A staff member with this CNIC already exists.",
    "guardian_student_id_cnic_key": "This guardian (CNIC) is already added for the student.",
    "uq_one_open_allocation": "This student already has an open room allocation.",
    "uq_one_primary_guardian": "This student already has a primary guardian.",
    "student_cnic_check": "CNIC must be exactly 13 digits.",
    "guardian_cnic_check": "Guardian CNIC must be exactly 13 digits.",
    "staff_cnic_check": "CNIC must be exactly 13 digits.",
    "student_blood_group_check": "Choose a valid blood group.",
    "student_date_of_birth_check": "Date of birth must be in the past.",
}


def friendly_error(exc):
    """Readable message for a psycopg2 error. Trigger messages (RAISE EXCEPTION) pass through unchanged."""
    name = getattr(getattr(exc, "diag", None), "constraint_name", None)
    if name in CONSTRAINT_MESSAGES:
        return CONSTRAINT_MESSAGES[name]
    code = getattr(exc, "pgcode", None)
    if code == "23505":
        return "That record already exists."
    if code == "23514":
        return f"One of the values is not allowed ({name})."
    if code == "23503":
        return "A related record does not exist."
    if code == "22001":
        return "One of the values is too long."
    if code in ("22P02", "22007", "22008", "22023"):
        return "One of the values has the wrong format."
    return db.db_error_message(exc)
