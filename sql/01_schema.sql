-- ============================================================
-- CS 341 Database Systems - Hostel Management System (HMS)
-- File 01: schema, constraints, triggers, procedures, views
-- Target: PostgreSQL 14+
-- Run:    psql -U postgres -d hostel_db -f 01_schema.sql
-- ============================================================

DROP VIEW  IF EXISTS v_room_occupancy, v_staff_performance, v_pending_exemptions, v_complaint_resolution CASCADE;
DROP TABLE IF EXISTS entry_log, complaint, allocation, staff, room, hostel, guardian, student CASCADE;

-- ------------------------------------------------------------
-- 1. TABLES
-- ------------------------------------------------------------

CREATE TABLE student (
    student_id     INT PRIMARY KEY,                       -- ERP number
    full_name      VARCHAR(100) NOT NULL,
    cnic           CHAR(13)     NOT NULL UNIQUE CHECK (cnic ~ '^[0-9]{13}$'),
    date_of_birth  DATE         NOT NULL CHECK (date_of_birth < CURRENT_DATE),
    gender         VARCHAR(6)   NOT NULL CHECK (gender IN ('Male','Female')),
    phone          VARCHAR(15)  NOT NULL,
    email          VARCHAR(100) NOT NULL UNIQUE,
    home_address   TEXT         NOT NULL,
    blood_group    VARCHAR(3)   NOT NULL CHECK (blood_group IN ('A+','A-','B+','B-','AB+','AB-','O+','O-')),
    medical_notes  TEXT,
    photo_path     VARCHAR(255),
    registered_on  DATE         NOT NULL DEFAULT CURRENT_DATE,
    status         VARCHAR(10)  NOT NULL DEFAULT 'Applicant'
                   CHECK (status IN ('Applicant','Resident','Left'))   -- no hard deletes (BR5)
);

CREATE TABLE guardian (
    guardian_id   SERIAL PRIMARY KEY,
    student_id    INT          NOT NULL REFERENCES student(student_id) ON DELETE RESTRICT,
    full_name     VARCHAR(100) NOT NULL,
    relationship  VARCHAR(30)  NOT NULL,
    cnic          CHAR(13)     NOT NULL CHECK (cnic ~ '^[0-9]{13}$'),
    phone         VARCHAR(15)  NOT NULL,
    email         VARCHAR(100),
    is_primary    BOOLEAN      NOT NULL DEFAULT FALSE,
    UNIQUE (student_id, cnic)
);
-- Only one primary guardian per student
CREATE UNIQUE INDEX uq_one_primary_guardian ON guardian(student_id) WHERE is_primary;

CREATE TABLE hostel (
    hostel_id      SERIAL PRIMARY KEY,
    hostel_name    VARCHAR(60)  NOT NULL UNIQUE,
    gender_type    VARCHAR(6)   NOT NULL CHECK (gender_type IN ('Male','Female')),
    location       VARCHAR(150) NOT NULL,
    total_floors   INT          NOT NULL CHECK (total_floors > 0),
    curfew_time    TIME         NOT NULL DEFAULT '23:00',
    contact_phone  VARCHAR(15)
);

CREATE TABLE room (
    room_id      SERIAL PRIMARY KEY,
    hostel_id    INT         NOT NULL REFERENCES hostel(hostel_id) ON DELETE RESTRICT,
    room_number  VARCHAR(10) NOT NULL,
    floor_no     INT         NOT NULL CHECK (floor_no >= 0),
    capacity     INT         NOT NULL CHECK (capacity > 0),
    room_type    VARCHAR(20) NOT NULL CHECK (room_type IN ('Single','Double','Triple')),
    -- 'Full' is NOT stored: it is derived from capacity vs active allocations (see v_room_occupancy)
    room_status  VARCHAR(20) NOT NULL DEFAULT 'Available'
                 CHECK (room_status IN ('Available','Under Maintenance')),
    UNIQUE (hostel_id, room_number)
);

