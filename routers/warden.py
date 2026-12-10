"""Hostel management (warden) screens (UC6-UC12). Every query is limited to the warden's own hostel.
  /warden               dashboard
  /warden/rooms         rooms + occupancy, add room, maintenance toggle, hostel settings  (UC7)
  /warden/students      student list, register, details, allocate / transfer / check out  (UC6, UC8)
  /warden/complaints    assign complaints to suitable staff                               (UC10)
  /warden/entries       gate log, late entries, approve / reject exemptions               (UC11, UC15)
  /warden/staff         operational staff records and availability                        (UC9)
  /warden/reports       occupancy, complaints, staff performance, late arrivals           (UC12)
"""
from datetime import date, datetime

import psycopg2
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

import db
from core import flash, friendly_error, render, require_role

router = APIRouter()
warden_only = require_role("warden")

STAFF_FOR = {"Plumbing": "Plumber", "Electrical": "Electrician", "Carpentry": "Carpenter",
             "Masonry": "Mason", "Cleaning": "Janitorial", "Other": "General"}
ROOM_CAPACITY = {"Single": 1, "Double": 2, "Triple": 3}
BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
STAFF_CATEGORIES = ["Warden", "General", "Plumber", "Electrician", "Carpenter", "Mason", "Janitorial"]
COMPLAINT_STATUSES = ["Submitted", "Assigned", "In Progress", "Resolved", "Closed", "Reopened"]


def back(url):
    return RedirectResponse(url, status_code=303)


def my_hostel(user):
    return db.fetch_one("SELECT * FROM hostel WHERE hostel_id = %s", (user["hostel_id"],))


def default_year():
    t = date.today()
    y = t.year if t.month >= 7 else t.year - 1
    return f"{y}-{(y + 1) % 100:02d}"


def done(request, url, ok_text, fn):
    """Run fn(); show ok_text on success or a friendly error message on failure; redirect to url."""
    try:
        fn()
        flash(request, ok_text, "success")
    except psycopg2.Error as e:
        flash(request, friendly_error(e), "error")
    except ValueError as e:
        flash(request, str(e), "error")
    return back(url)


# =============================================================== DASHBOARD
@router.get("/warden")
def dashboard(request: Request, user=Depends(warden_only)):
    hid = user["hostel_id"]
    hostel = my_hostel(user)
    beds = db.fetch_one(
        """SELECT COALESCE(SUM(capacity),0) AS total_beds, COALESCE(SUM(occupied),0) AS occupied_beds,
                  COUNT(*) AS rooms,
                  COUNT(*) FILTER (WHERE effective_status = 'Under Maintenance') AS rooms_maintenance
             FROM v_room_occupancy WHERE hostel_name = %s""", (hostel["hostel_name"],))
    complaints = db.fetch_one(
        """SELECT COUNT(*) FILTER (WHERE c.status = 'Submitted') AS unassigned,
                  COUNT(*) FILTER (WHERE c.status IN ('Assigned','In Progress','Reopened')) AS in_work
             FROM complaint c JOIN room r ON r.room_id = c.room_id
            WHERE r.hostel_id = %s""", (hid,))
    pending = db.fetch_one(
        "SELECT COUNT(*) AS n FROM entry_log WHERE hostel_id = %s AND exemption_status = 'Pending'", (hid,))
    # "Needs attention" list: unassigned complaints, pending exemptions, pending allocations
    attention = []
    for c in db.fetch_all(
            """SELECT c.complaint_id, c.category, c.priority, r.room_number
                 FROM complaint c JOIN room r ON r.room_id = c.room_id
                WHERE r.hostel_id = %s AND c.status IN ('Submitted','Reopened')
                ORDER BY CASE c.priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END, c.submitted_at
                LIMIT 5""", (hid,)):
        attention.append({"link": "/warden/complaints", "title": f"Complaint #{c['complaint_id']} needs a {c['category'].lower()} worker",
                          "detail": f"Room {c['room_number']} . {c['priority']} priority"})
    for e in db.fetch_all(
            """SELECT e.log_id, st.full_name, e.event_time FROM entry_log e
                 JOIN student st ON st.student_id = e.student_id
                WHERE e.hostel_id = %s AND e.exemption_status = 'Pending'
                ORDER BY e.event_time LIMIT 5""", (hid,)):
        attention.append({"link": "/warden/entries", "title": f"Late-entry exemption from {e['full_name']}",
                          "detail": e["event_time"].strftime("%d %b, %H:%M") + " . waiting for your decision"})
    for a in db.fetch_all(
            """SELECT s.student_id, s.full_name, r.room_number FROM allocation a
                 JOIN student s ON s.student_id = a.student_id JOIN room r ON r.room_id = a.room_id
                WHERE r.hostel_id = %s AND a.allocation_status = 'Pending' LIMIT 5""", (hid,)):
        attention.append({"link": f"/warden/students/{a['student_id']}", "title": f"{a['full_name']}: hostel rules not signed",
                          "detail": f"Allocation to {a['room_number']} is still Pending"})
    return render(request, "warden_dashboard.html", hostel=hostel, beds=beds,
                  complaints=complaints, pending=pending["n"], attention=attention)


