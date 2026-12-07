
import os
import sqlite3
import shutil
from uuid import uuid4
from pathlib import Path

# Single source of truth for all CyberGuard selection lists.
CATEGORIES = (
    "Phishing", "Malware", "Unauthorized Access",
    "Data Exposure", "Suspicious Network Activity", "Other"
)
SEVERITY_LEVELS = ("Low", "Medium", "High", "Critical")
INCIDENT_STATUSES = ("Open", "Investigating", "Resolved", "Closed")

# Evidence files are copied into application data; never packaged with the EXE.
ALLOWED_EVIDENCE_EXTENSIONS = frozenset({
    ".png", ".jpg", ".jpeg", ".webp", ".pdf",
    ".txt", ".log", ".csv", ".json"
})
MAX_EVIDENCE_FILES = 5
MAX_EVIDENCE_FILE_BYTES = 10 * 1024 * 1024



# Database location in the Windows user data directory
DATA_DIR = Path(
    os.environ.get("LOCALAPPDATA", str(Path.home()))
) / "CyberGuard"

DATABASE_PATH = DATA_DIR / "cyberguard.db"
EVIDENCE_DIR = DATA_DIR / "evidence"


def get_connection():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def initialize_database():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS incidents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                severity TEXT NOT NULL
                    CHECK (severity IN (
                        'Low', 'Medium', 'High', 'Critical'
                    )),
                status TEXT NOT NULL DEFAULT 'Open'
                    CHECK (status IN (
                        'Open', 'Investigating',
                        'Resolved', 'Closed'
                    )),
                description TEXT NOT NULL,
                reported_by TEXT,
                reporting_method TEXT,
                reporter_contact TEXT,
                created_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Additive migration: existing incidents and activity history stay untouched.
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS incident_evidence (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id INTEGER NOT NULL
                    REFERENCES incidents(id) ON DELETE CASCADE,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL,
                file_size INTEGER NOT NULL CHECK (file_size >= 0),
                added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_evidence_incident
            ON incident_evidence (incident_id);
        """)
        connection.commit()


def validate_evidence_files(file_paths):
    """Validate source paths before inserting an incident; return resolved Paths."""
    if len(file_paths) > MAX_EVIDENCE_FILES:
        raise ValueError(f"Maximum {MAX_EVIDENCE_FILES} evidence files per incident.")
    paths = []
    for source in file_paths:
        path = Path(source).expanduser().resolve(strict=True)
        if not path.is_file():
            raise ValueError(f"Evidence is not a regular file: {path.name}")
        if path.suffix.lower() not in ALLOWED_EVIDENCE_EXTENSIONS:
            raise ValueError(
                f"Unsupported evidence format: {path.name}. "
                "Use PNG, JPG, WEBP, PDF, TXT, LOG, CSV or JSON."
            )
        if path.stat().st_size > MAX_EVIDENCE_FILE_BYTES:
            raise ValueError(f"Evidence file exceeds 10 MB: {path.name}")
        paths.append(path)
    return paths


def create_incident(
    title, category, severity, description, reported_by,
    reporting_method, reporter_contact
):
    """Existing callers remain compatible; incident has no evidence by default."""
    return create_incident_with_evidence(
        title, category, severity, description, reported_by,
        reporting_method, reporter_contact, evidence_files=()
    )


def create_incident_with_evidence(
    title, category, severity, description, reported_by,
    reporting_method, reporter_contact, evidence_files=()
):
    """Insert incident and evidence atomically; remove copied files on failure."""
    if not title.strip() or not description.strip():
        raise ValueError("Incident title and description are required.")
    if category not in CATEGORIES:
        raise ValueError("Invalid incident category.")
    if severity not in SEVERITY_LEVELS:
        raise ValueError("Invalid severity level.")

    sources = validate_evidence_files(list(evidence_files))
    connection = get_connection()
    copied = []
    target_dir = None
    try:
        with connection:
            cursor = connection.execute("""
                INSERT INTO incidents (
                    title, category, severity, description, reported_by,
                    reporting_method, reporter_contact
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                title.strip(), category, severity, description.strip(),
                reported_by, reporting_method, reporter_contact
            ))
            incident_id = cursor.lastrowid

            if sources:
                target_dir = EVIDENCE_DIR / str(incident_id)
                target_dir.mkdir(parents=True, exist_ok=True)

            for source in sources:
                # Randomized internal filename avoids collisions and unsafe names.
                stored_name = f"{uuid4().hex}{source.suffix.lower()}"
                destination = target_dir / stored_name
                # Destination registered *before* copy, to clean partial files.
                copied.append(destination)
                shutil.copyfile(source, destination)
                connection.execute("""
                    INSERT INTO incident_evidence (
                        incident_id, original_name, stored_name, file_size
                    ) VALUES (?, ?, ?, ?)
                """, (
                    incident_id, source.name, stored_name, destination.stat().st_size
                ))

        return incident_id
    except Exception:
        # The with-block rolls back DB changes, including the audit trigger.
        for destination in copied:
            destination.unlink(missing_ok=True)
        if target_dir and target_dir.is_dir():
            try:
                target_dir.rmdir()
            except OSError:
                pass
        raise
    finally:
        connection.close()


