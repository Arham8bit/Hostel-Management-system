# Hostel Management System
## CS 341 Database Systems Course Project

**Section:** [Add section]  
**Instructor:** [Add instructor]  
**Team members:** [Add all members and student IDs]  
**Submission date:** 10 December 2026

> Drafting note: this report is based on the current application and SQL files in the project workspace, plus the Milestone 1 details supplied by the team. Replace bracketed items, confirm all interview and competitor-analysis claims against the original evidence, and insert the requested screenshots and diagrams before submission.

## Abstract

The Hostel Management System (HMS) is a browser-based OLTP application for managing university hostel records and day-to-day operations. It supports student registration, guardian records, room allocation and transfer history, maintenance complaints, staff assignments, gate-entry records, and late-arrival exemption review. PostgreSQL stores the data and enforces important business rules through constraints, triggers, stored procedures, and views. A FastAPI application with Jinja templates provides role-specific screens for students, wardens, and maintenance staff.

## 1. Business Scenario and Rules

### 1.1 Scenario

The project addresses hostel administration processes that may otherwise rely on paper registers, separate documents, or scattered staff records. The system brings room occupancy, student and guardian information, complaint handling, and gate logs into one relational database. It is intended for a university with separate male and female hostels.

The Milestone 1 report records an interview with Warden Rizwan Bukhari on 5 November 2026 and reviews StarRez, eSchool.pk, and UMS. Carry forward the original report's specific findings and attach the interview proof; this draft does not replace that evidence. The opportunity identified in Milestone 1 was to support room allocation, complaint tracking, and guardian-backed late-entry exemptions in one lightweight system.

### 1.2 Users and scope

- **Student:** views their profile, guardians, allocation, complaints, and gate history; submits complaints and late-entry reasons; rates resolved work or reopens it.
- **Warden:** manages hostel rooms, students, allocations, staff, complaints, gate entries, exemption decisions, and operational reports for their hostel.
- **Maintenance staff:** views assigned complaints, advances permitted work statuses, updates availability, and reviews completed-work history.

The demo login identifies a user by an existing student or staff ID. It is not production authentication and does not implement UMS single sign-on. Gate events are entered through a warden screen to simulate a gate machine.

### 1.3 Business rules implemented

Rules are enforced at the database layer where practical so they apply even when data is changed outside the web form.

| Rule | Enforcement |
|---|---|
| Student and guardian identifiers and required values must be valid. | Primary keys, unique constraints, `NOT NULL`, and `CHECK` constraints. |
| A student has at most two guardians and at most one primary guardian. | Trigger `trg_guardian_limit` and partial unique index `uq_one_primary_guardian`. |
| A student can have only one open allocation at a time. | Partial unique index `uq_one_open_allocation` for Pending or Active allocations. |
| Student gender must match hostel gender; a room must have capacity and not be under maintenance. | Trigger `trg_check_allocation`; capacity and room type are also constrained. |
| Room transfer and checkout retain allocation history. | Procedures close the old allocation row rather than deleting it. |
| A complaint must relate to the student's active room. | Trigger `trg_complaint_insert`. |
| Complaint assignment must match trade, hostel, and staff availability. | Trigger `trg_complaint_update`; category-to-trade mapping is also used by the warden screen. |
| Complaint status changes follow the permitted workflow; timestamps and ratings are valid. | Trigger `trg_complaint_update`, procedure `sp_rate_complaint`, and table constraints. |
| Late inbound entries are identified using the relevant hostel curfew. | Trigger `trg_entry_late`, reading curfew from the entry's `hostel_id`. |
| Exemption decisions must be made by a warden and recorded. | Procedure `sp_review_exemption`; `reviewed_by` and `reviewed_at` are stored in `entry_log`. |

## 2. Data Model

The design contains eight entities, within the project requirement of six to eight. Allocation is an associative/history entity between students and rooms. A student may have many historical allocations, but the database permits only one Pending or Active allocation at a time.

### 2.1 ER model

The following Mermaid ER diagram uses crow's-foot cardinalities and reflects the current foreign keys. Render it in the final report or recreate it in DB Designer or a similar tool if a diagram export is required.

