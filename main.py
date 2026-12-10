"""Hostel Management System - FastAPI entry point.
Run:  uvicorn main:app --reload      then open http://127.0.0.1:8000"""
import os

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from core import BASE_DIR, HOME
from routers import auth, staff, student, warden

app = FastAPI(title="Hostel Management System")
app.add_middleware(SessionMiddleware, secret_key=os.getenv("SECRET_KEY", "hms-demo-secret"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

app.include_router(auth.router)
app.include_router(student.router)
app.include_router(warden.router)
app.include_router(staff.router)


@app.get("/")
def home(request: Request):
    user = request.session.get("user")
    return RedirectResponse(HOME[user["role"]] if user else "/login", status_code=303)
