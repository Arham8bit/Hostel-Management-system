"""Login / logout. Real authentication is out of scope (BR: relies on UMS single sign-on),
so the demo login just checks that the ERP / staff ID exists in the database."""
from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

import db
from core import HOME, flash, render

router = APIRouter()


@router.get("/login")
def login_page(request: Request):
    if request.session.get("user"):
        return RedirectResponse("/", status_code=303)
    return render(request, "login.html")


@router.post("/login")
def login(request: Request, account_type: str = Form(...), user_id: str = Form(...)):
    user_id = user_id.strip()
    if not user_id.isdigit():
        flash(request, "ID must be a number.", "error")
        return RedirectResponse("/login", status_code=303)

    if account_type == "student":
        row = db.fetch_one(
            "SELECT student_id, full_name FROM student WHERE student_id = %s", (int(user_id),))
        if row:
            request.session["user"] = {"role": "student", "id": row["student_id"],
                                      "name": row["full_name"]}
    else:
        row = db.fetch_one(
            "SELECT staff_id, full_name, staff_category, hostel_id FROM staff WHERE staff_id = %s",
            (int(user_id),))
        if row:
            role = "warden" if row["staff_category"] == "Warden" else "staff"
            request.session["user"] = {"role": role, "id": row["staff_id"], "name": row["full_name"],
                                      "hostel_id": row["hostel_id"], "category": row["staff_category"]}

    user = request.session.get("user")
    if not user:
        flash(request, "No account found with that ID.", "error")
        return RedirectResponse("/login", status_code=303)
    return RedirectResponse(HOME[user["role"]], status_code=303)


@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)