```mermaid
erDiagram
    HOSTEL ||--o{ ROOM : contains
    HOSTEL ||--o{ STAFF : employs
    STUDENT ||--o{ GUARDIAN : has
    STUDENT ||--o{ ALLOCATION : receives
    ROOM ||--o{ ALLOCATION : assigned_to
    STUDENT ||--o{ COMPLAINT : submits
    ROOM ||--o{ COMPLAINT : concerns
    STAFF o|--o{ COMPLAINT : handles
    STUDENT ||--o{ ENTRY_LOG : generates
    HOSTEL ||--o{ ENTRY_LOG : records_for
    STAFF o|--o{ ENTRY_LOG : reviews

    STUDENT {
        int student_id PK
        varchar full_name
        char cnic UK
        date date_of_birth
        varchar gender
        varchar phone
        varchar email UK
        text home_address
        varchar blood_group
        text medical_notes
        varchar photo_path
        date registered_on
        varchar status
    }
    GUARDIAN {
        int guardian_id PK
        int student_id FK
        varchar full_name
        varchar relationship
        char cnic
        varchar phone
        varchar email
        boolean is_primary
    }
    HOSTEL {
        int hostel_id PK
        varchar hostel_name UK
        varchar gender_type
        varchar location
        int total_floors
        time curfew_time
        varchar contact_phone
    }
    ROOM {
        int room_id PK
        int hostel_id FK
        varchar room_number
        int floor_no
        int capacity
        varchar room_type
        varchar room_status
    }
    STAFF {
        int staff_id PK
        int hostel_id FK
        varchar full_name
        char cnic UK
        varchar phone
        varchar staff_category
        varchar employment_type
        varchar agency_ref
        varchar availability_status
        date joined_on
    }
    ALLOCATION {
        int allocation_id PK
        int student_id FK
        int room_id FK
        varchar academic_year
        date allocation_date
        date check_in_date
        date check_out_date
        varchar allocation_status
        boolean rules_signed
        varchar fee_status
    }
    COMPLAINT {
        int complaint_id PK
        int student_id FK
        int room_id FK
        int assigned_staff_id FK
        varchar category
        text description
        varchar priority
        varchar status
        timestamp submitted_at
        timestamp assigned_at
        timestamp resolved_at
        boolean student_confirmed
        int satisfaction_rating
        text feedback_comment
    }
    ENTRY_LOG {
        int log_id PK
        int student_id FK
        int hostel_id FK
        varchar gate_name
        varchar direction
        timestamp event_time
        boolean is_late
        text late_reason
        varchar exemption_status
        varchar exemption_proof_ref
        int reviewed_by FK
        timestamp reviewed_at
    }
```

**Participation notes:** each guardian, room, staff member, allocation, complaint, and entry log must reference its parent record(s), as indicated by non-null foreign keys. A complaint may be unassigned, and an entry log may not yet have a reviewer. A student may have no guardian rows only in the abstract model, but the registration procedure creates the first guardian as part of the registration transaction.

### 2.2 Relational schema

- `STUDENT(student_id PK, full_name, cnic UQ, date_of_birth, gender, phone, email UQ, home_address, blood_group, medical_notes, photo_path, registered_on, status)`
- `GUARDIAN(guardian_id PK, student_id FK, full_name, relationship, cnic, phone, email, is_primary)`; `UNIQUE(student_id, cnic)` and at most one primary guardian per student.
- `HOSTEL(hostel_id PK, hostel_name UQ, gender_type, location, total_floors, curfew_time, contact_phone)`
- `ROOM(room_id PK, hostel_id FK, room_number, floor_no, capacity, room_type, room_status)`; `UNIQUE(hostel_id, room_number)`.
- `STAFF(staff_id PK, hostel_id FK, full_name, cnic UQ, phone, staff_category, employment_type, agency_ref, availability_status, joined_on)`
- `ALLOCATION(allocation_id PK, student_id FK, room_id FK, academic_year, allocation_date, check_in_date, check_out_date, allocation_status, rules_signed, fee_status)`; a partial unique index allows one open allocation per student.
- `COMPLAINT(complaint_id PK, student_id FK, room_id FK, assigned_staff_id FK nullable, category, description, priority, status, submitted_at, assigned_at, resolved_at, student_confirmed, satisfaction_rating, feedback_comment)`
- `ENTRY_LOG(log_id PK, student_id FK, hostel_id FK, gate_name, direction, event_time, is_late, late_reason, exemption_status, exemption_proof_ref, reviewed_by FK nullable, reviewed_at)`