# =============================================================== ROOMS (UC7)
@router.get("/warden/rooms")
def rooms(request: Request, user=Depends(warden_only)):
    hostel = my_hostel(user)
    rows = db.fetch_all(
        """SELECT o.room_id, o.room_number, o.floor_no, o.room_type, o.capacity, o.room_status,
                  o.occupied, o.free_beds, o.effective_status,
                  (SELECT string_agg(s.full_name, ', ' ORDER BY s.full_name)
                     FROM allocation a JOIN student s ON s.student_id = a.student_id
                    WHERE a.room_id = o.room_id AND a.allocation_status IN ('Pending','Active')) AS residents
             FROM v_room_occupancy o
            WHERE o.hostel_name = %s
            ORDER BY o.floor_no, o.room_number""", (hostel["hostel_name"],))
    return render(request, "warden_rooms.html", hostel=hostel, rooms=rows, room_types=list(ROOM_CAPACITY))


@router.post("/warden/rooms")
def add_room(request: Request, room_number: str = Form(...), floor_no: int = Form(...),
             room_type: str = Form(...), user=Depends(warden_only)):
    hostel = my_hostel(user)

    def work():
        if room_type not in ROOM_CAPACITY:
            raise ValueError("Choose a valid room type.")
        if not 0 <= floor_no <= hostel["total_floors"]:
            raise ValueError(f"Floor must be between 0 and {hostel['total_floors']}.")
        db.execute(  # CREATE
            """INSERT INTO room(hostel_id, room_number, floor_no, capacity, room_type)
               VALUES (%s, %s, %s, %s, %s)""",
            (user["hostel_id"], room_number.strip(), floor_no, ROOM_CAPACITY[room_type], room_type))
    return done(request, "/warden/rooms", f"Room {room_number.strip()} added.", work)


@router.post("/warden/rooms/{room_id}/status")
def room_status(request: Request, room_id: int, new_status: str = Form(...), user=Depends(warden_only)):
    def work():
        if new_status not in ("Available", "Under Maintenance"):
            raise ValueError("Invalid room status.")
        occ = db.fetch_one(
            """SELECT occupied FROM v_room_occupancy o JOIN room r ON r.room_id = o.room_id
                WHERE o.room_id = %s AND r.hostel_id = %s""", (room_id, user["hostel_id"]))
        if not occ:
            raise ValueError("Room not found in your hostel.")
        if new_status == "Under Maintenance" and occ["occupied"] > 0:
            raise ValueError("Move the residents out before putting this room under maintenance.")
        db.execute("UPDATE room SET room_status = %s WHERE room_id = %s AND hostel_id = %s",   # UPDATE
                   (new_status, room_id, user["hostel_id"]))
    return done(request, "/warden/rooms", f"Room status set to {new_status}.", work)