CREATE TABLE staff (
    staff_id            SERIAL PRIMARY KEY,
    hostel_id           INT         NOT NULL REFERENCES hostel(hostel_id) ON DELETE RESTRICT,
    full_name           VARCHAR(100) NOT NULL,
    cnic                CHAR(13)    NOT NULL UNIQUE CHECK (cnic ~ '^[0-9]{13}$'),
    phone               VARCHAR(15) NOT NULL,
    staff_category      VARCHAR(20) NOT NULL
                        CHECK (staff_category IN ('Warden','General','Plumber','Electrician','Carpenter','Mason','Janitorial')),
    employment_type     VARCHAR(20) NOT NULL CHECK (employment_type IN ('IBA Payroll','OPL')),
    agency_ref          VARCHAR(30),
    availability_status VARCHAR(15) NOT NULL DEFAULT 'Available'
                        CHECK (availability_status IN ('Available','Busy','On Leave')),
    joined_on           DATE,
    CHECK (employment_type = 'OPL' OR agency_ref IS NULL)
);

-- One row per allocation. A room transfer closes the old row ('Transferred')
-- and creates a new row, so room history is never lost (BR5).
CREATE TABLE allocation (
    allocation_id     SERIAL PRIMARY KEY,
    student_id        INT         NOT NULL REFERENCES student(student_id) ON DELETE RESTRICT,
    room_id           INT         NOT NULL REFERENCES room(room_id)       ON DELETE RESTRICT,
    academic_year     VARCHAR(9)  NOT NULL CHECK (academic_year ~ '^[0-9]{4}-[0-9]{2}$'),
    allocation_date   DATE        NOT NULL DEFAULT CURRENT_DATE,
    check_in_date     DATE,
    check_out_date    DATE,
    allocation_status VARCHAR(20) NOT NULL DEFAULT 'Pending'
                      CHECK (allocation_status IN ('Pending','Active','Transferred','Completed','Cancelled')),
    rules_signed      BOOLEAN     NOT NULL DEFAULT FALSE,
    fee_status        VARCHAR(10) NOT NULL DEFAULT 'Pending' CHECK (fee_status IN ('Paid','Pending','Waived')),
    CHECK (check_out_date IS NULL OR check_in_date IS NULL OR check_out_date >= check_in_date),
    CHECK (allocation_status <> 'Active' OR rules_signed)             -- BR4
);
-- A student can have only ONE open (Pending/Active) allocation at a time (BR11)
CREATE UNIQUE INDEX uq_one_open_allocation ON allocation(student_id)
    WHERE allocation_status IN ('Pending','Active');

CREATE TABLE complaint (
    complaint_id        SERIAL PRIMARY KEY,
    student_id          INT         NOT NULL REFERENCES student(student_id) ON DELETE RESTRICT,
    room_id             INT         NOT NULL REFERENCES room(room_id)       ON DELETE RESTRICT,
    assigned_staff_id   INT         REFERENCES staff(staff_id) ON DELETE RESTRICT,
    category            VARCHAR(20) NOT NULL
                        CHECK (category IN ('Carpentry','Plumbing','Electrical','Masonry','Cleaning','Other')),
    description         TEXT        NOT NULL,
    priority            VARCHAR(10) NOT NULL DEFAULT 'Medium' CHECK (priority IN ('Low','Medium','High')),
    status              VARCHAR(15) NOT NULL DEFAULT 'Submitted'
                        CHECK (status IN ('Submitted','Assigned','In Progress','Resolved','Closed','Reopened')),
    submitted_at        TIMESTAMP   NOT NULL DEFAULT now(),
    assigned_at         TIMESTAMP,
    resolved_at         TIMESTAMP,
    student_confirmed   BOOLEAN     NOT NULL DEFAULT FALSE,
    satisfaction_rating INT         CHECK (satisfaction_rating BETWEEN 1 AND 5),
    feedback_comment    TEXT,
    CHECK (assigned_at IS NULL OR assigned_at >= submitted_at),
    CHECK (resolved_at IS NULL OR assigned_at IS NULL OR resolved_at >= assigned_at)
);