### 2.3 Normalization and integrity

Each table represents one principal entity or relationship/history record. Attributes describe that row's key, and related entity details are referenced by foreign keys rather than copied into each row. Examples include storing hostel curfew once in `HOSTEL`, staff details once in `STAFF`, and room-move history as separate `ALLOCATION` rows. The derived room state `Full` is calculated by `v_room_occupancy` rather than stored, avoiding an update anomaly. These choices support the intended 3NF design; include the team's functional-dependency analysis and the final diagram in the submitted report.

Important integrity constraints in `sql/01_schema.sql` include primary and foreign keys, uniqueness, allowed-value checks, date/range checks, `ON DELETE RESTRICT` for retained records, and indexes for frequently queried foreign keys/status fields. Capacity, gender matching, work assignment compatibility, and other cross-row rules require triggers or procedures rather than ordinary row-level `CHECK` constraints.

## 3. Database Implementation

### 3.1 Triggers

| Trigger | Purpose |
|---|---|
| `trg_guardian_limit` | Rejects an insert that would exceed two guardians for a student. |
| `trg_check_allocation` | Checks gender/hostel compatibility, maintenance status, and room capacity for open allocations. Locks the room row while checking capacity. |
| `trg_complaint_insert` | Rejects a complaint unless the student currently has an active allocation to that room; initializes complaint workflow fields. |
| `trg_complaint_update` | Validates assigned staff trade, availability, and hostel; enforces permitted status transitions; manages timestamps and staff availability; restricts ratings to resolved work. |
| `trg_entry_late` | Sets `is_late` for inbound events based on the associated hostel's curfew and initializes exemption status. |

### 3.2 Stored procedures

| Procedure | Purpose and application use |
|---|---|
| `sp_register_student` | Inserts a student and their first primary guardian together. Called by the warden registration form. |
| `sp_allocate_room` | Creates a Pending allocation until rules are signed, or an Active allocation when signed. |
| `sp_transfer_room` | Closes the old allocation as Transferred and creates a new allocation, preserving room history. |
| `sp_checkout_student` | Completes the active allocation and marks the student's status as Left without deleting history. |
| `sp_assign_complaint` | Assigns a complaint; the update trigger validates eligibility and changes availability. |
| `sp_rate_complaint` | Allows the student to confirm and rate their resolved complaint, then closes it. |
| `sp_submit_late_reason` | Saves a late reason and proof reference and moves the exemption to Pending. |
| `sp_review_exemption` | Lets a warden approve or reject a pending exemption and records reviewer and review time. |

### 3.3 Views

- `v_room_occupancy`: room capacity, occupied/free beds, and derived effective status.
- `v_staff_performance`: assignment totals, resolutions, average resolution time, and average rating.
- `v_pending_exemptions`: late-entry exemptions awaiting review.
- `v_complaint_resolution`: complaint, student, room, hostel, staff, status, timing, and rating information for reports.

The schema and database logic are in [sql/01_schema.sql](sql/01_schema.sql). Fictional demonstration records are in [sql/02_sample_data.sql](sql/02_sample_data.sql). The schema script drops and recreates its objects, so it must only be run when a reset is intended.

## 4. Application and PostgreSQL Connectivity

The application uses **FastAPI** for HTTP routes, **Jinja2** for server-rendered HTML templates, **psycopg2** for PostgreSQL, and a small connection pool in `db.py`. The browser submits a form to a FastAPI route; the route calls a parameterized query or stored procedure through the database helper; PostgreSQL applies constraints, triggers, and procedures; the route then redirects and displays a one-time result message.

The app reads connection values from `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD`. The default password and session secret in the source are for local demonstration only. Set environment variables before distributing or presenting the project, and do not include real credentials in the ZIP. The normal local launch command is `uvicorn main:app --reload`; setup details are in [README.md](README.md).