@router.post("/warden/hostel")
def hostel_settings(request: Request, curfew_time: str = Form(...), contact_phone: str = Form(""),
                    user=Depends(warden_only)):
    def work():
        datetime.strptime(curfew_time, "%H:%M")
        db.execute("UPDATE hostel SET curfew_time = %s, contact_phone = %s WHERE hostel_id = %s",   # UPDATE
                   (curfew_time, contact_phone.strip() or None, user["hostel_id"]))
    return done(request, "/warden/rooms", "Hostel settings saved.", work)


# =============================================================== STUDENTS (UC6, UC8)
@router.get("/warden/students")
def students(request: Request, q: str = "", status: str = "", user=Depends(warden_only)):
    hostel = my_hostel(user)
    rows = db.fetch_all(
        """SELECT s.student_id, s.full_name, s.gender, s.status, s.phone,
                  cur.room_number, cur.allocation_status, cur.fee_status
             FROM student s
             LEFT JOIN LATERAL (
                  SELECT r.room_number, r.hostel_id, a.allocation_status, a.fee_status
                    FROM allocation a JOIN room r ON r.room_id = a.room_id
                   WHERE a.student_id = s.student_id AND a.allocation_status IN ('Pending','Active')
                   LIMIT 1) cur ON TRUE
            WHERE (cur.hostel_id = %(hid)s OR (cur.hostel_id IS NULL AND s.gender = %(gender)s))
              AND (%(q)s = '' OR s.full_name ILIKE '%%' || %(q)s || '%%' OR CAST(s.student_id AS TEXT) LIKE %(q)s || '%%')
              AND (%(status)s = '' OR s.status = %(status)s)
            ORDER BY s.student_id""",
        {"hid": user["hostel_id"], "gender": hostel["gender_type"], "q": q.strip(), "status": status})
    return render(request, "warden_students.html", students=rows, hostel=hostel, q=q, status=status)


@router.get("/warden/students/new")
def student_form(request: Request, user=Depends(warden_only)):
    return render(request, "warden_student_new.html", blood_groups=BLOOD_GROUPS)


@router.post("/warden/students")
def register_student(request: Request, student_id: int = Form(...), full_name: str = Form(...),
                     cnic: str = Form(...), dob: str = Form(...), gender: str = Form(...),
                     phone: str = Form(...), email: str = Form(...), address: str = Form(...),
                     blood: str = Form(...), medical: str = Form(""),
                     g_name: str = Form(...), g_relation: str = Form(...), g_cnic: str = Form(...),
                     g_phone: str = Form(...), g_email: str = Form(""), user=Depends(warden_only)):
    try:   # CREATE student + first guardian in one transaction (stored procedure)
        db.call_procedure("sp_register_student", student_id, full_name.strip(), cnic.strip(), dob, gender,
                          phone.strip(), email.strip(), address.strip(), blood, medical.strip() or None,
                          g_name.strip(), g_relation.strip(), g_cnic.strip(), g_phone.strip(),
                          g_email.strip() or None)
    except psycopg2.Error as e:
        flash(request, friendly_error(e), "error")
        return back("/warden/students/new")
    flash(request, "Student registered. You can now allocate a room.", "success")
    return back(f"/warden/students/{student_id}")


@router.get("/warden/students/{sid}")
def student_detail(request: Request, sid: int, user=Depends(warden_only)):
    hostel = my_hostel(user)
    student = db.fetch_one("SELECT * FROM student WHERE student_id = %s", (sid,))
    if not student:
        flash(request, "Student not found.", "error")
        return back("/warden/students")
    guardians = db.fetch_all(
        "SELECT * FROM guardian WHERE student_id = %s ORDER BY is_primary DESC, guardian_id", (sid,))
    history = db.fetch_all(
        """SELECT a.*, r.room_number, r.hostel_id, h.hostel_name
             FROM allocation a JOIN room r ON r.room_id = a.room_id JOIN hostel h ON h.hostel_id = r.hostel_id
            WHERE a.student_id = %s ORDER BY a.allocation_id DESC""", (sid,))
    open_alloc = next((a for a in history if a["allocation_status"] in ("Pending", "Active")), None)
    free_rooms = db.fetch_all(
        """SELECT o.room_id, o.room_number, o.room_type, o.free_beds
             FROM v_room_occupancy o
            WHERE o.hostel_name = %s AND o.effective_status = 'Available'
            ORDER BY o.floor_no, o.room_number""", (hostel["hostel_name"],))
    return render(request, "warden_student_detail.html", s=student, guardians=guardians, history=history,
                  open_alloc=open_alloc, free_rooms=free_rooms, hostel=hostel, year=default_year(),
                  mine=bool(open_alloc and open_alloc["hostel_id"] == user["hostel_id"]))