CREATE TABLE entry_log (
    log_id              SERIAL PRIMARY KEY,
    student_id          INT         NOT NULL REFERENCES student(student_id) ON DELETE RESTRICT,
    hostel_id           INT         NOT NULL REFERENCES hostel(hostel_id)   ON DELETE RESTRICT,
    gate_name           VARCHAR(30) NOT NULL,
    direction           VARCHAR(3)  NOT NULL CHECK (direction IN ('IN','OUT')),
    event_time          TIMESTAMP   NOT NULL DEFAULT now(),
    is_late             BOOLEAN     NOT NULL DEFAULT FALSE,       -- set by trigger
    late_reason         TEXT,
    exemption_status    VARCHAR(10) NOT NULL DEFAULT 'None'
                        CHECK (exemption_status IN ('None','Pending','Approved','Rejected')),
    exemption_proof_ref VARCHAR(100),                             -- reference to guardian's email
    reviewed_by         INT         REFERENCES staff(staff_id),   -- warden who decided
    reviewed_at         TIMESTAMP,
    CHECK (exemption_status NOT IN ('Approved','Rejected') OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);

-- Indexes for common lookups
CREATE INDEX idx_room_hostel        ON room(hostel_id);
CREATE INDEX idx_alloc_room_status  ON allocation(room_id, allocation_status);
CREATE INDEX idx_complaint_student  ON complaint(student_id);
CREATE INDEX idx_complaint_staff    ON complaint(assigned_staff_id);
CREATE INDEX idx_complaint_status   ON complaint(status);
CREATE INDEX idx_entry_student_time ON entry_log(student_id, event_time);

-- ------------------------------------------------------------
-- 2. TRIGGERS (business rules a CHECK/FK cannot express)
-- ------------------------------------------------------------

-- T1: guardian limit (BR2) - at most 2 guardians per student
CREATE OR REPLACE FUNCTION fn_guardian_limit() RETURNS TRIGGER AS $$
BEGIN
    IF (SELECT COUNT(*) FROM guardian WHERE student_id = NEW.student_id) >= 2 THEN
        RAISE EXCEPTION 'A student can have at most 2 guardians (student %)', NEW.student_id;
    END IF;
    RETURN NEW;
END; $$ LANGUAGE plpgsql;

CREATE TRIGGER trg_guardian_limit
BEFORE INSERT ON guardian
FOR EACH ROW EXECUTE FUNCTION fn_guardian_limit();

-- T2: allocation validation (BR8 gender match, BR9 capacity, BR10 maintenance)
CREATE OR REPLACE FUNCTION fn_check_allocation() RETURNS TRIGGER AS $$
DECLARE
    v_student_gender VARCHAR(6);
    v_hostel_gender  VARCHAR(6);
    v_capacity       INT;
    v_room_status    VARCHAR(20);
    v_occupied       INT;
BEGIN
    IF NEW.allocation_status NOT IN ('Pending','Active') THEN
        RETURN NEW;                              -- closed rows need no checks
    END IF;

    SELECT gender INTO v_student_gender FROM student WHERE student_id = NEW.student_id;

    -- lock the room row so two allocations cannot both take the last bed
    SELECT h.gender_type, r.capacity, r.room_status
      INTO v_hostel_gender, v_capacity, v_room_status
      FROM room r JOIN hostel h ON h.hostel_id = r.hostel_id
     WHERE r.room_id = NEW.room_id
       FOR UPDATE OF r;

    IF v_student_gender <> v_hostel_gender THEN
        RAISE EXCEPTION 'Gender mismatch: % student cannot live in a % hostel', v_student_gender, v_hostel_gender;
    END IF;
    IF v_room_status = 'Under Maintenance' THEN
        RAISE EXCEPTION 'Room % is under maintenance and cannot be allocated', NEW.room_id;
    END IF;

    SELECT COUNT(*) INTO v_occupied
      FROM allocation
     WHERE room_id = NEW.room_id
       AND allocation_status IN ('Pending','Active')
       AND allocation_id <> COALESCE(NEW.allocation_id, -1);

    IF v_occupied >= v_capacity THEN
        RAISE EXCEPTION 'Room % is full (capacity %)', NEW.room_id, v_capacity;
    END IF;
    RETURN NEW;
END; $$ LANGUAGE plpgsql;

CREATE TRIGGER trg_check_allocation
BEFORE INSERT OR UPDATE ON allocation
FOR EACH ROW EXECUTE FUNCTION fn_check_allocation();

-- T3: complaint insert validation (BR19) - only for the student's own active room
CREATE OR REPLACE FUNCTION fn_complaint_insert() RETURNS TRIGGER AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM allocation
                    WHERE student_id = NEW.student_id
                      AND room_id = NEW.room_id
                      AND allocation_status = 'Active') THEN
        RAISE EXCEPTION 'Student % has no active allocation in room %', NEW.student_id, NEW.room_id;
    END IF;
    -- a new complaint always starts clean
    NEW.status := 'Submitted';
    NEW.assigned_staff_id := NULL;
    NEW.assigned_at := NULL;
    NEW.resolved_at := NULL;
    RETURN NEW;