**Wireframes and screenshots to insert:**

1. Login page and role selection.
2. Student dashboard, complaint form/list, and gate history.
3. Staff work queue and work history.
4. Warden dashboard, rooms, student detail/allocation, complaints, entries, staff, and reports.

Use screenshots of the running application for final UI evidence. Label each figure with its screen name and the user role.

## 5. Application Navigation and SQL Functionality

The route catalog below summarizes the database work performed by each screen. SQL statements and parameter bindings are maintained in `routers/` and `db.py`; use these source files when adding exact query excerpts/screenshots to the final report.

| Role / screen | Route | Database operations and purpose |
|---|---|---|
| Login / logout | `GET/POST /login`, `GET /logout` | Selects a matching student or staff record by ID; stores the demo role and identity in the session; logout clears the session. |
| Student dashboard | `GET /student` | Reads the student profile, guardians, current allocation/room/hostel, and complaint counts. |
| Student complaint form | `GET /student/complaints/new`, `POST /student/complaints` | Reads the active room; inserts a complaint with bound parameters; database trigger verifies the student-room relationship. |
| Student complaints | `GET /student/complaints` | Reads complaint history and assigned staff. Rating calls `sp_rate_complaint`; reopening updates an eligible resolved complaint. |
| Student gate history | `GET /student/entries` | Reads the student's recent gate entries. Late-reason submission calls `sp_submit_late_reason`. |
| Staff dashboard | `GET /staff` | Reads staff/hostel details and assigned active complaints, ordered by priority. |
| Staff complaint update | `POST /staff/complaints/{id}/status` | Updates status only for work assigned to the signed-in staff member; trigger validates workflow. |
| Staff availability | `POST /staff/availability` | Updates the current staff member's availability. |
| Staff history | `GET /staff/history` | Reads completed work and `v_staff_performance`. |
| Warden dashboard | `GET /warden` | Reads hostel-scoped bed occupancy, complaint counts, and pending exemption count. |
| Warden rooms/settings | `GET/POST /warden/rooms`, `POST /warden/rooms/{id}/status`, `POST /warden/hostel` | Reads `v_room_occupancy`; inserts rooms; updates maintenance status and hostel curfew/contact details. |
| Warden student list/detail | `GET /warden/students`, `GET /warden/students/{id}` | Reads students in scope, allocation history, guardians, and available rooms; supports search/status filters. |
| Warden student records | `POST /warden/students`, `POST /warden/students/{id}/update`, `POST /warden/students/{id}/guardian` | Calls `sp_register_student`; updates student contact details; inserts a guardian subject to database rules. |
| Warden allocations | `POST /warden/students/{id}/allocate`, `/sign-rules`, `/fee`, `/transfer`, `/checkout`, `/cancel` | Calls allocation, transfer, and checkout procedures; updates status/fees; preserves historical allocation rows. |
| Warden complaints | `GET /warden/complaints`, `POST /warden/complaints/{id}/assign` | Reads hostel-specific complaints and eligible staff; calls `sp_assign_complaint`; trigger checks assignment conditions. |
| Warden gate log/exemptions | `GET/POST /warden/entries`, `POST /warden/entries/{id}/review` | Reads hostel entries; inserts simulated gate events; trigger calculates lateness; calls `sp_review_exemption`. |
| Warden staff | `GET/POST /warden/staff`, `POST /warden/staff/{id}/availability` | Reads hostel staff and active workloads; inserts staff; updates availability. |
| Warden reports | `GET /warden/reports` | Aggregates floor occupancy, complaint resolution, staff performance, and late-entry outcomes from views and tables. |

### 5.1 CRUD coverage

| CRUD action | Examples |
|---|---|
| Create | Register student/guardian, create room, add staff, create allocation, submit complaint, record gate event. |
| Read | Dashboards, profiles, occupancy, complaint queues/history, gate history, staff history, reports. |
| Update | Student details, allocation status/fees, room maintenance status, complaint status/assignment/rating, availability, hostel settings, exemption decision. |
| Delete | No normal delete screen is provided. Historical/student-linked records are retained; foreign keys use restrictive deletion behavior. |

