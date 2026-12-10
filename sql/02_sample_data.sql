-- ============================================================
-- File 02: sample data (run AFTER 01_schema.sql)
-- All names/CNICs/phones are fictional.
-- ============================================================

-- Hostels
INSERT INTO hostel(hostel_name, gender_type, location, total_floors, curfew_time, contact_phone) VALUES
('Girls Hostel', 'Female', 'IBA Main Campus, Karachi',   3, '23:00', '021-111111'),
('Boys Hostel',  'Male',   'IBA City Campus, Karachi',   4, '23:00', '021-222222');

-- Rooms (hostel 1 = Girls, hostel 2 = Boys)
INSERT INTO room(hostel_id, room_number, floor_no, capacity, room_type, room_status) VALUES
(1,'G-101',1,2,'Double','Available'),
(1,'G-102',1,3,'Triple','Available'),
(1,'G-201',2,1,'Single','Available'),
(1,'G-202',2,2,'Double','Under Maintenance'),
(2,'B-101',1,2,'Double','Available'),
(2,'B-102',1,3,'Triple','Available'),
(2,'B-201',2,1,'Single','Available'),
(2,'B-301',3,2,'Double','Available');

-- Staff (1 warden + trades per hostel)
INSERT INTO staff(hostel_id, full_name, cnic, phone, staff_category, employment_type, agency_ref, availability_status, joined_on) VALUES
(1,'Rizwan Bukhari',  '4210100000001','03001110001','Warden',     'IBA Payroll', NULL,     'Available','2018-03-01'),
(1,'Ghulam Rasool',   '4210100000002','03001110002','Plumber',    'OPL',         'OPL-101','Available','2021-06-15'),
(1,'Imran Ali',       '4210100000003','03001110003','Electrician','OPL',         'OPL-102','Available','2020-01-10'),
(1,'Naseem Bibi',     '4210100000004','03001110004','Janitorial', 'OPL',         'OPL-103','Available','2022-09-01'),
(2,'Tariq Mehmood',   '4210100000005','03001110005','Warden',     'IBA Payroll', NULL,     'Available','2016-08-01'),
(2,'Salman Khan',     '4210100000006','03001110006','Plumber',    'OPL',         'OPL-201','Available','2021-02-20'),
(2,'Bilal Ahmed',     '4210100000007','03001110007','Carpenter',  'IBA Payroll', NULL,     'Available','2019-11-05'),
(2,'Kamran Shah',     '4210100000008','03001110008','Electrician','OPL',         'OPL-202','On Leave', '2023-01-12');

-- Students + first guardian (through the registration procedure)
CALL sp_register_student(30001,'Ayesha Khan',   '4210111111111','2005-04-12','Female','03111000001','ayesha@khi.iba.edu.pk','House 12, Gulshan, Karachi','B+','None',
                         'Imtiaz Khan','Father','4210122222201','03211000001','imtiaz.khan@mail.com');
CALL sp_register_student(30002,'Fatima Siddiqui','4210111111112','2004-09-30','Female','03111000002','fatima@khi.iba.edu.pk','Flat 5, DHA Phase 6, Karachi','O+','Asthma inhaler',
                         'Sadia Siddiqui','Mother','4210122222202','03211000002','sadia.s@mail.com');
CALL sp_register_student(30003,'Hira Malik',    '4210111111113','2005-01-20','Female','03111000003','hira@khi.iba.edu.pk','Street 4, Hyderabad','A+','None',
                         'Malik Aslam','Father','4210122222203','03211000003','aslam.malik@mail.com');
CALL sp_register_student(30004,'Zara Hussain',  '4210111111114','2004-12-02','Female','03111000004','zara@khi.iba.edu.pk','Block 7, Clifton, Karachi','AB+','None',
                         'Nadia Hussain','Mother','4210122222204','03211000004','nadia.h@mail.com');
CALL sp_register_student(31001,'Ali Raza',      '4210111111121','2004-06-15','Male','03111000011','ali@khi.iba.edu.pk','Sector 11-A, North Karachi','O-','None',
                         'Raza Ahmed','Father','4210122222211','03211000011','raza.ahmed@mail.com');
CALL sp_register_student(31002,'Hamza Sheikh',  '4210111111122','2005-02-08','Male','03111000012','hamza@khi.iba.edu.pk','Model Colony, Karachi','A-','Peanut allergy',
                         'Sheikh Farooq','Father','4210122222212','03211000012','farooq.s@mail.com');
CALL sp_register_student(31003,'Usman Tariq',   '4210111111123','2004-11-25','Male','03111000013','usman@khi.iba.edu.pk','Satellite Town, Quetta','B-','None',
                         'Tariq Jan','Father','4210122222213','03211000013','tariq.jan@mail.com');