@router.post("/warden/students/{sid}/update")
def update_student(request: Request, sid: int, phone: str = Form(...), email: str = Form(...),
                   home_address: str = Form(...), medical_notes: str = Form(""),
                   user=Depends(warden_only)):
    return done(request, f"/warden/students/{sid}", "Student details updated.",
                lambda: db.execute(   # UPDATE
                    """UPDATE student SET phone = %s, email = %s, home_address = %s, medical_notes = %s
                        WHERE student_id = %s""",
                    (phone.strip(), email.strip(), home_address.strip(), medical_notes.strip() or None, sid)))


@router.post("/warden/students/{sid}/guardian")
def add_guardian(request: Request, sid: int, full_name: str = Form(...), relationship: str = Form(...),
                 cnic: str = Form(...), phone: str = Form(...), email: str = Form(""),
                 user=Depends(warden_only)):
    return done(request, f"/warden/students/{sid}", "Guardian added.",
                lambda: db.execute(   # CREATE (trigger trg_guardian_limit allows max 2)
                    """INSERT INTO guardian(student_id, full_name, relationship, cnic, phone, email, is_primary)
                       VALUES (%s, %s, %s, %s, %s, %s, FALSE)""",
                    (sid, full_name.strip(), relationship.strip(), cnic.strip(), phone.strip(),
                     email.strip() or None)))


def alloc_in_my_hostel(sid, hostel_id, statuses):
    return db.fetch_one(
        """SELECT a.allocation_id, a.room_id FROM allocation a JOIN room r ON r.room_id = a.room_id
            WHERE a.student_id = %s AND r.hostel_id = %s AND a.allocation_status = ANY(%s)""",
        (sid, hostel_id, list(statuses)))


def room_in_my_hostel(room_id, hostel_id):
    if not db.fetch_one("SELECT 1 AS ok FROM room WHERE room_id = %s AND hostel_id = %s", (room_id, hostel_id)):
        raise ValueError("That room does not belong to your hostel.")


@router.post("/warden/students/{sid}/allocate")
def allocate(request: Request, sid: int, room_id: int = Form(...), academic_year: str = Form(...),
             rules_signed: str = Form(""), fee_status: str = Form("Pending"), user=Depends(warden_only)):
    def work():
        room_in_my_hostel(room_id, user["hostel_id"])
        db.call_procedure("sp_allocate_room", sid, room_id, academic_year.strip(),   # CREATE (trigger checks)
                          rules_signed == "on", fee_status)
    return done(request, f"/warden/students/{sid}", "Room allocated.", work)


@router.post("/warden/students/{sid}/sign-rules")
def sign_rules(request: Request, sid: int, user=Depends(warden_only)):
    def work():
        if not alloc_in_my_hostel(sid, user["hostel_id"], ["Pending"]):
            raise ValueError("No pending allocation in your hostel for this student.")
        with db.get_cursor() as cur:   # two UPDATEs in ONE transaction
            cur.execute(
                """UPDATE allocation SET rules_signed = TRUE, allocation_status = 'Active',
                          check_in_date = CURRENT_DATE
                    WHERE student_id = %s AND allocation_status = 'Pending'""", (sid,))
            cur.execute("UPDATE student SET status = 'Resident' WHERE student_id = %s", (sid,))
    return done(request, f"/warden/students/{sid}", "Hostel rules recorded as signed. Allocation is now Active.", work)