END; $$ LANGUAGE plpgsql;

CREATE TRIGGER trg_complaint_insert
BEFORE INSERT ON complaint
FOR EACH ROW EXECUTE FUNCTION fn_complaint_insert();

-- T4: complaint update (BR21 staff match, BR22 life cycle, BR23 timestamps)
CREATE OR REPLACE FUNCTION fn_complaint_update() RETURNS TRIGGER AS $$
DECLARE
    v_cat        VARCHAR(20);
    v_avail      VARCHAR(15);
    v_staff_host INT;
    v_room_host  INT;
    v_needed     VARCHAR(20);
BEGIN
    -- (a) a staff member was newly assigned
    IF NEW.assigned_staff_id IS NOT NULL
       AND NEW.assigned_staff_id IS DISTINCT FROM OLD.assigned_staff_id THEN

        SELECT staff_category, availability_status, hostel_id
          INTO v_cat, v_avail, v_staff_host
          FROM staff WHERE staff_id = NEW.assigned_staff_id;
        SELECT hostel_id INTO v_room_host FROM room WHERE room_id = NEW.room_id;

        v_needed := CASE NEW.category
                        WHEN 'Plumbing'   THEN 'Plumber'
                        WHEN 'Electrical' THEN 'Electrician'
                        WHEN 'Carpentry'  THEN 'Carpenter'
                        WHEN 'Masonry'    THEN 'Mason'
                        WHEN 'Cleaning'   THEN 'Janitorial'
                        ELSE 'General' END;

        IF v_cat <> v_needed THEN
            RAISE EXCEPTION '% complaint needs a % but staff % is a %', NEW.category, v_needed, NEW.assigned_staff_id, v_cat;
        END IF;
        IF v_avail <> 'Available' THEN
            RAISE EXCEPTION 'Staff % is not available (%)', NEW.assigned_staff_id, v_avail;
        END IF;
        IF v_staff_host <> v_room_host THEN
            RAISE EXCEPTION 'Staff % belongs to a different hostel than room %', NEW.assigned_staff_id, NEW.room_id;
        END IF;

        NEW.assigned_at := now();
        IF NEW.status = OLD.status THEN
            NEW.status := 'Assigned';
        END IF;

        -- free the previous staff member if the complaint was re-assigned
        IF OLD.assigned_staff_id IS NOT NULL THEN
            UPDATE staff SET availability_status = 'Available'
             WHERE staff_id = OLD.assigned_staff_id AND availability_status = 'Busy';
        END IF;
        UPDATE staff SET availability_status = 'Busy' WHERE staff_id = NEW.assigned_staff_id;
    END IF;

    -- (b) status life cycle
    IF NEW.status <> OLD.status THEN
        IF (OLD.status, NEW.status) NOT IN (
              ('Submitted','Assigned'), ('Assigned','In Progress'), ('In Progress','Resolved'),
              ('Resolved','Closed'),    ('Resolved','Reopened'),
              ('Reopened','Assigned'),  ('Reopened','In Progress')) THEN
            RAISE EXCEPTION 'Illegal status change: % -> %', OLD.status, NEW.status;
        END IF;
        IF NEW.status IN ('Assigned','In Progress') AND NEW.assigned_staff_id IS NULL THEN
            RAISE EXCEPTION 'Complaint must have an assigned staff member before it is %', NEW.status;
        END IF;
        IF NEW.status = 'Resolved' THEN
            NEW.resolved_at := now();
            IF NEW.assigned_staff_id IS NOT NULL THEN
                UPDATE staff SET availability_status = 'Available'
                 WHERE staff_id = NEW.assigned_staff_id AND availability_status = 'Busy';
            END IF;
        END IF;
        IF NEW.status = 'Reopened' THEN
            NEW.resolved_at := NULL;
            NEW.student_confirmed := FALSE;
        END IF;
    END IF;

    -- (c) rating only after resolution
    IF NEW.satisfaction_rating IS NOT NULL AND NEW.status NOT IN ('Resolved','Closed') THEN
        RAISE EXCEPTION 'A rating can only be given after the complaint is resolved';
    END IF;
    RETURN NEW;