def get_incident_evidence(incident_id):
    connection = get_connection()
    try:
        return connection.execute("""
            SELECT id, incident_id, original_name, stored_name, file_size, added_at
            FROM incident_evidence WHERE incident_id = ? ORDER BY id
        """, (incident_id,)).fetchall()
    finally:
        connection.close()


def get_incident_evidence_path(incident_id, stored_name):
    """Only files recorded under the controlled incident directory are opened."""
    if Path(stored_name).name != stored_name or not stored_name:
        raise ValueError("Invalid evidence filename.")
    return EVIDENCE_DIR / str(int(incident_id)) / stored_name


def get_incident_count():
    connection = get_connection()

    try:
        result = connection.execute(
            "SELECT COUNT(*) FROM incidents"
        ).fetchone()

        return result[0]

    finally:
        connection.close()

def get_all_incidents():
    connection = get_connection()

    try:
        cursor = connection.execute("""
            SELECT
                id,
                title,
                category,
                severity,
                status,
                reported_by,
                created_at
            FROM incidents
            ORDER BY id DESC
        """)

        return cursor.fetchall()

    finally:
        connection.close()

# ==========================================
# F3 - UPDATE INCIDENT STATUS
# ==========================================

def update_incident_status(incident_id, new_status):

    valid_statuses = INCIDENT_STATUSES

    if new_status not in valid_statuses:
        raise ValueError("Invalid incident status.")

    connection = get_connection()

    try:
        with connection:
            cursor = connection.execute("""
                UPDATE incidents
                SET status = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (new_status, incident_id))

            if cursor.rowcount != 1:
                raise ValueError("Incident not found.")

    finally:
        connection.close()

# ==========================================
# F2 - GET A SINGLE INCIDENT
# ==========================================

def get_incident_by_id(incident_id):

    connection = get_connection()

    try:
        cursor = connection.execute("""
            SELECT *
            FROM incidents
            WHERE id = ?
        """, (incident_id,))

        return cursor.fetchone()

    finally:
        connection.close()


# ==========================================
# F2 - EDIT INCIDENT DETAILS
# ==========================================

def update_incident_details(
    incident_id,
    title,
    category,
    severity,
    description,
    reported_by,
    reporting_method,
    reporter_contact
):

    if not title.strip() or not description.strip():
        raise ValueError(
            "Incident title and description are required."
        )

    valid_severities = SEVERITY_LEVELS

    if severity not in valid_severities:
        raise ValueError("Invalid severity level.")

    connection = get_connection()

    try:
        with connection:
            cursor = connection.execute("""
                UPDATE incidents
                SET title = ?,
                    category = ?,
                    severity = ?,
                    description = ?,
                    reported_by = ?,
                    reporting_method = ?,
                    reporter_contact = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (
                title.strip(),
                category,
                severity,
                description.strip(),
                reported_by.strip(),
                reporting_method,
                reporter_contact.strip(),
                incident_id
            ))

            if cursor.rowcount != 1:
                raise ValueError("Incident not found.")

    finally:
        connection.close()


# ==========================================
# F2 - DELETE INCIDENT
# ==========================================

def delete_incident(incident_id):
    connection = get_connection()
    stored_names = []
    try:
        with connection:
            stored_names = [
                row["stored_name"] for row in connection.execute(
                    "SELECT stored_name FROM incident_evidence WHERE incident_id = ?",
                    (incident_id,)
                ).fetchall()
            ]
            cursor = connection.execute(
                "DELETE FROM incidents WHERE id = ?", (incident_id,)
            )
            if cursor.rowcount != 1:
                raise ValueError("Incident not found.")

        # The DB transaction is committed. Best-effort removal of linked files.
        # If disk deletion fails, no unrelated folders are removed.
        evidence_dir = EVIDENCE_DIR / str(int(incident_id))
        for stored_name in stored_names:
            if Path(stored_name).name == stored_name:
                (evidence_dir / stored_name).unlink(missing_ok=True)
        if stored_names:
            try:
                evidence_dir.rmdir()
            except OSError:
                pass
    finally:
        connection.close()

# ==========================================
# F4 - UPDATE INCIDENT SEVERITY
# ==========================================