CALL sp_register_student(31004,'Danish Qureshi','4210111111124','2005-07-19','Male','03111000014','danish@khi.iba.edu.pk','Johar Town, Lahore','A+','None',
                         'Amna Qureshi','Mother','4210122222214','03211000014','amna.q@mail.com');

-- Second guardian for one student
INSERT INTO guardian(student_id, full_name, relationship, cnic, phone, email, is_primary)
VALUES (30001,'Rukhsana Khan','Mother','4210122222299','03211000099','rukhsana.k@mail.com', FALSE);

-- Allocations (rules signed = Active; unsigned = Pending)
CALL sp_allocate_room(30001, 1, '2026-27', TRUE,  'Paid');      -- G-101
CALL sp_allocate_room(30002, 1, '2026-27', TRUE,  'Paid');      -- G-101 (now full)
CALL sp_allocate_room(30003, 2, '2026-27', TRUE,  'Pending');   -- G-102
CALL sp_allocate_room(30004, 3, '2026-27', FALSE, 'Pending');   -- G-201, rules not signed yet -> Pending
CALL sp_allocate_room(31001, 5, '2026-27', TRUE,  'Paid');      -- B-101
CALL sp_allocate_room(31002, 5, '2026-27', TRUE,  'Waived');    -- B-101 (now full)
CALL sp_allocate_room(31003, 6, '2026-27', TRUE,  'Paid');      -- B-102
-- 31004 Danish: applicant, no room yet

-- Complaints (student_id, room_id must match an ACTIVE allocation)
INSERT INTO complaint(student_id, room_id, category, description, priority) VALUES
(30001, 1, 'Plumbing',   'Bathroom tap is leaking continuously', 'High'),
(30002, 1, 'Electrical', 'Ceiling fan makes noise and sometimes stops', 'Medium'),
(30003, 2, 'Cleaning',   'Room needs deep cleaning after maintenance work', 'Low'),
(31001, 5, 'Carpentry',  'Study table drawer is broken', 'Medium'),
(31003, 6, 'Plumbing',   'Low water pressure in washroom', 'High');

-- Assign + progress some complaints (trigger validates staff category/availability/hostel)
CALL sp_assign_complaint(1, 2);       -- plumber Ghulam Rasool
CALL sp_assign_complaint(2, 3);       -- electrician Imran Ali
CALL sp_assign_complaint(4, 7);       -- carpenter Bilal Ahmed
UPDATE complaint SET status = 'In Progress' WHERE complaint_id IN (1,2,4);
UPDATE complaint SET status = 'Resolved'    WHERE complaint_id IN (1,4);
CALL sp_rate_complaint(1, 30001, 5, 'Fixed the same day, thank you');
-- complaint 2 stays In Progress, 3 and 5 stay Submitted

-- Gate events (is_late is set by the trigger from the hostel curfew)
INSERT INTO entry_log(student_id, hostel_id, gate_name, direction, event_time) VALUES
(30001, 1, 'Girls Main Gate', 'OUT', '2026-12-01 09:00'),
(30001, 1, 'Girls Main Gate', 'IN',  '2026-12-01 20:30'),   -- on time
(30002, 1, 'Girls Main Gate', 'IN',  '2026-12-01 23:40'),   -- LATE
(30003, 1, 'Girls Main Gate', 'IN',  '2026-12-02 23:15'),   -- LATE
(31001, 2, 'Boys Main Gate',  'IN',  '2026-12-02 22:10'),   -- on time
(31002, 2, 'Boys Main Gate',  'IN',  '2026-12-03 00:25');   -- LATE (after midnight)

-- Exemption flow: student gives reason, warden decides
CALL sp_submit_late_reason(3, 30002, 'Stuck in traffic after a society event', 'email-guardian-2026-12-02-sadia');
CALL sp_submit_late_reason(4, 30003, 'Bus breakdown on the way back',         'email-guardian-2026-12-03-aslam');
CALL sp_review_exemption(3, 1, 'Approved');   -- warden of Girls Hostel
-- log 4 stays Pending, log 6 stays unexcused

-- Back-date complaint timestamps so reports show realistic resolution times
UPDATE complaint SET submitted_at = now() - interval '3 days',
                     assigned_at  = now() - interval '2 days 20 hours',
                     resolved_at  = now() - interval '2 days 2 hours' WHERE complaint_id = 1;
UPDATE complaint SET submitted_at = now() - interval '2 days',
                     assigned_at  = now() - interval '1 day 22 hours',
                     resolved_at  = now() - interval '1 day 6 hours'  WHERE complaint_id = 4;
UPDATE complaint SET submitted_at = now() - interval '1 day',
                     assigned_at  = now() - interval '20 hours'       WHERE complaint_id = 2;