@router.post("/warden/students/{sid}/fee")
def fee(request: Request, sid: int, fee_status: str = Form(...), user=Depends(warden_only)):
    def work():
        if not alloc_in_my_hostel(sid, user["hostel_id"], ["Pending", "Active"]):
            raise ValueError("No open allocation in your hostel for this student.")
        db.execute("""UPDATE allocation SET fee_status = %s
                       WHERE student_id = %s AND allocation_status IN ('Pending','Active')""", (fee_status, sid))
    return done(request, f"/warden/students/{sid}", "Fee status updated.", work)


@router.post("/warden/students/{sid}/transfer")
def transfer(request: Request, sid: int, new_room_id: int = Form(...), user=Depends(warden_only)):
    def work():
        if not alloc_in_my_hostel(sid, user["hostel_id"], ["Active"]):
            raise ValueError("This student has no active allocation in your hostel.")
        room_in_my_hostel(new_room_id, user["hostel_id"])
        db.call_procedure("sp_transfer_room", sid, new_room_id)   # closes old row, creates new row
    return done(request, f"/warden/students/{sid}", "Student moved to the new room.", work)


@router.post("/warden/students/{sid}/checkout")
def checkout(request: Request, sid: int, user=Depends(warden_only)):
    def work():
        if not alloc_in_my_hostel(sid, user["hostel_id"], ["Active"]):
            raise ValueError("This student has no active allocation in your hostel.")
        db.call_procedure("sp_checkout_student", sid)   # record kept, never deleted
    return done(request, f"/warden/students/{sid}", "Student checked out. The record is kept.", work)


@router.post("/warden/students/{sid}/cancel")
def cancel_allocation(request: Request, sid: int, user=Depends(warden_only)):
    def work():
        if not alloc_in_my_hostel(sid, user["hostel_id"], ["Pending"]):
            raise ValueError("No pending allocation in your hostel for this student.")
        db.execute("""UPDATE allocation SET allocation_status = 'Cancelled'
                       WHERE student_id = %s AND allocation_status = 'Pending'""", (sid,))
    return done(request, f"/warden/students/{sid}", "Pending allocation cancelled.", work)


# =============================================================== COMPLAINTS (UC10)
@router.get("/warden/complaints")
def complaints(request: Request, flt: str = "open", user=Depends(warden_only)):
    where, params = "", {"hid": user["hostel_id"]}
    if flt == "open":
        where = "AND c.status IN ('Submitted','Assigned','In Progress','Reopened')"
    elif flt in COMPLAINT_STATUSES:
        where, params["st"] = "AND c.status = %(st)s", flt
    else:
        flt = "all"
    rows = db.fetch_all(
        f"""SELECT c.complaint_id, c.category, c.description, c.priority, c.status, c.submitted_at,
                   c.resolved_at, c.assigned_staff_id, c.satisfaction_rating,
                   st.full_name AS student, r.room_number, sf.full_name AS assigned_to
              FROM complaint c
              JOIN room r ON r.room_id = c.room_id
              JOIN student st ON st.student_id = c.student_id
              LEFT JOIN staff sf ON sf.staff_id = c.assigned_staff_id
             WHERE r.hostel_id = %(hid)s {where}
             ORDER BY CASE c.priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END, c.submitted_at""", params)
    available = db.fetch_all(
        """SELECT staff_id, full_name, staff_category FROM staff
            WHERE hostel_id = %s AND availability_status = 'Available' AND staff_category <> 'Warden'
            ORDER BY full_name""", (user["hostel_id"],))
    eligible = {c["complaint_id"]: [s for s in available
                                    if s["staff_category"] == STAFF_FOR[c["category"]]
                                    and s["staff_id"] != c["assigned_staff_id"]]
                for c in rows if c["status"] in ("Submitted", "Assigned", "Reopened")}
    return render(request, "warden_complaints.html", complaints=rows, eligible=eligible, flt=flt,
                  statuses=COMPLAINT_STATUSES, staff_for=STAFF_FOR)


