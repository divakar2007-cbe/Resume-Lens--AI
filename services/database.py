import math
import sqlite3
from pathlib import Path

from .config import DB_DIR_OVERRIDE

# Stored under database/ (gitignored) rather than the project root, so a
# candidate's analysis history never accidentally ends up committed to git.
DB_DIR = Path(DB_DIR_OVERRIDE) if DB_DIR_OVERRIDE else Path(__file__).resolve().parent.parent / "database"
DB_DIR.mkdir(parents=True, exist_ok=True)
DB = DB_DIR / "resume_analyzer.db"


class DatabaseError(Exception):
    """Raised when the local SQLite history store cannot be read or written."""
    pass


def connect():
    try:
        c = sqlite3.connect(DB)
        c.execute("""CREATE TABLE IF NOT EXISTS analyses(
        id INTEGER PRIMARY KEY AUTOINCREMENT, analyzed_at TEXT, candidate TEXT, filename TEXT,
        match_score INTEGER, ats_score INTEGER, matched TEXT, gaps TEXT)""")
        # Additive migrations: older databases keep working unchanged.
        columns = {row[1] for row in c.execute("PRAGMA table_info(analyses)")}
        if "user_id" not in columns:
            c.execute("ALTER TABLE analyses ADD COLUMN user_id INTEGER")
        if "has_job_description" not in columns:
            c.execute("ALTER TABLE analyses ADD COLUMN has_job_description INTEGER")
        c.execute("""CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL, salt TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'user',
        created_at TEXT NOT NULL)""")
        c.commit()
        return c
    except sqlite3.Error as e:
        raise DatabaseError(f"Could not open the local history database: {e}") from e


def save_analysis(r, a, user_id=None):
    from datetime import datetime
    c = None
    try:
        c = connect()
        checks = a.get("ats_checks")
        has_job_description = checks.get("Job description supplied") if isinstance(checks, dict) else None
        c.execute(
            "INSERT INTO analyses(analyzed_at,candidate,filename,match_score,ats_score,matched,gaps,user_id,has_job_description) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                r.get("name") or "Unknown",
                r.get("filename", "unknown"),
                a.get("match_score", 0),
                a.get("ats_score", 0),
                ", ".join(a.get("matched_skills", [])),
                ", ".join(a.get("missing_skills", [])),
                user_id,
                None if has_job_description is None else int(bool(has_job_description)),
            ),
        )
        c.commit()
    except sqlite3.Error as e:
        raise DatabaseError(f"Could not save this analysis to history: {e}") from e
    finally:
        if c is not None:
            c.close()


def get_history(user_id=None):
    """Latest 100 analyses. With ``user_id`` only that user's rows are
    returned; without it the behaviour is unchanged (all rows)."""
    c = None
    try:
        c = connect()
        query = ("SELECT analyzed_at,candidate,filename,match_score,ats_score,matched,gaps,id,has_job_description "
                 "FROM analyses")
        params = ()
        if user_id is not None:
            query += " WHERE user_id = ?"
            params = (user_id,)
        rows = c.execute(query + " ORDER BY id DESC LIMIT 100", params).fetchall()
    except sqlite3.Error as e:
        raise DatabaseError(f"Could not load analysis history: {e}") from e
    finally:
        if c is not None:
            c.close()
    cols = ["Analyzed At", "Candidate", "File", "Match Score", "ATS Score", "Matched Skills", "Skill Gaps", "ID"]
    return [
        {**dict(zip(cols, row[:8])),
         "Has Job Description": None if row[8] is None else bool(row[8])}
        for row in rows
    ]


def get_stats(user_id=None):
    """Aggregate numbers for the dashboard: count, averages, most common gaps."""
    history = get_history(user_id)
    if not history:
        return {"count": 0, "avg_match": None, "avg_ats": None, "top_gaps": []}

    def valid_score(value):
        try:
            score = float(value)
        except (TypeError, ValueError):
            return None
        return score if math.isfinite(score) and 0 <= score <= 100 else None

    match_scores = [
        score for row in history
        if row["Has Job Description"] is True
        for score in [valid_score(row["Match Score"])]
        if score is not None
    ]
    ats_scores = [
        score for row in history
        for score in [valid_score(row["ATS Score"])]
        if score is not None
    ]
    gap_counts = {}
    for row in history:
        for gap in filter(None, (g.strip() for g in str(row.get("Skill Gaps") or "").split(","))):
            gap_counts[gap] = gap_counts.get(gap, 0) + 1
    top = sorted(gap_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    return {
        "count": len(history),
        "avg_match": round(sum(match_scores) / len(match_scores)) if match_scores else None,
        "avg_ats": round(sum(ats_scores) / len(ats_scores)) if ats_scores else None,
        "top_gaps": top,
    }


def clear_history(user_id=None):
    """Delete saved analysis history (all rows, or one user's rows). Returns
    the number of rows removed. Resume files and text are never stored."""
    c = None
    try:
        c = connect()
        if user_id is None:
            cur = c.execute("DELETE FROM analyses")
        else:
            cur = c.execute("DELETE FROM analyses WHERE user_id = ?", (user_id,))
        c.commit()
        return cur.rowcount
    except sqlite3.Error as e:
        raise DatabaseError(f"Could not clear analysis history: {e}") from e
    finally:
        if c is not None:
            c.close()


def delete_record(record_id, user_id=None):
    """Delete one saved analysis. With ``user_id`` only that user's own row can
    be removed. Returns True if a row was deleted."""
    c = None
    try:
        c = connect()
        if user_id is None:
            cur = c.execute("DELETE FROM analyses WHERE id = ?", (record_id,))
        else:
            cur = c.execute("DELETE FROM analyses WHERE id = ? AND user_id = ?", (record_id, user_id))
        c.commit()
        return cur.rowcount > 0
    except sqlite3.Error as e:
        raise DatabaseError(f"Could not delete that record: {e}") from e
    finally:
        if c is not None:
            c.close()
