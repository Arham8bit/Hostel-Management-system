"""Student screens (UC1-UC5).
  /student                      dashboard (UC1)
  /student/complaints           track complaints (UC3), rate / reopen (UC4)
  /student/complaints/new       submit complaint (UC2)
  /student/entries              gate history + late reasons (UC5)
"""
import psycopg2
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

import db
from core import flash, render, require_role

router = APIRouter()
student_only = require_role("student")

CATEGORIES = ["Plumbing", "Electrical", "Carpentry", "Masonry", "Cleaning", "Other"]
PRIORITIES = ["Low", "Medium", "High"]


def back(url):
    return RedirectResponse(url, status_code=303)


# ---------------------------------------------------------------- dashboard (READ)
@router.get("/student")
def dashboard(request: Request, user=Depends(student_only)):
    sid = user["id"]
    profile = db.fetch_one("SELECT * FROM student WHERE student_id = %s", (sid,))
    guardians = db.fetch_all(
        """SELECT full_name, relationship, phone, email, is_primary
             FROM guardian WHERE student_id = %s ORDER BY is_primary DESC, guardian_id""", (sid,))
    allocation = db.fetch_one(
        """SELECT a.allocation_status, a.academic_year, a.check_in_date, a.rules_signed, a.fee_status,
                  r.room_number, r.floor_no, r.room_type, h.hostel_name
             FROM allocation a
             JOIN room r   ON r.room_id = a.room_id
             JOIN hostel h ON h.hostel_id = r.hostel_id
            WHERE a.student_id = %s AND a.allocation_status IN ('Pending','Active')""", (sid,))
    counts = db.fetch_one(
        """SELECT COUNT(*) FILTER (WHERE status <> 'Closed') AS open_count, COUNT(*) AS total
             FROM complaint WHERE student_id = %s""", (sid,))
    return render(request, "student_dashboard.html", profile=profile, guardians=guardians,
                  allocation=allocation, counts=counts)


# ---------------------------------------------------------------- complaints
@router.get("/student/complaints")
def complaints(request: Request, user=Depends(student_only)):
    rows = db.fetch_all(
        """SELECT c.complaint_id, c.category, c.description, c.priority, c.status,
                  c.submitted_at, c.assigned_at, c.resolved_at,
                  c.student_confirmed, c.satisfaction_rating, c.feedback_comment,
                  r.room_number, sf.full_name AS assigned_to
             FROM complaint c
             JOIN room r ON r.room_id = c.room_id
             LEFT JOIN staff sf ON sf.staff_id = c.assigned_staff_id
            WHERE c.student_id = %s
            ORDER BY c.submitted_at DESC""", (user["id"],))
    return render(request, "student_complaints.html", complaints=rows)


@router.get("/student/complaints/new")
def complaint_form(request: Request, user=Depends(student_only)):
    room = db.fetch_one(
        """SELECT r.room_number, h.hostel_name
             FROM allocation a JOIN room r ON r.room_id = a.room_id
             JOIN hostel h ON h.hostel_id = r.hostel_id
            WHERE a.student_id = %s AND a.allocation_status = 'Active'""", (user["id"],))
    return render(request, "student_complaint_new.html", room=room,
                  categories=CATEGORIES, priorities=PRIORITIES)


@router.post("/student/complaints")
def submit_complaint(request: Request, category: str = Form(...), description: str = Form(...),
                     priority: str = Form("Medium"), user=Depends(student_only)):
    description = description.strip()
    if not description:
        flash(request, "Please describe the problem.", "error")
        return back("/student/complaints/new")
    alloc = db.fetch_one(
        "SELECT room_id FROM allocation WHERE student_id = %s AND allocation_status = 'Active'",
        (user["id"],))
    if not alloc:
        flash(request, "You need an active room allocation before you can file a complaint.", "error")
        return back("/student")
    try:   # CREATE. Trigger trg_complaint_insert re-checks that the room is really theirs (BR19)
        db.execute(
            """INSERT INTO complaint(student_id, room_id, category, description, priority)
               VALUES (%s, %s, %s, %s, %s)""",
            (user["id"], alloc["room_id"], category, description, priority))
        flash(request, "Complaint submitted. Hostel management will assign it soon.", "success")
    except psycopg2.Error as e:
        flash(request, db.db_error_message(e), "error")
        return back("/student/complaints/new")
    return back("/student/complaints")


@router.post("/student/complaints/{complaint_id}/rate")
def rate_complaint(request: Request, complaint_id: int, rating: int = Form(...),
                   feedback: str = Form(""), user=Depends(student_only)):
    if not 1 <= rating <= 5:
        flash(request, "Rating must be between 1 and 5.", "error")
        return back("/student/complaints")
    try:   # UPDATE through the stored procedure (confirms work, saves rating, closes complaint)
        db.call_procedure("sp_rate_complaint", complaint_id, user["id"], rating, feedback.strip() or None)
        flash(request, "Thank you! Complaint confirmed and closed.", "success")
    except psycopg2.Error as e:
        flash(request, db.db_error_message(e), "error")
    return back("/student/complaints")


@router.post("/student/complaints/{complaint_id}/reopen")
def reopen_complaint(request: Request, complaint_id: int, user=Depends(student_only)):
    try:   # UPDATE: Resolved -> Reopened (trigger validates the status change)
        n = db.execute(
            """UPDATE complaint SET status = 'Reopened'
                WHERE complaint_id = %s AND student_id = %s AND status = 'Resolved'""",
            (complaint_id, user["id"]))
        if n:
            flash(request, "Complaint reopened. Management will look at it again.", "success")
        else:
            flash(request, "Only a resolved complaint of yours can be reopened.", "error")
    except psycopg2.Error as e:
        flash(request, db.db_error_message(e), "error")
    return back("/student/complaints")


# ---------------------------------------------------------------- gate history
@router.get("/student/entries")
def entries(request: Request, user=Depends(student_only)):
    rows = db.fetch_all(
        """SELECT e.log_id, e.gate_name, e.direction, e.event_time, e.is_late, e.late_reason,
                  e.exemption_status, e.exemption_proof_ref, h.hostel_name
             FROM entry_log e JOIN hostel h ON h.hostel_id = e.hostel_id
            WHERE e.student_id = %s
            ORDER BY e.event_time DESC
            LIMIT 100""", (user["id"],))
    late_count = sum(1 for r in rows if r["is_late"])
    return render(request, "student_entries.html", entries=rows, late_count=late_count)


@router.post("/student/entries/{log_id}/reason")
def late_reason(request: Request, log_id: int, reason: str = Form(...),
                proof_ref: str = Form(...), user=Depends(student_only)):
    reason, proof_ref = reason.strip(), proof_ref.strip()
    if not reason or not proof_ref:
        flash(request, "Both a reason and the guardian email reference are required.", "error")
        return back("/student/entries")
    try:   # UPDATE through the stored procedure: sets exemption_status = 'Pending'
        db.call_procedure("sp_submit_late_reason", log_id, user["id"], reason, proof_ref)
        flash(request, "Reason submitted. The warden will review it.", "success")
    except psycopg2.Error as e:
        flash(request, db.db_error_message(e), "error")
    return back("/student/entries")