END; $$ LANGUAGE plpgsql;

CREATE TRIGGER trg_complaint_update
BEFORE UPDATE ON complaint
FOR EACH ROW EXECUTE FUNCTION fn_complaint_update();

-- T5: flag late entries automatically (BR14). Curfew is read from the hostel row.
CREATE OR REPLACE FUNCTION fn_entry_late() RETURNS TRIGGER AS $$
DECLARE
    v_curfew TIME;
BEGIN
    SELECT curfew_time INTO v_curfew FROM hostel WHERE hostel_id = NEW.hostel_id;
    IF NEW.direction = 'IN'
       AND (NEW.event_time::time > v_curfew OR NEW.event_time::time < TIME '05:00') THEN
        NEW.is_late := TRUE;
    ELSE
        NEW.is_late := FALSE;
    END IF;
    NEW.exemption_status := 'None';              -- always starts with no exemption
    RETURN NEW;
END; $$ LANGUAGE plpgsql;

CREATE TRIGGER trg_entry_late
BEFORE INSERT ON entry_log
FOR EACH ROW EXECUTE FUNCTION fn_entry_late();

-- ------------------------------------------------------------
-- 3. STORED PROCEDURES (multi-step operations done as one transaction)
-- ------------------------------------------------------------

-- P1: register a student together with the first guardian (BR1, BR2)
CREATE OR REPLACE PROCEDURE sp_register_student(
    p_student_id INT, p_full_name VARCHAR, p_cnic CHAR, p_dob DATE, p_gender VARCHAR,
    p_phone VARCHAR, p_email VARCHAR, p_address TEXT, p_blood VARCHAR, p_medical TEXT,
    p_g_name VARCHAR, p_g_relation VARCHAR, p_g_cnic CHAR, p_g_phone VARCHAR, p_g_email VARCHAR)
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO student(student_id, full_name, cnic, date_of_birth, gender, phone, email,
                        home_address, blood_group, medical_notes)
    VALUES (p_student_id, p_full_name, p_cnic, p_dob, p_gender, p_phone, p_email,
            p_address, p_blood, p_medical);

    INSERT INTO guardian(student_id, full_name, relationship, cnic, phone, email, is_primary)
    VALUES (p_student_id, p_g_name, p_g_relation, p_g_cnic, p_g_phone, p_g_email, TRUE);
END; $$;

