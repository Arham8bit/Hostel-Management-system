"""Maintenance / general staff screens (UC13-UC14).
  /staff                         my assigned complaints + actions + availability
  /staff/history                 my finished work and performance numbers
"""
import psycopg2
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

import db
from core import flash, render, require_role

router = APIRouter()
staff_only = require_role("staff")

ALLOWED_STATUS = ("In Progress", "Resolved")           # staff may only move work forward
AVAILABILITY = ("Available", "Busy", "On Leave")


def back(url):
    return RedirectResponse(url, status_code=303)


# ---------------------------------------------------------------- dashboard (READ)
@router.get("/staff")
def dashboard(request: Request, user=Depends(staff_only)):
    me = db.fetch_one(
        """SELECT s.staff_id, s.full_name, s.staff_category, s.employment_type,
                  s.availability_status, h.hostel_name
             FROM staff s JOIN hostel h ON h.hostel_id = s.hostel_id
            WHERE s.staff_id = %s""", (user["id"],))
    work = db.fetch_all(
        """SELECT c.complaint_id, c.category, c.description, c.priority, c.status,
                  c.assigned_at, r.room_number
             FROM complaint c JOIN room r ON r.room_id = c.room_id
            WHERE c.assigned_staff_id = %s AND c.status IN ('Assigned','In Progress','Reopened')
            ORDER BY CASE c.priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END, c.assigned_at""",
        (user["id"],))
    return render(request, "staff_dashboard.html", me=me, work=work, availability=AVAILABILITY)


# ---------------------------------------------------------------- update complaint status (UPDATE)
@router.post("/staff/complaints/{complaint_id}/status")
def update_status(request: Request, complaint_id: int, new_status: str = Form(...),
                  user=Depends(staff_only)):
    if new_status not in ALLOWED_STATUS:
        flash(request, "Staff can only mark a complaint In Progress or Resolved.", "error")
        return back("/staff")
    try:   # the WHERE clause makes sure it is MY complaint; trigger trg_complaint_update checks the life cycle
        n = db.execute(
            "UPDATE complaint SET status = %s WHERE complaint_id = %s AND assigned_staff_id = %s",
            (new_status, complaint_id, user["id"]))
        if n:
            flash(request, f"Complaint #{complaint_id} marked {new_status}.", "success")
        else:
            flash(request, "That complaint is not assigned to you.", "error")
    except psycopg2.Error as e:
        flash(request, db.db_error_message(e), "error")
    return back("/staff")


# ---------------------------------------------------------------- availability (UPDATE)
@router.post("/staff/availability")
def set_availability(request: Request, status: str = Form(...), user=Depends(staff_only)):
    if status not in AVAILABILITY:
        flash(request, "Invalid availability status.", "error")
        return back("/staff")
    try:
        db.execute("UPDATE staff SET availability_status = %s WHERE staff_id = %s", (status, user["id"]))
        flash(request, f"Availability set to {status}.", "success")
    except psycopg2.Error as e:
        flash(request, db.db_error_message(e), "error")
    return back("/staff")


# ---------------------------------------------------------------- history + performance (READ)
@router.get("/staff/history")
def history(request: Request, user=Depends(staff_only)):
    perf = db.fetch_one("SELECT * FROM v_staff_performance WHERE staff_id = %s", (user["id"],))
    done = db.fetch_all(
        """SELECT c.complaint_id, c.category, c.description, c.status, c.assigned_at, c.resolved_at,
                  c.satisfaction_rating, c.feedback_comment, r.room_number,
                  ROUND(EXTRACT(EPOCH FROM (c.resolved_at - c.assigned_at))/3600, 1) AS hours_taken
             FROM complaint c JOIN room r ON r.room_id = c.room_id
            WHERE c.assigned_staff_id = %s AND c.status IN ('Resolved','Closed')
            ORDER BY c.resolved_at DESC""", (user["id"],))
    return render(request, "staff_history.html", perf=perf, done=done)