@router.post("/warden/complaints/{complaint_id}/assign")
def assign(request: Request, complaint_id: int, staff_id: int = Form(...), user=Depends(warden_only)):
    def work():
        if not db.fetch_one(
                """SELECT 1 AS ok FROM complaint c JOIN room r ON r.room_id = c.room_id
                    WHERE c.complaint_id = %s AND r.hostel_id = %s""", (complaint_id, user["hostel_id"])):
            raise ValueError("That complaint does not belong to your hostel.")
        db.call_procedure("sp_assign_complaint", complaint_id, staff_id)   # trigger checks category/availability
    return done(request, "/warden/complaints", f"Complaint #{complaint_id} assigned.", work)


# =============================================================== GATE LOGS + EXEMPTIONS (UC11, UC15)
@router.get("/warden/entries")
def entries(request: Request, flt: str = "pending", user=Depends(warden_only)):
    where = {"pending": "AND e.exemption_status = 'Pending'", "late": "AND e.is_late"}.get(flt, "")
    if flt not in ("pending", "late"):
        flt = "all"
    rows = db.fetch_all(
        f"""SELECT e.log_id, e.student_id, st.full_name, e.gate_name, e.direction, e.event_time, e.is_late,
                   e.late_reason, e.exemption_status, e.exemption_proof_ref, e.reviewed_at,
                   rv.full_name AS reviewed_by
              FROM entry_log e
              JOIN student st ON st.student_id = e.student_id
              LEFT JOIN staff rv ON rv.staff_id = e.reviewed_by
             WHERE e.hostel_id = %s {where}
             ORDER BY e.event_time DESC LIMIT 200""", (user["hostel_id"],))
    residents = db.fetch_all(
        """SELECT s.student_id, s.full_name, r.room_number
             FROM allocation a JOIN student s ON s.student_id = a.student_id JOIN room r ON r.room_id = a.room_id
            WHERE a.allocation_status = 'Active' AND r.hostel_id = %s ORDER BY s.full_name""", (user["hostel_id"],))
    hostel = my_hostel(user)
    return render(request, "warden_entries.html", entries=rows, flt=flt, residents=residents, hostel=hostel)


@router.post("/warden/entries/{log_id}/review")
def review(request: Request, log_id: int, decision: str = Form(...), user=Depends(warden_only)):
    def work():
        if not db.fetch_one("SELECT 1 AS ok FROM entry_log WHERE log_id = %s AND hostel_id = %s",
                            (log_id, user["hostel_id"])):
            raise ValueError("That gate record does not belong to your hostel.")
        db.call_procedure("sp_review_exemption", log_id, user["id"], decision)
    return done(request, "/warden/entries", f"Exemption {decision.lower()}.", work)


@router.post("/warden/entries")
def add_entry(request: Request, student_id: int = Form(...), direction: str = Form(...),
              gate_name: str = Form(...), event_time: str = Form(""), user=Depends(warden_only)):
    def work():   # simulates the gate machine (UC15); trigger trg_entry_late sets is_late
        if not alloc_in_my_hostel(student_id, user["hostel_id"], ["Active"]):
            raise ValueError("That student is not an active resident of your hostel.")
        db.execute(   # CREATE
            """INSERT INTO entry_log(student_id, hostel_id, gate_name, direction, event_time)
               VALUES (%s, %s, %s, %s, COALESCE(%s::timestamp, now()))""",
            (student_id, user["hostel_id"], gate_name.strip(), direction, event_time or None))
    return done(request, "/warden/entries?flt=all", "Gate event recorded.", work)