-- P2: allocate a room. Active only if hostel rules are signed (BR4), else Pending.
CREATE OR REPLACE PROCEDURE sp_allocate_room(
    p_student_id INT, p_room_id INT, p_academic_year VARCHAR,
    p_rules_signed BOOLEAN, p_fee_status VARCHAR)
LANGUAGE plpgsql AS $$
DECLARE
    v_status VARCHAR(20);
BEGIN
    v_status := CASE WHEN p_rules_signed THEN 'Active' ELSE 'Pending' END;

    INSERT INTO allocation(student_id, room_id, academic_year, check_in_date,
                           allocation_status, rules_signed, fee_status)
    VALUES (p_student_id, p_room_id, p_academic_year,
            CASE WHEN p_rules_signed THEN CURRENT_DATE END,
            v_status, p_rules_signed, p_fee_status);

    IF p_rules_signed THEN
        UPDATE student SET status = 'Resident' WHERE student_id = p_student_id;
    END IF;
END; $$;

-- P3: transfer to another room inside the year (BR11). Old row is kept as history.
CREATE OR REPLACE PROCEDURE sp_transfer_room(p_student_id INT, p_new_room_id INT)
LANGUAGE plpgsql AS $$
DECLARE
    v_old allocation%ROWTYPE;
BEGIN
    SELECT * INTO v_old FROM allocation
     WHERE student_id = p_student_id AND allocation_status = 'Active'
       FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Student % has no active allocation to transfer', p_student_id;
    END IF;
    IF v_old.room_id = p_new_room_id THEN
        RAISE EXCEPTION 'Student is already in room %', p_new_room_id;
    END IF;

    UPDATE allocation SET allocation_status = 'Transferred', check_out_date = CURRENT_DATE
     WHERE allocation_id = v_old.allocation_id;

    INSERT INTO allocation(student_id, room_id, academic_year, check_in_date,
                           allocation_status, rules_signed, fee_status)
    VALUES (p_student_id, p_new_room_id, v_old.academic_year, CURRENT_DATE,
            'Active', TRUE, v_old.fee_status);
END; $$;

-- P4: check a student out (BR5 - closed, never deleted)
CREATE OR REPLACE PROCEDURE sp_checkout_student(p_student_id INT)
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE allocation SET allocation_status = 'Completed', check_out_date = CURRENT_DATE
     WHERE student_id = p_student_id AND allocation_status = 'Active';
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Student % has no active allocation', p_student_id;
    END IF;
    UPDATE student SET status = 'Left' WHERE student_id = p_student_id;
END; $$;

-- P5: management assigns a complaint (validation is done by trg_complaint_update)
CREATE OR REPLACE PROCEDURE sp_assign_complaint(p_complaint_id INT, p_staff_id INT)
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE complaint SET assigned_staff_id = p_staff_id WHERE complaint_id = p_complaint_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Complaint % not found', p_complaint_id;
    END IF;
END; $$;

-- P6: student confirms a resolved complaint and rates it (BR24)
CREATE OR REPLACE PROCEDURE sp_rate_complaint(
    p_complaint_id INT, p_student_id INT, p_rating INT, p_feedback TEXT)
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE complaint
       SET student_confirmed = TRUE, satisfaction_rating = p_rating, feedback_comment = p_feedback,
           status = 'Closed'
     WHERE complaint_id = p_complaint_id AND student_id = p_student_id AND status = 'Resolved';
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Complaint % is not a resolved complaint of student %', p_complaint_id, p_student_id;
    END IF;
END; $$;

-- P7: student gives a reason + proof for a late entry (BR15)
CREATE OR REPLACE PROCEDURE sp_submit_late_reason(
    p_log_id INT, p_student_id INT, p_reason TEXT, p_proof_ref VARCHAR)
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE entry_log
       SET late_reason = p_reason, exemption_proof_ref = p_proof_ref, exemption_status = 'Pending'
     WHERE log_id = p_log_id AND student_id = p_student_id
       AND is_late AND exemption_status IN ('None','Rejected');
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Log % is not a late entry of student % that can take a reason', p_log_id, p_student_id;
    END IF;