### 5.2 Representative SQL examples

**Parameterized profile lookup** (the exact query is in `routers/student.py`):

```sql
SELECT * FROM student WHERE student_id = %s;
```

**Hostel room occupancy** (the view calculates derived status rather than storing `Full`):

```sql
SELECT room_id, room_number, capacity, occupied, free_beds, effective_status
FROM v_room_occupancy
WHERE hostel_name = %s
ORDER BY floor_no, room_number;
```

**Multi-step room allocation** (called using `CALL` through the database helper):

```sql
CALL sp_allocate_room(%s, %s, %s, %s, %s);
```

**Assigned staff status update** (the route includes the assigned staff ID in the predicate):

```sql
UPDATE complaint
SET status = %s
WHERE complaint_id = %s AND assigned_staff_id = %s;
```

Include additional query excerpts or screenshots from each route family in the final report if the instructor expects every statement verbatim. This catalog is a navigation and purpose index, not a substitute for the source SQL.

## 6. Testing and Demonstration Evidence

Complete this table with results observed on the team's machine. Do not mark a case Pass until it has been run against the submitted database and app.

| Test | Expected result | Result / evidence |
|---|---|---|
| Run schema then sample data on a clean PostgreSQL database. | Tables, procedures, triggers, views, and fictional sample records load. | [Record result and screenshot/log] |
| Login with existing student/staff IDs; try an unknown ID. | Known ID opens its role dashboard; unknown ID shows an error. | [Record result] |
| Attempt a gender-mismatched, full-room, or maintenance-room allocation. | Database rejects allocation and the app reports the error. | [Record result] |
| Add a third guardian. | Trigger rejects the insert. | [Record result] |
| Submit a complaint for a non-active room. | Trigger rejects the complaint. | [Record result] |
| Assign a complaint to the wrong trade, unavailable staff, or another hostel's staff. | Trigger rejects assignment. | [Record result] |
| Attempt an illegal complaint status transition. | Trigger rejects the transition. | [Record result] |
| Record an inbound event after curfew and submit/review its exemption. | Trigger flags the event; procedure records the decision and reviewer. | [Record result] |
| Transfer and check out a student. | Previous allocation remains in history and current status changes correctly. | [Record result] |
| Verify role/hostel boundaries on screens. | Users see only permitted pages and wardens operate on their own hostel. | [Record result] |

Attach screenshots showing both successful workflows and representative rule violations. The 2-3-minute demonstration video should show a concise end-to-end flow: login, student complaint submission, staff progress/resolution, student rating/closure, and a warden operation such as allocation or exemption review.

## 7. Team Contributions

Replace the suggested division below with the actual work completed by each member. Each member should be able to explain their own contribution during the presentation.

| Member | Planned responsibility | Actual contribution and evidence |
|---|---|---|
| Mustafa | ERD/schema diagrams; data modeling and database report sections. | [Complete] |
| Arham | Application implementation; page-by-page SQL documentation. | [Complete] |
| Ismail | Interview/business rules/wireframes; demo video and testing. | [Complete] |

## 8. Limitations and Future Work

- The demonstration login checks an existing ID and is not secure authentication or UMS single sign-on.
- Gate events are entered by a warden in the demo instead of arriving from a physical gate device.
- Student identity and contact data in the sample-data script is fictional; production use would require privacy, access-control, backup, and retention policies.
- Before deployment, configure a strong session secret and database credentials through environment variables and add production-grade authentication, HTTPS, and operational logging.

## 9. Submission Checklist

- [ ] Final report includes the Milestone 1 interview/competitor findings, ERD, relational schema, 3NF justification, wireframes, and actual screenshots.
- [ ] Interview proof video is included and its link/file opens correctly.
- [ ] `sql/01_schema.sql` and `sql/02_sample_data.sql` are included and tested in the intended order.
- [ ] Application source, templates, static files, and `requirements.txt` are included in one ZIP; no secrets or virtual environment are included.
- [ ] The 2-3-minute user-flow demonstration video is included.
- [ ] Team contributions and test evidence are complete.
- [ ] Clean installation is tested using the instructions in `README.md`.