# =============================================================== STAFF (UC9)
@router.get("/warden/staff")
def staff_list(request: Request, user=Depends(warden_only)):
    rows = db.fetch_all(
        """SELECT s.staff_id, s.full_name, s.cnic, s.phone, s.staff_category, s.employment_type,
                  s.agency_ref, s.availability_status, s.joined_on,
                  (SELECT COUNT(*) FROM complaint c WHERE c.assigned_staff_id = s.staff_id
                      AND c.status IN ('Assigned','In Progress','Reopened')) AS active_jobs
             FROM staff s WHERE s.hostel_id = %s ORDER BY s.staff_category, s.full_name""", (user["hostel_id"],))
    return render(request, "warden_staff.html", staff=rows, categories=STAFF_CATEGORIES)


@router.post("/warden/staff")
def add_staff(request: Request, full_name: str = Form(...), cnic: str = Form(...), phone: str = Form(...),
              staff_category: str = Form(...), employment_type: str = Form(...), agency_ref: str = Form(""),
              joined_on: str = Form(""), user=Depends(warden_only)):
    ref = agency_ref.strip() or None if employment_type == "OPL" else None
    return done(request, "/warden/staff", f"{full_name.strip()} added to staff.",
                lambda: db.execute(   # CREATE
                    """INSERT INTO staff(hostel_id, full_name, cnic, phone, staff_category, employment_type,
                                         agency_ref, joined_on)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (user["hostel_id"], full_name.strip(), cnic.strip(), phone.strip(), staff_category,
                     employment_type, ref, joined_on or None)))


@router.post("/warden/staff/{staff_id}/availability")
def staff_availability(request: Request, staff_id: int, status: str = Form(...), user=Depends(warden_only)):
    def work():
        n = db.execute("UPDATE staff SET availability_status = %s WHERE staff_id = %s AND hostel_id = %s",
                       (status, staff_id, user["hostel_id"]))   # UPDATE
        if not n:
            raise ValueError("Staff member not found in your hostel.")
    return done(request, "/warden/staff", "Availability updated.", work)


# =============================================================== REPORTS (UC12)
@router.get("/warden/reports")
def reports(request: Request, user=Depends(warden_only)):
    hostel = my_hostel(user)
    hn, hid = hostel["hostel_name"], user["hostel_id"]
    by_floor = db.fetch_all(
        """SELECT floor_no, COUNT(*) AS rooms, SUM(capacity) AS beds, SUM(occupied) AS occupied,
                  ROUND(100.0 * SUM(occupied) / NULLIF(SUM(capacity), 0), 0) AS pct
             FROM v_room_occupancy WHERE hostel_name = %s GROUP BY floor_no ORDER BY floor_no""", (hn,))
    by_category = db.fetch_all(
        """SELECT category, COUNT(*) AS total, COUNT(*) FILTER (WHERE resolved_at IS NOT NULL) AS resolved,
                  ROUND(AVG(hours_to_resolve)::numeric, 1) AS avg_hours,
                  ROUND(AVG(satisfaction_rating)::numeric, 2) AS avg_rating
             FROM v_complaint_resolution WHERE hostel_name = %s GROUP BY category ORDER BY total DESC""", (hn,))
    performance = db.fetch_all(
        """SELECT p.* FROM v_staff_performance p JOIN staff s ON s.staff_id = p.staff_id
            WHERE s.hostel_id = %s AND p.total_assigned > 0 ORDER BY p.total_resolved DESC, p.full_name""", (hid,))
    late = db.fetch_all(
        """SELECT st.student_id, st.full_name, COUNT(*) AS late_count,
                  COUNT(*) FILTER (WHERE e.exemption_status = 'Approved') AS approved,
                  COUNT(*) FILTER (WHERE e.exemption_status = 'Rejected') AS rejected,
                  COUNT(*) FILTER (WHERE e.exemption_status = 'Pending')  AS pending,
                  COUNT(*) FILTER (WHERE e.exemption_status = 'None')     AS unexcused
             FROM entry_log e JOIN student st ON st.student_id = e.student_id
            WHERE e.hostel_id = %s AND e.is_late
            GROUP BY st.student_id, st.full_name ORDER BY late_count DESC, st.full_name LIMIT 10""", (hid,))
    return render(request, "warden_reports.html", hostel=hostel, by_floor=by_floor, by_category=by_category,
                  performance=performance, late=late)
