import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'storage.sqlite')


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()
    c = conn.cursor()
    c.executescript('''
        CREATE TABLE IF NOT EXISTS main_area (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            name TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS discipline (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            main_area_id INTEGER REFERENCES main_area(id),
            code TEXT NOT NULL,
            name TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS subdiscipline (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            discipline_id INTEGER REFERENCES discipline(id),
            code TEXT NOT NULL,
            name TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS academic_degree (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS campus (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            code TEXT,
            coherence REAL,
            relevance TEXT,
            relevance_b TEXT,
            relevance_e TEXT,
            relevance_m TEXT,
            relevance_d TEXT
        );
        CREATE TABLE IF NOT EXISTS professor (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            campus_id INTEGER REFERENCES campus(id),
            coherence REAL,
            relevance TEXT DEFAULT '[0,0,0,0]',
            relevance_b TEXT,
            relevance_e TEXT,
            relevance_m TEXT,
            relevance_d TEXT,
            enabled INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS professor_degree (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            professor_id INTEGER REFERENCES professor(id),
            academic_degree_id INTEGER REFERENCES academic_degree(id),
            description TEXT,
            main_area_id INTEGER REFERENCES main_area(id),
            discipline_id INTEGER REFERENCES discipline(id),
            subdiscipline_ids TEXT
        );
        CREATE TABLE IF NOT EXISTS academic_program (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            code TEXT,
            campus_id INTEGER REFERENCES campus(id),
            coherence REAL,
            relevance TEXT,
            relevance_b TEXT,
            relevance_e TEXT,
            relevance_m TEXT,
            relevance_d TEXT,
            enabled INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS subject (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT,
            nombre TEXT,
            main_area_id INTEGER REFERENCES main_area(id),
            discipline_id INTEGER REFERENCES discipline(id),
            subdiscipline_ids TEXT,
            academic_program_id INTEGER REFERENCES academic_program(id)
        );
        CREATE TABLE IF NOT EXISTS professor_subject (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            professor_id INTEGER REFERENCES professor(id),
            subject_id INTEGER REFERENCES subject(id),
            relevance TEXT,
            relevance_b TEXT,
            relevance_e TEXT,
            relevance_m TEXT,
            relevance_d TEXT,
            enabled INTEGER DEFAULT 1
        );
    ''')
    # Migrate: add relevance columns to academic_program if missing
    try:
        conn.execute("SELECT relevance_b FROM academic_program LIMIT 1")
    except Exception:
        for col in ['relevance_b', 'relevance_e', 'relevance_m', 'relevance_d']:
            conn.execute(f"ALTER TABLE academic_program ADD COLUMN {col} TEXT")
    conn.commit()
    conn.close()


# --- Helper to parse list:reference fields (web2py stores as "|1|2|3|") ---
def parse_id_list(val):
    """Parse a string like '|1|2|3|' or '[1,2,3]' or '1,2,3' into a list of ints."""
    if not val:
        return []
    val = str(val).strip()
    if val.startswith('|'):
        return [int(x) for x in val.strip('|').split('|') if x.strip()]
    if val.startswith('['):
        import json
        try:
            return [int(x) for x in json.loads(val)]
        except Exception:
            return []
    return [int(x) for x in val.split(',') if x.strip()]


def encode_id_list(ids):
    """Encode a list of ints as JSON string for storage."""
    import json
    return json.dumps(ids)