END; $$;

-- P8: warden approves / rejects an exemption (BR16)
CREATE OR REPLACE PROCEDURE sp_review_exemption(p_log_id INT, p_staff_id INT, p_decision VARCHAR)
LANGUAGE plpgsql AS $$
BEGIN
    IF p_decision NOT IN ('Approved','Rejected') THEN
        RAISE EXCEPTION 'Decision must be Approved or Rejected';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM staff WHERE staff_id = p_staff_id AND staff_category = 'Warden') THEN
        RAISE EXCEPTION 'Only a warden can review exemptions';
    END IF;
    UPDATE entry_log
       SET exemption_status = p_decision, reviewed_by = p_staff_id, reviewed_at = now()
     WHERE log_id = p_log_id AND exemption_status = 'Pending';
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Log % has no pending exemption', p_log_id;
    END IF;
END; $$;

-- ------------------------------------------------------------
-- 4. VIEWS (reports, UC12)
-- ------------------------------------------------------------

-- Occupancy per room; 'Full' is derived here instead of being stored
CREATE VIEW v_room_occupancy AS
SELECT r.room_id, h.hostel_name, r.room_number, r.floor_no, r.room_type, r.capacity, r.room_status,
       COUNT(a.allocation_id)                        AS occupied,
       r.capacity - COUNT(a.allocation_id)           AS free_beds,
       CASE WHEN r.room_status = 'Under Maintenance' THEN 'Under Maintenance'
            WHEN COUNT(a.allocation_id) >= r.capacity THEN 'Full'
            ELSE 'Available' END                     AS effective_status
FROM room r
JOIN hostel h ON h.hostel_id = r.hostel_id
LEFT JOIN allocation a ON a.room_id = r.room_id AND a.allocation_status IN ('Pending','Active')
GROUP BY r.room_id, h.hostel_name, r.room_number, r.floor_no, r.room_type, r.capacity, r.room_status;

-- Staff performance: workload, resolution time, ratings
CREATE VIEW v_staff_performance AS
SELECT s.staff_id, s.full_name, s.staff_category, s.employment_type,
       COUNT(c.complaint_id)                                                    AS total_assigned,
       COUNT(*) FILTER (WHERE c.status IN ('Resolved','Closed'))                AS total_resolved,
       ROUND(AVG(EXTRACT(EPOCH FROM (c.resolved_at - c.assigned_at))/3600)::numeric, 1) AS avg_resolution_hours,
       ROUND(AVG(c.satisfaction_rating)::numeric, 2)                            AS avg_rating
FROM staff s
LEFT JOIN complaint c ON c.assigned_staff_id = s.staff_id
GROUP BY s.staff_id, s.full_name, s.staff_category, s.employment_type;

-- Late entries waiting for the warden's decision
CREATE VIEW v_pending_exemptions AS
SELECT e.log_id, e.student_id, st.full_name, h.hostel_name, e.event_time,
       e.late_reason, e.exemption_proof_ref
FROM entry_log e
JOIN student st ON st.student_id = e.student_id
JOIN hostel  h  ON h.hostel_id   = e.hostel_id
WHERE e.exemption_status = 'Pending';

-- Complaint list with how long each one took
CREATE VIEW v_complaint_resolution AS
SELECT c.complaint_id, st.full_name AS student, h.hostel_name, r.room_number, c.category, c.priority,
       c.status, sf.full_name AS assigned_to, c.submitted_at, c.assigned_at, c.resolved_at,
       ROUND(EXTRACT(EPOCH FROM (c.resolved_at - c.submitted_at))/3600, 1) AS hours_to_resolve,
       c.satisfaction_rating
FROM complaint c
JOIN student st ON st.student_id = c.student_id
JOIN room r     ON r.room_id     = c.room_id
JOIN hostel h   ON h.hostel_id   = r.hostel_id
LEFT JOIN staff sf ON sf.staff_id = c.assigned_staff_id;