def update_incident_severity(incident_id, new_severity):

    valid_severities = SEVERITY_LEVELS

    if new_severity not in valid_severities:
        raise ValueError("Invalid severity level.")

    connection = get_connection()

    try:
        with connection:
            cursor = connection.execute("""
                UPDATE incidents
                SET severity = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (new_severity, incident_id))

            if cursor.rowcount != 1:
                raise ValueError("Incident not found.")

    finally:
        connection.close()

# ==========================================
# F7 - GET INCIDENTS FOR CSV EXPORT
# ==========================================

def get_incidents_for_export():

    connection = get_connection()

    try:
        cursor = connection.execute("""
            SELECT
                id,
                title,
                category,
                severity,
                status,
                description,
                reported_by,
                reporting_method,
                reporter_contact,
                created_at,
                updated_at
            FROM incidents
            ORDER BY id DESC
        """)

        return cursor.fetchall()

    finally:
        connection.close()

# ==========================================
# F8 - INITIALIZE INCIDENT ACTIVITY HISTORY
# ==========================================

def initialize_activity_history():

    connection = get_connection()

    try:

        connection.executescript("""
            CREATE TABLE IF NOT EXISTS incident_activity (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id INTEGER NOT NULL,
                incident_title TEXT NOT NULL,
                activity_type TEXT NOT NULL,
                details TEXT NOT NULL,
                created_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_activity_incident
            ON incident_activity(incident_id);


            -- Record new incidents
            CREATE TRIGGER IF NOT EXISTS trg_incident_created
            AFTER INSERT ON incidents
            BEGIN
                INSERT INTO incident_activity (
                    incident_id,
                    incident_title,
                    activity_type,
                    details
                )
                VALUES (
                    NEW.id,
                    NEW.title,
                    'Created',
                    'Category: ' || NEW.category ||
                    '; severity: ' || NEW.severity
                );
            END;


            -- Record status changes
            CREATE TRIGGER IF NOT EXISTS trg_incident_status
            AFTER UPDATE OF status ON incidents
            WHEN OLD.status IS NOT NEW.status
            BEGIN
                INSERT INTO incident_activity (
                    incident_id,
                    incident_title,
                    activity_type,
                    details
                )
                VALUES (
                    NEW.id,
                    NEW.title,
                    'Status Changed',
                    OLD.status || ' -> ' || NEW.status
                );
            END;


            -- Record severity changes
            CREATE TRIGGER IF NOT EXISTS trg_incident_severity
            AFTER UPDATE OF severity ON incidents
            WHEN OLD.severity IS NOT NEW.severity
            BEGIN
                INSERT INTO incident_activity (
                    incident_id,
                    incident_title,
                    activity_type,
                    details
                )
                VALUES (
                    NEW.id,
                    NEW.title,
                    'Severity Changed',
                    OLD.severity || ' -> ' || NEW.severity
                );
            END;


            -- Record incident information edits
            CREATE TRIGGER IF NOT EXISTS trg_incident_edited
            AFTER UPDATE ON incidents
            WHEN
                OLD.title IS NOT NEW.title OR
                OLD.category IS NOT NEW.category OR
                OLD.description IS NOT NEW.description OR
                OLD.reported_by IS NOT NEW.reported_by OR
                OLD.reporting_method IS NOT NEW.reporting_method OR
                OLD.reporter_contact IS NOT NEW.reporter_contact
            BEGIN
                INSERT INTO incident_activity (
                    incident_id,
                    incident_title,
                    activity_type,
                    details
                )
                VALUES (
                    NEW.id,
                    NEW.title,
                    'Edited',
                    'Updated fields: ' || RTRIM(
                        (CASE WHEN OLD.title IS NOT NEW.title
                            THEN 'Title, ' ELSE '' END) ||
                        (CASE WHEN OLD.category IS NOT NEW.category
                            THEN 'Category, ' ELSE '' END) ||
                        (CASE WHEN OLD.description IS NOT NEW.description
                            THEN 'Description, ' ELSE '' END) ||
                        (CASE WHEN OLD.reported_by IS NOT NEW.reported_by
                            THEN 'Reported By, ' ELSE '' END) ||
                        (CASE WHEN OLD.reporting_method IS NOT NEW.reporting_method
                            THEN 'Reporting Method, ' ELSE '' END) ||
                        (CASE WHEN OLD.reporter_contact IS NOT NEW.reporter_contact
                            THEN 'Reporter Contact, ' ELSE '' END),
                        ', '
                    )
                );
            END;


            -- Preserve deletion history
            CREATE TRIGGER IF NOT EXISTS trg_incident_deleted
            AFTER DELETE ON incidents
            BEGIN
                INSERT INTO incident_activity (
                    incident_id,
                    incident_title,
                    activity_type,
                    details
                )
                VALUES (
                    OLD.id,
                    OLD.title,
                    'Deleted',
                    'Incident deleted from the active incident list.'
                );
            END;
        """)

        connection.commit()

    finally:
        connection.close()

# ==========================================
# F8 - RETRIEVE ACTIVITY HISTORY
# ==========================================

def get_activity_history():

    connection = get_connection()

    try:

        cursor = connection.execute("""
            SELECT
                id,
                incident_id,
                incident_title,
                activity_type,
                details,
                created_at
            FROM incident_activity
            ORDER BY id DESC
        """)

        return cursor.fetchall()

    finally:
        connection.close()

if __name__ == "__main__":
    initialize_database()

    print("CyberGuard database initialized successfully!")
    print(f"Database location: {DATABASE_PATH}")

    with get_connection() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM incidents"
        ).fetchone()[0]

        print(f"Total incidents: {count}")