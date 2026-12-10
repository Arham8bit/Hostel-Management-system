# Hostel Management System (CS 341)

## Setup:
1. Create the database and run `01_schema.sql` then `02_sample_data.sql` (see /sql).
2. `pip install -r requirements.txt`.
3. Set your PostgreSQL password: edit `DB_CONFIG` in `db.py`, or set env var `DB_PASSWORD`.
4. `uvicorn main:app --reload`  ->  open http://127.0.0.1:8000
